"""Scripted snapshots for the GUI demo. This fixture does not execute programs."""

from copy import deepcopy


DEMO_PROGRAM = "BEQ R0, R0, 1\nADD R2, R0, R0\nLOAD R3, 10(R0)"
DEMO_DATA = {10: 7}
STATIONS = ("LOAD1", "LOAD2", "STORE1", "BEQ1", "BEQ2", "CALL/RET1",
            "ADD/SUB1", "ADD/SUB2", "NOR1", "MUL1")


def _timing(seq, pc, text, cycle, stages, flushed_at=None):
    names = ("issue", "exec_start", "exec_end", "write", "commit")
    return dict(seq=seq, pc=pc, text=text,
                flushed=flushed_at is not None and cycle >= flushed_at,
                **{key: time if time is not None and time <= cycle else None
                   for key, time in zip(names, stages)})


class FakeSimulator:
    """Replay a taken branch, a wrong-path ADD, and a committed LOAD."""

    def __init__(self, program, start_addr, data):
        self.program = program
        self.data = dict(data)
        self.start_addr = start_addr
        self.cycle = 0

    @property
    def done(self):
        return self.cycle == 11

    def reset(self):
        self.cycle = 0
        return self.snapshot()

    def step(self):
        self.cycle = min(11, self.cycle + 1)
        return self.snapshot()

    def step_back(self):
        self.cycle = max(0, self.cycle - 1)
        return self.snapshot()

    def run(self, max_cycles=10_000):
        self.cycle = min(11, self.cycle + max_cycles)
        return self.snapshot()

    def snapshot(self):
        c = self.cycle
        start = self.start_addr
        loaded = self.data.get(10, 0)
        entries = ((0, (1, 2, 2, 3, 4), None, "BEQ1", None),
                   (1, (2, 3, None, None, None), 4, "ADD/SUB1", 2),
                   (2, (5, 6, 9, 10, 11), None, "LOAD1", 3))
        timeline, rob = [], []
        rs = {name: dict(name=name, busy=False) for name in STATIONS}
        tags = {f"R{i}": None for i in range(8)}
        for seq, stages, flushed_at, station, register in entries:
            if c < stages[0]:
                continue
            instruction = self.program[seq]
            row = _timing(seq, start + seq, instruction.text, c, stages, flushed_at)
            timeline.append(row)
            if row["flushed"] or row["commit"] is not None:
                continue
            written = row["write"] is not None
            executing = row["exec_start"] is not None
            dest = f"R{register}" if register is not None else None
            rob.append(dict(id=seq, busy=True, text=instruction.text, dest=dest,
                            value=loaded if written and seq == 2 else None, ready=written,
                            state="Written" if written else "Executing" if executing else "Issued"))
            if dest is not None:
                tags[dest] = seq
            if not written:
                remaining = max(0, (stages[2] or 4) - c) if executing else None
                rs[station].update(busy=True, op=instruction.op, vj=0, vk=0 if seq < 2 else None,
                                   a=10 if seq == 2 and c >= 7 else None, dest=seq,
                                   remaining=remaining, text=instruction.text)
        for index, row in enumerate(rob):
            row.update(head=index == 0, tail=index == len(rob) - 1)
        events = {
            1: ["Issued BEQ and predicted it not taken."],
            2: ["BEQ resolved taken. Issued the fall-through ADD."],
            3: ["BEQ wrote its result. The ADD began execution."],
            4: ["BEQ committed. Flushed the wrong-path ADD and redirected the PC."],
            5: ["Issued the LOAD at the branch target."],
            7: ["LOAD finished computing address 10."],
            9: ["LOAD finished reading memory."],
            10: ["LOAD wrote its value to the ROB."],
            11: ["LOAD committed its value to R3."],
        }
        committed = int(c >= 4) + int(c >= 11)
        memory = dict(self.data)
        if c >= 9:
            memory[10] = loaded
        return deepcopy(dict(
            cycle=c, pc=start + (0 if c == 0 else 1 if c == 1 else 2 if c < 5 else 3),
            done=self.done, rs=list(rs.values()), rob=rob, reg_status=tags,
            regs=[0, 0, 0, loaded if self.done else 0, 0, 0, 0, 0], memory=memory,
            timeline=timeline, events=events.get(c, []),
            stats=dict(cycles=c, committed=committed, branches=int(c >= 4),
                       mispredictions=int(c >= 4), ipc=committed / c if c else 0,
                       mispredict_pct=100 if c >= 4 else 0),
        ))
