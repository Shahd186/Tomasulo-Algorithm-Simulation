# femTomas user guide

Run `python "Source Code/gui/app.py"` from the project root with Python 3.10+ and Tkinter. Once Member A's core is in the checkout, this launches the real simulator. Use `python "Source Code/gui/app.py" --demo` to reproduce the illustrated walkthrough below. These screenshots come from the GUI's scripted demonstration.

## Load a program

1. Type instructions in **Program** or choose **Open .asm**. Set the starting word address. Each instruction occupies one word address.
2. To initialize data, enter the word address and value beside **Add**, or choose **Open data .txt**. The file takes one address/value pair per line. Select a row and press **Remove** to delete it.
3. Choose **Assemble & Load**. A malformed line is reported below the button. Correct the input and load again. A successful load opens cycle 0.

![Loaded sample at cycle 0](Report%20Assets/01-loaded.png)

## Follow a branch cycle by cycle

1. In the built-in sample, the first instruction is `BEQ R0, R0, 1`. Press **Step** twice. At cycle 2 the BEQ resolves taken while the fall-through ADD has issued. Open **Reorder buffer** to see both entries and their HEAD and TAIL markers.
2. Open **Reservation stations** to see all ten slots. Grey slots are idle and yellow cells have changed since the previous view. The **Registers** tab shows the register status and register file side by side. **Memory watch** shows initialized and accessed data words.

![The branch and the fall-through ADD are in flight](Report%20Assets/02-issue.png)

3. Press **Step** twice more. At cycle 4 the branch commits, the ADD is flushed, and the PC redirects to the LOAD. The timing row remains visible in red with no commit cycle. The event log describes the flush. Use **Step back** to revisit cycle 3.

![Cycle 4 shows the flushed ADD](Report%20Assets/03-flush.png)

4. Choose **Run to end**. The demo LOAD commits at cycle 11. R3 is 7. The event log and timing table show the final commit. The metrics show 2 commits, 0.182 IPC, and 1 misprediction out of 1 conditional branch.

![Completed demo and final register state](Report%20Assets/04-results.png)

**Run N cycles** uses the adjacent count. **Stop** pauses a run. **Reset** restores the loaded program and initial memory to cycle 0. Use **Assemble & Load** again after editing the program or data.

## Integration checks for the report

Open each assembly file and matching data file in `Test/` with start address 0. Run to completion and compare against its `expected_*.txt` file. Record actual cycles, commits, IPC, BEQs, mispredictions, and any timing differences. Capture one final GUI screenshot per program for the report. The expected traces are hand-derived from the shared work plan. Measurements and final screenshots for these three programs are pending the real simulator.
