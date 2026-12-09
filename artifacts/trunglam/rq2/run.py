"""RQ2 entry point. Run from this folder: python run.py train|generate|score ..."""
import argparse
from pathlib import Path

from config import MODEL_KEY, MODELS, SEED


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-key", choices=tuple(MODELS), default=MODEL_KEY, help="model for train and generate")
    sub = parser.add_subparsers(dest="command", required=True)
    train = sub.add_parser("train", help="LoRA fine-tune on train.jsonl")
    train.add_argument("--data-dir", type=Path, required=True)
    train.add_argument("--out-dir", type=Path, required=True)
    train.add_argument("--seed", type=int, default=SEED)
    gen = sub.add_parser("generate", help="answer validation with Base or Fine-tuned")
    gen.add_argument("--model", choices=("base", "finetuned", "fewshot"), required=True)
    gen.add_argument("--adapter-dir", type=Path)
    gen.add_argument("--data-dir", type=Path, help="clean package (also supplies train examples for fewshot)")
    gen.add_argument("--rows", type=Path, help="viquad-rows.jsonl: public side check, replaces the package validation set")
    gen.add_argument("--test-dir", type=Path, help="frozen test package (test.jsonl); generated instead of validation. Needs --test-manifest-sha256")
    gen.add_argument("--test-manifest-sha256", help="pin for the test package manifest")
    gen.add_argument("--out", type=Path, required=True)
    sub.add_parser("score", help="production citation gate and judge aggregation; see evaluation/scores.py", add_help=False)
    args, rest = parser.parse_known_args()
    if args.command == "score":
        from evaluation.scores import main as score
        return score(rest)
    if rest:
        parser.error("unknown arguments: " + " ".join(rest))
    if args.command == "train":
        from methods.sft import train
        return train(args.data_dir, args.out_dir, args.model_key, args.seed)
    if args.model == "finetuned" and args.adapter_dir is None:
        parser.error("--adapter-dir is required for finetuned")
    if args.data_dir is None and (args.rows is None or args.model == "fewshot"):
        parser.error("--data-dir is required (except base/finetuned with --rows)")
    if bool(args.test_dir) != bool(args.test_manifest_sha256) or (args.test_dir and args.rows):
        parser.error("--test-dir needs --test-manifest-sha256 and cannot be combined with --rows")
    from methods.generate import generate
    return generate(args.model, args.data_dir, args.adapter_dir, args.out, args.model_key, args.rows,
                    (args.test_dir, args.test_manifest_sha256) if args.test_dir else None)


if __name__ == "__main__":
    main()
