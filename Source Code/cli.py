"""Console runner for femTomas (also the fallback demo if the GUI breaks).

    python "Source Code/cli.py" Test/prog1_alu.asm Test/prog1_alu.txt --start 0 [--trace]
"""
import argparse

from parser import parse_data, parse_program
from simulator import Simulator


def show(x):
    return "-" if x is None else str(x)


def main() -> None:
    ap = argparse.ArgumentParser(description="femTomas Tomasulo simulator (console)")
    ap.add_argument("program")
    ap.add_argument("data", nargs="?", help="optional data file: 'address value' per line")
    ap.add_argument("--start", type=lambda s: int(s, 0), default=0, help="starting address")
    ap.add_argument("--max-cycles", type=int, default=10_000)
    ap.add_argument("--trace", action="store_true", help="print the events of every cycle")
    args = ap.parse_args()

    with open(args.program) as f:
        program = parse_program(f.read(), args.start)
    data = {}
    if args.data:
        with open(args.data) as f:
            data = parse_data(f.read())

    sim = Simulator(program, args.start, data)
    while not sim.done and sim.cycle < args.max_cycles:
        events = sim.step()["events"]
        if args.trace:
            print(*events, sep="\n")
    snap = sim.snapshot()
    if not sim.done:
        print(f"WARNING: stopped after {args.max_cycles} cycles (infinite loop or deadlock?)")

    width = max(len(r["text"]) for r in snap["timeline"])
    print(f"\n{'#':>3} {'PC':>3}  {'Instruction':<{width}}  Issue Start Finish Write Commit")
    for r in snap["timeline"]:
        stages = (r["issue"], r["exec_start"], r["exec_end"], r["write"], r["commit"])
        print(f"{r['seq']:>3} {r['pc']:>3}  {r['text']:<{width}}  "
              + " ".join(f"{show(s):>{w}}" for s, w in zip(stages, (5, 5, 6, 5, 6)))
              + ("  (flushed)" if r["flushed"] else ""))

    s = snap["stats"]
    print(f"\nTotal cycles           : {s['cycles']}")
    print(f"Instructions completed : {s['committed']}")
    print(f"IPC                    : {s['ipc']:.3f}")
    print(f"Conditional branches   : {s['branches']}")
    print(f"Mispredictions         : {s['mispredictions']}  ({s['mispredict_pct']:.1f}%)")
    print("Registers              : " + " ".join(f"R{i}={v}" for i, v in enumerate(snap["regs"])))
    print("Memory                 : " + " ".join(f"[{a}]={v}" for a, v in sorted(snap["memory"].items())))


if __name__ == "__main__":
    main()
