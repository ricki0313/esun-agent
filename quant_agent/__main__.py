"""Build a local research plan. Execution and trading are outside this command."""
import argparse
import json
import os
from pathlib import Path
from .llm import decode
from .rotation import simulate
from .importer import example
from .planning import plan_batch, verify_saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=["hold", "exit", "cap", "low", "rotate"], default="hold")
    parser.add_argument("--mode", choices=("normal", "final"),
                        help="select an example policy or assert the mode of an input")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--example", type=Path, help="write a new example input")
    group.add_argument("--input", type=Path, help="read a complete market-v1 JSON snapshot")
    parser.add_argument("--out", type=Path, help="write a new full research plan")
    parser.add_argument("--verify", type=Path, help="replay a plan offline against --input")
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--live-review", action="store_true", help="opt in to an external reviewer")
    parser.add_argument("--share-inputs", action="store_true",
                        help="send selected market and account fields to the configured provider")
    args = parser.parse_args()
    if args.mode == "final" and args.case == "rotate":
        parser.error("rotation is restricted to the synthetic entry exercise")
    if args.input and args.mode and decode(args.input.read_bytes()).get("mode", "normal") != args.mode:
        parser.error("mode conflicts with the input snapshot")
    if args.example:
        if args.live_review or args.verify or args.out or args.case == "rotate":
            parser.error("select hold, exit, cap or low for a synthetic snapshot")
        with args.example.open("x", encoding="utf8") as f:
            json.dump(example(args.case, mode=args.mode or "normal"), f, allow_nan=False)
        return
    if args.out and (not args.input or args.out.exists() or not args.out.parent.is_dir()):
        parser.error("--out requires --input and a new file in an existing directory")
    if args.verify:
        if not args.input or args.out or args.live_review or args.share_inputs:
            parser.error("--verify requires only --input and a saved plan")
        verify_saved(args.input.read_bytes(), args.verify.read_bytes())
        print("MATCH: inputs, reviews, decisions, lots, fees and portfolio checks")
        return
    if args.input and args.case != "hold":
        parser.error("synthetic case selection cannot override an imported market")
    reviewer = None
    if args.live_review:
        if args.input and not (args.share_inputs and args.out):
            parser.error("external review of imported data requires --share-inputs and --out")
        if not args.input and args.case != "rotate":
            parser.error("use --case rotate or a complete --input for external review")
        from .llm import ChatReviewer
        reviewer = ChatReviewer(os.environ.get("QUANT_AGENT_ENDPOINT", ""),
                                os.environ.get("QUANT_AGENT_MODEL", ""))
    elif args.share_inputs:
        parser.error("--share-inputs requires --live-review")
    if args.case != "rotate":
        raw = (args.input.read_bytes() if args.input else
               json.dumps(example(args.case, mode=args.mode or "normal")).encode())
        result = plan_batch(raw, reviewer)
        result["run"] = dict(mode="external" if reviewer else "offline",
                             model=reviewer.model if reviewer else None,
                             usage=reviewer.usage if reviewer else [])
        if args.out:
            encoded = json.dumps(result, default=str, allow_nan=False, indent=2).encode()
            verify_saved(raw, encoded)
            with args.out.open("xb") as file:
                file.write(encoded)
            verify_saved(raw, args.out.read_bytes())
        if not args.trace:
            result.pop("rankings")
    else:
        result = simulate(reviewer=reviewer)
        if reviewer:
            result["usage"] = reviewer.usage
            result["model"] = reviewer.model
    if not args.trace:
        result["roles"] = list(result["roles"])
    print(json.dumps(result, default=str, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
