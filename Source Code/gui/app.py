"""Run the educational femTomas interface with Python 3.10+ and Tk."""

import argparse
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fake_sim import DEMO_DATA, DEMO_PROGRAM, FakeSimulator
from parser import parse_data, parse_integer, parse_program
from views import SnapshotTable


def columns(spec):
    return [(key, label, int(width)) for key, label, width in
            (field.split(":") for field in spec.split("|"))]


class App:
    def __init__(self, root, factory, demo=False):
        self.root, self.factory, self.demo = root, factory, demo
        self.sim = None
        self.pending = None
        self.remaining = 0
        self.buttons = {}
        self.cycle = tk.StringVar(value="Cycle 0")
        self.state = tk.StringVar(value="Enter a program to begin.")
        self.error = tk.StringVar()
        self.metrics = tk.StringVar()
        self.start = tk.StringVar(value="0")
        self.address = tk.StringVar()
        self.value = tk.StringVar()
        self.count = tk.StringVar(value="10")

        root.title("femTomas | Educational simulator")
        root.geometry("1320x830")
        root.minsize(900, 650)
        root.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"), foreground="#163b42")
        style.configure("Cycle.TLabel", font=("Segoe UI", 15, "bold"), foreground="#006860")
        style.configure("Error.TLabel", foreground="#a12733")
        style.configure("Treeview", rowheight=22)
        frame = ttk.Frame(root, padding=14)
        frame.pack(fill="both", expand=True)
        header = ttk.Frame(frame)
        header.pack(fill="x", pady=(0, 8))
        ttk.Label(header, text="femTomas", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="Scripted demo • sample program only" if demo else "Tomasulo cycle explorer").pack(side="left", padx=16)
        ttk.Label(header, textvariable=self.cycle, style="Cycle.TLabel").pack(side="right")
        body = ttk.Panedwindow(frame, orient="horizontal")
        body.pack(fill="both", expand=True)
        inputs = ttk.Frame(body, padding=(0, 0, 10, 0), width=315)
        workspace = ttk.Frame(body, width=820)
        body.add(inputs, weight=0)
        body.add(workspace, weight=1)
        self._build_inputs(inputs)
        self._build_workspace(workspace)
        if demo:
            self.program.insert("1.0", DEMO_PROGRAM)
            for address, value in DEMO_DATA.items():
                self.memory_inputs.insert("", "end", values=(address, value))
            self.load()
        else:
            self._sync_controls()

    def _build_inputs(self, panel):
        header = ttk.Frame(panel)
        header.pack(fill="x")
        ttk.Label(header, text="Program").pack(side="left")
        ttk.Button(header, text="Open .asm", command=self.open_program).pack(side="right")
        editor = ttk.Frame(panel)
        editor.pack(fill="both", expand=True, pady=(5, 8))
        self.program = tk.Text(editor, width=29, height=12, wrap="none", undo=True,
                               font=("Consolas", 11))
        scroll = ttk.Scrollbar(editor, command=self.program.yview)
        horizontal = ttk.Scrollbar(editor, orient="horizontal", command=self.program.xview)
        self.program.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        self.program.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        editor.columnconfigure(0, weight=1)
        editor.rowconfigure(0, weight=1)
        row = ttk.Frame(panel)
        row.pack(fill="x", pady=(0, 12))
        ttk.Label(row, text="Start address").pack(side="left")
        ttk.Entry(row, textvariable=self.start, width=11).pack(side="right")
        row = ttk.Frame(panel)
        row.pack(fill="x")
        ttk.Label(row, text="Initial memory").pack(side="left")
        ttk.Button(row, text="Open data .txt", command=self.open_data).pack(side="right")
        memory_frame = ttk.Frame(panel)
        memory_frame.pack(fill="x", pady=5)
        self.memory_inputs = ttk.Treeview(memory_frame, columns=("address", "value"),
                                          show="headings", height=5)
        self.memory_inputs.heading("address", text="Address")
        self.memory_inputs.heading("value", text="Value")
        for key in ("address", "value"):
            self.memory_inputs.column(key, width=110)
        scroll = ttk.Scrollbar(memory_frame, command=self.memory_inputs.yview)
        self.memory_inputs.configure(yscrollcommand=scroll.set)
        self.memory_inputs.pack(side="left", fill="x", expand=True)
        scroll.pack(side="right", fill="y")
        row = ttk.Frame(panel)
        row.pack(fill="x", pady=(0, 8))
        ttk.Entry(row, textvariable=self.address, width=7).pack(side="left")
        ttk.Entry(row, textvariable=self.value, width=7).pack(side="left", padx=3)
        ttk.Button(row, text="Add", width=5, command=self.add_data).pack(side="left")
        ttk.Button(row, text="Remove", width=8, command=self.remove_data).pack(side="left", padx=3)
        self.load_button = ttk.Button(panel, text="Assemble & Load", command=self.load)
        self.load_button.pack(fill="x")
        ttk.Label(panel, textvariable=self.error, style="Error.TLabel",
                  wraplength=280).pack(fill="x", pady=6)

    def _build_workspace(self, panel):
        toolbar = ttk.Frame(panel)
        toolbar.pack(fill="x", pady=(0, 8))
        for label, action in (("Reset", self.reset), ("Step back", self.step_back), ("Step", self.step)):
            self.buttons[label] = ttk.Button(toolbar, text=label, command=action)
            self.buttons[label].pack(side="left", padx=(0, 4))
        ttk.Entry(toolbar, textvariable=self.count, width=5).pack(side="left", padx=(6, 4))
        for label, action in (("Run N cycles", self.run_n), ("Run to end", lambda: self.begin_run(10_000)),
                              ("Stop", self.stop)):
            self.buttons[label] = ttk.Button(toolbar, text=label, command=action)
            self.buttons[label].pack(side="left", padx=(0, 4))
        ttk.Label(panel, textvariable=self.state).pack(fill="x", pady=(0, 6))

        tabs = self.tabs = ttk.Notebook(panel)
        tabs.pack(fill="both", expand=True)
        self.rs = SnapshotTable(tabs, columns(
            "name:Station:88|busy:Busy:50|op:Op:58|vj:Vj:50|vk:Vk:50|qj:Qj:50|qk:Qk:50|a:Address:70|dest:Dest:55|remaining:Left:50|text:Instruction:174"), 10)
        self.rob = SnapshotTable(tabs, columns(
            "id:ID:50|pointer:Pointer:110|state:State:105|dest:Dest:70|value:Value:80|ready:Ready:65|text:Instruction:230"))
        registers = ttk.Frame(tabs)
        registers.columnconfigure((0, 1), weight=1)
        registers.rowconfigure(1, weight=1)
        ttk.Label(registers, text="Register status table").grid(row=0, column=0, sticky="w", padx=5)
        ttk.Label(registers, text="Register file").grid(row=0, column=1, sticky="w", padx=5)
        self.tags = SnapshotTable(registers, columns("name:Register:90|tag:ROB producer:120"))
        self.regs = SnapshotTable(registers, columns("name:Register:90|value:Value:120"))
        self.tags.grid(row=1, column=0, sticky="nsew", padx=5)
        self.regs.grid(row=1, column=1, sticky="nsew", padx=5)
        self.memory = SnapshotTable(tabs, columns("address:Address:100|value:Value:150"))
        for widget, label in ((self.rs, "Reservation stations"), (self.rob, "Reorder buffer"),
                              (registers, "Registers"), (self.memory, "Memory watch")):
            tabs.add(widget, text=label)

        result = ttk.LabelFrame(panel, text="Instruction timing", padding=6)
        result.pack(fill="both", expand=True, pady=(8, 0))
        self.timeline = SnapshotTable(result, columns(
            "seq:#:42|pc:PC:48|text:Instruction:160|issue:Issue:56|exec_start:Start:56|exec_end:Finish:56|write:Write:56|commit:Commit:64|outcome:Status:90"), 5)
        self.timeline.pack(fill="both", expand=True)
        ttk.Label(result, textvariable=self.metrics).pack(fill="x")
        log = ttk.LabelFrame(panel, text="Current cycle events", padding=5)
        log.pack(fill="x", pady=(8, 0))
        self.events = tk.Text(log, height=3, width=40, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(log, command=self.events.yview)
        self.events.configure(yscrollcommand=scroll.set)
        self.events.pack(side="left", fill="x", expand=True)
        scroll.pack(side="right", fill="y")

    def _file_text(self, title, types):
        path = filedialog.askopenfilename(parent=self.root, title=title, filetypes=types)
        return Path(path).read_text(encoding="utf-8-sig") if path else None

    def open_program(self):
        try:
            text = self._file_text("Open program", [("Assembly", "*.asm"), ("All files", "*.*")])
            if text is not None:
                self.program.delete("1.0", "end")
                self.program.insert("1.0", text)
                self.error.set("")
        except (OSError, UnicodeError) as error:
            self.error.set(str(error))

    def open_data(self):
        try:
            text = self._file_text("Open initial memory", [("Data", "*.txt"), ("All files", "*.*")])
            if text is not None:
                data = parse_data(text)
                self.remove_data(self.memory_inputs.get_children())
                for address, value in data.items():
                    self.memory_inputs.insert("", "end", values=(address, value))
                self.error.set("")
        except (OSError, UnicodeError, ValueError) as error:
            self.error.set(str(error))

    def _data_text(self):
        return "\n".join(" ".join(map(str, self.memory_inputs.item(item, "values")))
                         for item in self.memory_inputs.get_children())

    def add_data(self):
        try:
            cell = f"{self.address.get()} {self.value.get()}"
            data = parse_data("\n".join((self._data_text(), cell)))
            address = parse_integer(self.address.get())
            self.memory_inputs.insert("", "end", values=(address, data[address]))
            self.address.set("")
            self.value.set("")
            self.error.set("")
        except ValueError as error:
            self.error.set(str(error))

    def remove_data(self, items=None):
        self.memory_inputs.delete(*(self.memory_inputs.selection() if items is None else items))
        self.error.set("")

    def load(self):
        try:
            start = parse_integer(self.start.get())
            program = parse_program(self.program.get("1.0", "end-1c"), start)
            data = parse_data(self._data_text())
            if self.demo:
                sample = parse_program(DEMO_PROGRAM, start)
                signature = lambda rows: [(r.op, r.rA, r.rB, r.rC, r.imm) for r in rows]
                if signature(program) != signature(sample):
                    raise ValueError("Demo mode replays only the built-in sample. Use the core to run other programs.")
            sim = self.factory(program, start, data)
            state = sim.snapshot()
        except (ValueError, RuntimeError) as error:
            self.error.set(str(error))
            return
        self.stop(announce=False)
        self.sim = sim
        self.error.set("")
        self.render(state, highlight=False)

    def render(self, snap, highlight=True):
        self.current_cycle = snap["cycle"]
        self.cycle.set(f"Cycle {self.current_cycle}")
        self.state.set(f"PC {snap['pc']}   •   " + ("Complete" if snap["done"] else "Running" if self.pending else "Ready"))
        self.rs.update_rows(snap["rs"], "name", highlight)
        rob = [dict(row, pointer=" / ".join(label for key, label in
               (("head", "HEAD"), ("tail", "TAIL")) if row.get(key))) for row in snap["rob"]]
        self.rob.update_rows(rob, "id", highlight)
        self.tags.update_rows([dict(name=f"R{i}", tag=snap["reg_status"].get(f"R{i}"))
                               for i in range(8)], "name", highlight)
        self.regs.update_rows([dict(name=f"R{i}", value=value)
                               for i, value in enumerate(snap["regs"])], "name", highlight)
        self.memory.update_rows([dict(address=address, value=value)
                                 for address, value in sorted(snap["memory"].items())], "address", highlight)
        timeline = [dict(row, outcome="Flushed" if row.get("flushed") else
                         "Committed" if row.get("commit") is not None else "In flight")
                    for row in snap["timeline"]]
        self.timeline.update_rows(timeline, "seq", highlight)
        stats = snap["stats"]
        self.metrics.set(f"Cycles {stats['cycles']}   |   Committed {stats['committed']}   |   "
                         f"IPC {stats['ipc']:.3f}   |   BEQ {stats['branches']}   |   "
                         f"Mispredictions {stats['mispredictions']} ({stats['mispredict_pct']:.1f}%)")
        self.events.configure(state="normal")
        self.events.delete("1.0", "end")
        self.events.insert("1.0", "\n".join(snap["events"]) or "No events this cycle.")
        self.events.configure(state="disabled")
        self._sync_controls()

    def _sync_controls(self):
        loaded = self.sim is not None
        running = self.pending is not None
        available = {
            "Reset": loaded,
            "Step back": loaded and not running and self.current_cycle > 0 and
                         callable(getattr(self.sim, "step_back", None)),
            "Step": loaded and not running and not self.sim.done,
            "Run N cycles": loaded and not running and not self.sim.done,
            "Run to end": loaded and not running and not self.sim.done,
            "Stop": running,
        }
        for label, button in self.buttons.items():
            button.state(["!disabled" if available[label] else "disabled"])

    def reset(self):
        self.stop(announce=False)
        self.render(self.sim.reset(), highlight=False)

    def step(self):
        self.render(self.sim.step())

    def step_back(self):
        self.render(self.sim.step_back())

    def run_n(self):
        try:
            count = parse_integer(self.count.get())
            if count < 1:
                raise ValueError("Enter a positive number of cycles.")
        except ValueError as error:
            self.error.set(str(error))
            return
        self.begin_run(count)

    def begin_run(self, count):
        self.error.set("")
        self.remaining = count
        self.pending = self.root.after(1, self._run_batch)
        self.state.set("Running…")
        self._sync_controls()

    def _run_batch(self):
        self.pending = None
        snap = self.sim.snapshot()
        try:
            for _ in range(min(self.remaining, 20)):
                if snap["done"]:
                    break
                snap = self.sim.step()
                self.remaining -= 1
        except (ValueError, RuntimeError) as error:
            self.error.set(str(error))
            self.render(self.sim.snapshot())
            self.state.set("Run interrupted.")
            return
        if self.remaining and not snap["done"]:
            self.pending = self.root.after(1, self._run_batch)
        self.render(snap)
        if not snap["done"] and not self.remaining:
            self.state.set(f"Cycle limit reached at cycle {snap['cycle']}. Step or run to continue.")

    def stop(self, announce=True):
        if self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending = None
            self._sync_controls()
            if announce:
                self.state.set(f"Paused at cycle {self.current_cycle}.")

    def close(self):
        self.stop(announce=False)
        self.root.destroy()


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--demo", action="store_true", help="replay the built-in, scripted demo")
    settings = args.parse_args()
    factory = FakeSimulator
    if not settings.demo:
        try:
            from simulator import Simulator
        except ModuleNotFoundError as error:
            if error.name != "simulator":
                raise
            args.error("simulator.py is unavailable. Launch with --demo to explore the scripted sample.")
        factory = Simulator
    root = tk.Tk()
    App(root, factory, settings.demo)
    root.mainloop()


if __name__ == "__main__":
    main()
