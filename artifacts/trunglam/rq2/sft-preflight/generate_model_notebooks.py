"""Generate the Gemma notebook from the shared executable source in the Qwen notebook."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the Gemma notebook without writing it")
    args = parser.parse_args()

    folder = Path(__file__).resolve().parent
    notebook = json.loads((folder / "rq23_sft_qwen.ipynb").read_text(encoding="utf-8"))
    overrides = {
        "MODEL_KEY": "gemma",
        "MODEL_REPO": "google/gemma-4-E4B-it",
        "MODEL_REVISION": "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c",
        "MODEL_LOADING": "bitsandbytes_nf4_4bit_fp16_compute",
    }
    notebook["cells"][0]["source"][0] = "# Trung Lâm RQ2/RQ3 SFT — google/gemma-4-E4B-it (NF4, FP16 compute)\n"
    settings = next(cell for cell in notebook["cells"] if cell["source"][0].startswith("# RQ23 executable code start"))
    keys = set()
    for index, line in enumerate(settings["source"]):
        key = line.partition(" = ")[0]
        if key in overrides:
            settings["source"][index] = f"{key} = {json.dumps(overrides[key])}\n"
            keys.add(key)
    if keys != overrides.keys():
        raise RuntimeError("Could not find all four model constants in the shared source")

    target = folder / "rq23_sft_gemma.ipynb"
    expected = json.dumps(notebook, ensure_ascii=False, indent=1) + "\n"
    if args.check:
        if target.read_text(encoding="utf-8") != expected:
            raise SystemExit("Gemma notebook differs from the generated version")
    else:
        target.write_text(expected, encoding="utf-8")


if __name__ == "__main__":
    main()
