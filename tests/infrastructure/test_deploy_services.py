"""Which services the real deployment script builds and restarts, with git, docker and curl replaced by stubs."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Deployment runs on Linux")
SCRIPT = Path(__file__).resolve().parents[2] / "scripts/deploy/deploy.sh"
STUB = r'''
import json, os, sys
from pathlib import Path
name, args = Path(sys.argv[0]).name, sys.argv[1:]
changed = os.environ["CHANGED"].split()
if name == "git":
    if args[:1] == ["rev-parse"]: print("new" if changed and args[-1] == "origin/main" else "old")
    elif args[:2] == ["diff", "--name-only"]:
        print("\n".join(changed))
        Path(os.environ["CALLS"] + ".diff").write_text(" ".join(args[2:]))
    elif args[:1] == ["log"]: print("a release")
elif name == "curl": print("401" if args[-1].endswith("/api/auth/me") else "200")
elif args[:2] in (["compose", "build"], ["compose", "up"]):
    with open(os.environ["CALLS"], "a") as out: out.write(json.dumps(args[1:]) + "\n")
    if args[1] == "up" and "--wait" in args and os.environ.get("WAIT_FAILS"): sys.exit(1)
elif args[:2] == ["compose", "ps"]: print("container")
elif args[:1] == ["inspect"]:
    print("true" if ".State.Running" in args[2] else "running" if ".State.Status" in args[2] else "healthy")
'''


def _deploy(tmp_path, *changed, **extra):
    for name in ("bin", "checkout", "home"):
        (tmp_path / name).mkdir()
    for name in ("git", "docker", "curl"):
        path = tmp_path / "bin" / name
        path.write_text(f"#!{sys.executable} -IS\n{STUB}")
        path.chmod(0o755)
    calls = tmp_path / "calls"
    calls.touch()
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path / "home"),
           "XDG_STATE_HOME": str(tmp_path / "state"), "DEPLOY_DIR": str(tmp_path / "checkout"),
           "CHANGED": " ".join(changed), "CALLS": str(calls), **extra}
    result = subprocess.run(["bash", "-s"], input=SCRIPT.read_bytes(), env=env, capture_output=True, timeout=20)
    return result.returncode, [json.loads(line) for line in calls.read_text().splitlines()]


def _services(call):
    return {word for word in call[1:] if not word.startswith("-") and not word.isdigit()}


def test_a_library_change_leaves_document_services_alone_and_replaces_the_backend_last(tmp_path):
    code, (build, first, last) = _deploy(tmp_path, "uv.lock", "pyproject.toml")
    assert code == 0
    assert _services(build) == {"backend-api", "retrieval-api", "embeddings", "reranker"}
    assert "--wait" in first and _services(first) == {"retrieval-api", "embeddings", "reranker"}
    assert _services(last) == {"backend-api"}


def test_a_backend_change_touches_only_the_backend(tmp_path):
    code, calls = _deploy(tmp_path, "src/app/main.py")
    assert code == 0 and [(call[0], _services(call)) for call in calls] == [
        ("build", {"backend-api"}), ("up", {"backend-api"})]


def test_the_old_backend_stays_when_another_service_does_not_start(tmp_path):
    code, calls = _deploy(tmp_path, "uv.lock", WAIT_FAILS="1")
    assert code != 0 and not any("backend-api" in call for call in calls if call[0] == "up")


def test_services_missed_by_an_unfinished_deployment_are_compared_with_the_last_finished_one(tmp_path):
    marker = Path("state/enterprise-knowledge-ai-agent/deployed-commit")
    failed, finished, after = (tmp_path / name for name in ("failed", "finished", "after"))
    for path in (failed, finished, after):
        path.mkdir()
    assert _deploy(failed, "uv.lock", WAIT_FAILS="1")[0] != 0 and not (failed / marker).exists()
    assert _deploy(finished, "uv.lock")[0] == 0 and (finished / marker).read_text() == "new\n"
    (after / marker).parent.mkdir(parents=True)
    (after / marker).write_text("older\n")
    assert _deploy(after, "src/app/main.py")[0] == 0
    assert (after / "calls.diff").read_text() == "older new"


def test_a_rerun_on_the_same_commit_finishes_every_service_without_building(tmp_path):
    code, calls = _deploy(tmp_path)
    assert code == 0 and [call[0] for call in calls] == ["up", "up"]
    assert len(_services(calls[0]) | _services(calls[1])) == 7


def test_a_service_is_rebuilt_when_any_file_it_imports_changes():
    from tests.infrastructure.test_model_service_images import SERVICES, needed_files

    # Only the part of the script that maps changed files to services, once per file.
    script = SCRIPT.read_text(encoding="utf-8")
    choose = script[script.index("all_services=("):script.index("# A rerun on the same commit")]
    needs = {}
    for service, entries in SERVICES.items():
        for path in needed_files(entries, service):
            needs.setdefault(path, {"backend-api"} if path.startswith("src/core/retrieval/") else set()).add(
                "retrieval-api" if service == "retrieval" else service)
    stale = {}
    for path, services in needs.items():
        built = subprocess.run(
            ["bash", "-euc", f'git() {{ echo "$CHANGED"; }}\nbefore=old target=new\n{choose}\necho "${{build_services[@]}}"'],
            env={**os.environ, "CHANGED": path}, capture_output=True, text=True, check=True).stdout.split()
        if services - set(built):
            stale[path] = sorted(services - set(built))
    assert stale == {}
