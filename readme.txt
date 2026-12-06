femTomas | CSCE 3301 Project 2

Group members and student IDs (fill in before submission):
  Member A: ____________________
  Member B: ____________________

Requirements: Python 3.10 or newer with Tkinter (test: python -m tkinter).

Run from the project root:
  python "Source Code/gui/app.py"
  python "Source Code/gui/app.py" --demo

The first command uses Member A's Simulator. The second replays a built-in
synthetic branch example and is available while the core is in development.
For the planned console entry point after integration:
  python "Source Code/cli.py" Test/prog1_alu.asm Test/prog1_alu.txt --start 0

The program editor accepts the nine assignment instructions, decimal or
hexadecimal operands, optional commas, and # or ; comments. CALL uses a signed
PC-relative numeric offset (target = PC + 1 + offset). Initial data files have
one word-address/value pair per line. Signed values are stored as 16-bit words.
The core design in the work plan assumes speculative execution with an
always-not-taken BEQ predictor and a ROB. Confirm and record the final core
timing assumptions at integration.

Release status:
  Parser, demo GUI, test inputs and expected behavior are available.
  Real runs, measured results, and CLI verification require Member A's core.
  The scripted demonstration is for the interface walkthrough only.

See Member B User Guide.md for the illustrated walkthrough.
