"""RQ3 entry point. Run from this folder: python run.py context|gen-input|judge-cases|sheets|compare ..."""
import importlib
import sys

COMMANDS = {"context": "tools.build_context", "gen-input": "tools.build_gen_input",
            "judge-cases": "tools.build_judge_cases", "sheets": "tools.build_sheets", "compare": "evaluation.compare_rq2"}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    importlib.import_module(COMMANDS[sys.argv[1]]).main(sys.argv[2:])
