#!/usr/bin/env python3
"""Capture safe RQ1 subprocess milestones and failure diagnostics."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


STAGES = {
    "import_dependencies", "import_torch", "load_encoder_revision", "encoder_loaded",
    "encoder_probe", "encoder_probe_ok",
    "load_reranker_revision", "reranker_loaded", "reranker_probe", "reranker_probe_ok",
    "tfidf_rerank_dev", "tfidf_rerank_test",
    "bm25_dev", "tfidf_dev", "dense_encode_dev", "rrf_dev", "dev_selection_lock",
    "bm25_test", "tfidf_test", "dense_encode_test", "rrf_test", "write_metrics", "launch_runner",
    "package_preflight", "bootstrap", "dependencies",
}
STAGE_LINE = re.compile(r"^RQ1_STAGE ([a-z0-9_]+)(?: revision=([0-9a-f]{7,40}))?$")
FRAME_LINE = re.compile(r'^\s*File ".*", line (\d+), in ([A-Za-z0-9_<>.]+)')
EXCEPTION_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception))(?::\s*(.*))?$")
SAFE_PACKAGE = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9_-]{1,120}$")
SAFE_METHOD = re.compile(r"^[a-z0-9_]{1,80}$")
SAFE_MODULE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")
SAFE_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def safe_json_event(prefix: str, raw: str) -> str | None:
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    allowed: dict[str, object] = {}
    if prefix == "PREFLIGHT_OK":
        allowed = {
            key: value for key, value in data.items()
            if key in {"pages", "chunks", "dev", "test", "qrel_pairs", "evidence_bundles",
                       "single_dev", "multi_dev", "single_test", "multi_test",
                       "answerability_rows_transferred", "scored_questions", "held_ids_excluded"}
            and isinstance(value, int) and not isinstance(value, bool) and value >= 0
        }
        digest = data.get("manifest_sha256")
        if isinstance(digest, str) and SAFE_SHA256.fullmatch(digest):
            allowed["manifest_sha256"] = digest
        for field, keys in (("source_sets", ("v5", "multichunk_v6r5")),
                            ("qrels_by_source_set", ("v5", "multichunk_v6r5")),
                            ("evidence_size_distribution", ("1", "2", "3", "5+"))):
            counts_by_group = data.get(field)
            if isinstance(counts_by_group, dict):
                allowed[field] = {key: counts_by_group[key] for key in keys
                                  if type(counts_by_group.get(key)) is int and counts_by_group[key] >= 0}
        supplemental = data.get("multichunk_v6r5")
        if isinstance(supplemental, dict):
            counts: dict[str, object] = {
                key: supplemental[key] for key in ("scored_questions", "qrel_pairs", "evidence_bundles")
                if type(supplemental.get(key)) is int and supplemental[key] >= 0
            }
            digest = supplemental.get("manifest_sha256")
            if isinstance(digest, str) and SAFE_SHA256.fullmatch(digest):
                counts["manifest_sha256"] = digest
            sizes = supplemental.get("evidence_size_distribution")
            if isinstance(sizes, dict):
                counts["evidence_size_distribution"] = {key: sizes[key] for key in ("2", "3", "5")
                                                         if type(sizes.get(key)) is int and sizes[key] >= 0}
            allowed["multichunk_v6r5"] = counts
        return f"PREFLIGHT_OK {json.dumps(allowed, sort_keys=True)}" if allowed else None
    run_id = data.get("run_id")
    if isinstance(run_id, str) and SAFE_RUN_ID.fullmatch(run_id):
        allowed["run_id"] = run_id
    selected = data.get("selected_on_dev", data.get("selected_method"))
    if isinstance(selected, str) and SAFE_METHOD.fullmatch(selected):
        allowed["selected_on_dev"] = selected
    if prefix == "RUN_COMPLETED":
        for key in ("status", "test_status"):
            value = data.get(key)
            if isinstance(value, str) and value in {"completed", "seen_test_diagnostic"}:
                allowed[key] = value
        for key in ("test_multi_chunk_count", "warnings"):
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                allowed[key] = value
        digest = data.get("run_manifest_sha256")
        if isinstance(digest, str) and SAFE_SHA256.fullmatch(digest):
            allowed["run_manifest_sha256"] = digest
    return f"{prefix} {json.dumps(allowed, sort_keys=True)}" if allowed else None


def safe_event(line: str) -> str | None:
    line = line.strip()
    if line == "RQ1_PROBE_OK":
        return line
    probe_failure = re.fullmatch(
        r"RQ1_PROBE_FAILURE exception=([A-Za-z_][A-Za-z0-9_]*)(?: missing_module=([A-Za-z_][A-Za-z0-9_.]*|unknown))?",
        line,
    )
    if probe_failure:
        exception_class, missing_module = probe_failure.groups()
        suffix = f" missing_module={missing_module}" if missing_module else ""
        return f"RQ1_PROBE_FAILURE exception={exception_class}{suffix}"
    missing_module = re.fullmatch(
        r"RQ1_IMPORT_FAILURE missing_module=([A-Za-z_][A-Za-z0-9_.]*) exception=([A-Za-z_][A-Za-z0-9_]*)", line
    )
    if missing_module and SAFE_MODULE.fullmatch(missing_module.group(1)):
        return f"RQ1_IMPORT_FAILURE missing_module={missing_module.group(1)} exception={missing_module.group(2)}"
    stage = STAGE_LINE.fullmatch(line)
    if stage and stage.group(1) in STAGES:
        suffix = f" revision={stage.group(2)}" if stage.group(2) else ""
        return f"RQ1_STAGE {stage.group(1)}{suffix}"
    for prefix in ("PREFLIGHT_OK", "DEV_SELECTION_LOCKED", "RUN_COMPLETED"):
        marker = prefix + " "
        if line.startswith(marker):
            return safe_json_event(prefix, line[len(marker):])
    return None


def safe_exception_message(message: str) -> str:
    message = message.strip()
    missing_module = re.fullmatch(r"No module named ['\"]([A-Za-z0-9_.-]+)['\"]", message)
    if missing_module and SAFE_PACKAGE.fullmatch(missing_module.group(1)):
        return f"No module named {missing_module.group(1)}"
    missing_distribution = re.fullmatch(
        r"No matching distribution found for ([A-Za-z0-9_.-]+(?:[<>=!~][A-Za-z0-9_.*, ]+)?)", message
    )
    if missing_distribution:
        return f"No matching distribution found for {missing_distribution.group(1)}"
    generic_errors = {
        "Connection refused", "Network is unreachable", "Temporary failure in name resolution",
        "The read operation timed out", "The connect operation timed out", "No space left on device",
        "Permission denied", "Operation not permitted", "SSL: CERTIFICATE_VERIFY_FAILED",
    }
    if message in generic_errors:
        return message
    errno_match = re.fullmatch(
        r"\[Errno (\d+)\] (Connection refused|Network is unreachable|Temporary failure in name resolution|No space left on device|Permission denied)",
        message,
    )
    if errno_match:
        return f"[Errno {errno_match.group(1)}] {errno_match.group(2)}"
    return "<exception message redacted>" if message else ""


def filtered_traceback(stderr: str) -> list[str]:
    frames: list[str] = []
    exception: str | None = None
    in_traceback = False
    for line in stderr.splitlines():
        if line.startswith("Traceback (most recent call last):"):
            in_traceback = True
            continue
        if not in_traceback:
            continue
        frame = FRAME_LINE.match(line)
        if frame:
            frames.append(f'  File "<path redacted>", line {frame.group(1)}, in {frame.group(2)}')
            continue
        match = EXCEPTION_LINE.match(line.strip())
        if match:
            message = safe_exception_message(match.group(2) or "")
            exception = f"{match.group(1)}: {message}" if message else match.group(1)
    result = (["Traceback (filtered):"] if in_traceback else []) + frames[-12:]
    if exception:
        result.append(exception)
    return result


def filtered_stderr(stderr: str) -> list[str]:
    trace = filtered_traceback(stderr)
    if trace:
        return trace
    lines = []
    for line in stderr.splitlines():
        if not re.search(r"(?i)\b(error|fatal|failed|failure|not found|no matching distribution|unauthorized|forbidden)\b", line):
            continue
        safe = safe_exception_message(line.strip())
        if safe:
            lines.append(safe)
    return lines[-12:]


def run_captured(command: list[str], *, stage: str, diagnostics_path: Path) -> dict:
    if stage not in STAGES and stage not in {"synthetic_smoke", "preflight"}:
        raise ValueError("unknown diagnostic stage")
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        stdout, stderr = result.stdout or "", result.stderr or ""
        return_code: int | None = result.returncode
        launch_error = None
    except OSError as exc:
        stdout, stderr = "", ""
        return_code = None
        launch_error = safe_exception_message(str(exc))

    events = [event for line in stdout.splitlines() if (event := safe_event(line))]
    current_stage = stage
    for event in events:
        match = STAGE_LINE.fullmatch(event)
        if match:
            current_stage = match.group(1)
    failure = return_code is None or return_code != 0
    traceback = filtered_traceback(stderr)
    stderr_summary = filtered_stderr(stderr)
    if launch_error:
        traceback = [f"OSError: {launch_error}"]
        stderr_summary = traceback
    summary = {
        "status": "error" if failure else "completed",
        "stage": current_stage,
        "return_code": return_code,
        "stdout_bytes_captured": len(stdout.encode("utf-8", errors="replace")),
        "stderr_bytes_captured": len(stderr.encode("utf-8", errors="replace")),
        "stdout_events": events,
        "filtered_stderr": stderr_summary,
        "filtered_stderr_traceback": traceback,
    }
    if failure:
        diagnostics_path.parent.mkdir(parents=True, exist_ok=True)
        diagnostics_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def smoke_test() -> None:
    with tempfile.TemporaryDirectory(prefix="rq1-diagnostic-smoke-") as temp:
        root = Path(temp)
        failing = root / "fake_failure.py"
        failing.write_text(
            "import sys\n"
            "print('RQ1_STAGE load_encoder_revision')\n"
            "print('unapproved query text must not appear', file=sys.stderr)\n"
            "raise RuntimeError('synthetic token=FAKE_TOKEN_123 payload=PRIVATE_QUERY_456 /kaggle/input/private')\n",
            encoding="utf-8",
        )
        failure_path = root / "failure.json"
        failed = run_captured([sys.executable, str(failing)], stage="launch_runner", diagnostics_path=failure_path)
        serialized = failure_path.read_text(encoding="utf-8")
        assert failed["status"] == "error" and failed["return_code"] == 1
        assert failed["stage"] == "load_encoder_revision"
        assert any("RuntimeError" in line for line in failed["filtered_stderr_traceback"])
        assert all(secret not in serialized for secret in ("FAKE_TOKEN_123", "PRIVATE_QUERY_456", "/kaggle/input/private", "unapproved query text"))

        success = root / "fake_success.py"
        success.write_text(
            "print('RQ1_STAGE bm25_dev')\n"
            "print('RQ1_STAGE encoder_probe_ok')\n"
            "print('RQ1_STAGE reranker_probe revision=1427fd652930e4ba29e8149678df786c240d8825')\n"
            "print('RQ1_STAGE reranker_probe_ok revision=1427fd652930e4ba29e8149678df786c240d8825')\n"
            "print('private query text must be ignored')\n",
            encoding="utf-8",
        )
        completed = run_captured([sys.executable, str(success)], stage="launch_runner", diagnostics_path=root / "unused.json")
        assert completed["status"] == "completed" and completed["stage"] == "reranker_probe_ok"
        assert completed["stdout_events"] == [
            "RQ1_STAGE bm25_dev", "RQ1_STAGE encoder_probe_ok",
            "RQ1_STAGE reranker_probe revision=1427fd652930e4ba29e8149678df786c240d8825",
            "RQ1_STAGE reranker_probe_ok revision=1427fd652930e4ba29e8149678df786c240d8825",
        ]
        assert not (root / "unused.json").exists()

        failing_probe = root / "fake_reranker_probe_failure.py"
        failing_probe.write_text(
            "print('RQ1_STAGE reranker_probe revision=1427fd652930e4ba29e8149678df786c240d8825')\n"
            "raise RuntimeError('synthetic probe failure')\n",
            encoding="utf-8",
        )
        failed_probe = run_captured(
            [sys.executable, str(failing_probe)], stage="launch_runner",
            diagnostics_path=root / "reranker-probe-failure.json",
        )
        assert failed_probe["status"] == "error" and failed_probe["stage"] == "reranker_probe"
        assert "RuntimeError" in " ".join(failed_probe["filtered_stderr_traceback"])
        assert "bm25_dev" not in failed_probe["stdout_events"]

        missing = safe_event("RQ1_IMPORT_FAILURE missing_module=pydantic")
        assert missing is None
        missing = safe_event("RQ1_IMPORT_FAILURE missing_module=pydantic exception=ModuleNotFoundError")
        assert missing == "RQ1_IMPORT_FAILURE missing_module=pydantic exception=ModuleNotFoundError"
        assert safe_event("RQ1_IMPORT_FAILURE missing_module=private-token") is None
        missing_module_child = root / "fake_missing_module.py"
        missing_module_child.write_text(
            "try:\n"
            "    raise ModuleNotFoundError(\"No module named 'pydantic'\", name='pydantic')\n"
            "except ModuleNotFoundError as exc:\n"
            "    print(f'RQ1_IMPORT_FAILURE missing_module={exc.name} exception={type(exc).__name__}')\n"
            "    import traceback; traceback.print_exc()\n"
            "    raise SystemExit(1)\n",
            encoding="utf-8",
        )
        missing_result = run_captured(
            [sys.executable, str(missing_module_child)], stage="import_dependencies",
            diagnostics_path=root / "missing-module-failure.json",
        )
        assert missing_result["status"] == "error"
        assert missing_result["stdout_events"] == [
            "RQ1_IMPORT_FAILURE missing_module=pydantic exception=ModuleNotFoundError"
        ]
        assert "ModuleNotFoundError" in " ".join(missing_result["filtered_stderr_traceback"])
        assert safe_event("RQ1_PROBE_OK") == "RQ1_PROBE_OK"
        assert safe_event("RQ1_PROBE_FAILURE exception=ModuleNotFoundError missing_module=sentence_transformers") == (
            "RQ1_PROBE_FAILURE exception=ModuleNotFoundError missing_module=sentence_transformers"
        )
        assert safe_event("RQ1_PROBE_FAILURE exception=RuntimeError payload=PRIVATE_QUERY") is None
        probe_success = root / "fake_probe_success.py"
        probe_success.write_text("print('RQ1_PROBE_OK')\n", encoding="utf-8")
        probe_ok = run_captured([sys.executable, str(probe_success)], stage="synthetic_smoke",
                                diagnostics_path=root / "probe-success.json")
        assert probe_ok["status"] == "completed" and probe_ok["stdout_events"] == ["RQ1_PROBE_OK"]
        probe_failure = root / "fake_probe_failure.py"
        probe_failure.write_text(
            "import traceback\n"
            "try:\n"
            "    raise ModuleNotFoundError(\"secret query /private/path\", name='sentence_transformers')\n"
            "except ModuleNotFoundError as exc:\n"
            "    print(f'RQ1_PROBE_FAILURE exception={type(exc).__name__} missing_module={exc.name}')\n"
            "    traceback.print_exc()\n"
            "    raise SystemExit(1)\n", encoding="utf-8",
        )
        probe_failed = run_captured([sys.executable, str(probe_failure)], stage="synthetic_smoke",
                                    diagnostics_path=root / "probe-failure.json")
        probe_serialized = (root / "probe-failure.json").read_text(encoding="utf-8")
        assert probe_failed["stdout_events"] == [
            "RQ1_PROBE_FAILURE exception=ModuleNotFoundError missing_module=sentence_transformers"
        ]
        assert "ModuleNotFoundError" in " ".join(probe_failed["filtered_stderr_traceback"])
        assert "secret query" not in probe_serialized and "/private/path" not in probe_serialized
        event = safe_event('RUN_COMPLETED {"run_id":"safe-run_1","selected_on_dev":"bm25","dev":{"private":"PRIVATE_QUERY_456"},"test_status":"seen_test_diagnostic"}')
        assert event is not None and "safe-run_1" in event and "bm25" in event
        assert "PRIVATE_QUERY_456" not in event and '"dev"' not in event
        preflight = safe_event('PREFLIGHT_OK {"pages":119,"chunks":619,"dev":274,"test":72,"secret":"PRIVATE_QUERY_456"}')
        assert preflight is not None and '"pages": 119' in preflight and "PRIVATE_QUERY_456" not in preflight
        supplemental = safe_json_event("PREFLIGHT_OK", json.dumps({"multichunk_v6r5": {
            "scored_questions": 53, "qrel_pairs": 157, "manifest_sha256": "a" * 64,
            "evidence_size_distribution": {"2": 38, "3": 12, "5": 3, "PRIVATE_QUERY": 0},
            "file_sha256": {"PRIVATE_PATH": "b" * 64},
        }}))
        assert supplemental is not None and '"qrel_pairs": 157' in supplemental and "PRIVATE" not in supplemental
    print("DIAGNOSTICS_SMOKE_OK: stage, return code, filtered traceback, and stdout allowlist")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true", help="exercise diagnostics with fake subprocesses only")
    args = parser.parse_args()
    if args.smoke:
        smoke_test()
    else:
        parser.error("use --smoke; this helper is imported by the private notebook")
