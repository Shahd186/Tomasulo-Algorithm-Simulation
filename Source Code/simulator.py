"""femTomas: cycle-accurate speculative Tomasulo simulator (reorder buffer, always-not-taken BEQ).

Every cycle runs  commit -> write -> execute -> issue, each stage reading the state left at the
end of the previous cycle.  Timing rules:
  issue   in order, one per cycle; needs a free station of the right class and a free ROB slot.
  execute earliest the cycle after issue, once both operands are known (a value written on the
          CDB in cycle W lets a waiting station start in W+1).  Start s, latency L -> ends s+L-1.
          A LOAD's memory phase additionally waits while an older STORE has an unknown or equal
          address (no store-to-load forwarding).
  write   one result per cycle on the single CDB, oldest instruction first, the cycle after
          execute ends.  BEQ and STORE use it to mark their ROB entry ready.
  commit  in order, one per cycle, the cycle after write.  A STORE takes two cycles and writes
          memory in the second.  A taken BEQ flushes everything younger and redirects the PC.
  CALL/RET stall issue until they write their target.  Stations and ROB slots freed in cycle c
  are reusable from c+1, and issue restarts the cycle after a flush or redirect.
"""
from __future__ import annotations

import copy
from collections import deque
from dataclasses import asdict, dataclass
from typing import Optional

from isa import (ALU_OPS, LATENCY, NUM_REGS, ROB_SIZE, RS_COUNT, RS_PREFIX, UNIT_OF, UNIT_ORDER,
                 Instruction, alu_compute, reads, to16, writes)


@dataclass
class RSEntry:
    """A reservation station together with its dedicated functional unit."""
    name: str
    unit: str
    busy: bool = False
    op: Optional[str] = None
    vj: Optional[int] = None
    vk: Optional[int] = None
    qj: Optional[int] = None       # ROB id still producing vj / vk, None once the value is known
    qk: Optional[int] = None
    a: Optional[int] = None        # immediate, replaced by the effective address for LOAD
    dest: Optional[int] = None     # ROB id of this instruction
    seq: Optional[int] = None      # dynamic instruction number
    ready_cycle: int = 0           # cycle in which the last operand arrived
    started: bool = False
    finished: bool = False         # execute done, waiting for the CDB
    written: bool = False
    remaining: int = 0
    result: Optional[int] = None
    done_cycle: Optional[int] = None
    text: str = ""

    def clear(self) -> None:
        self.__init__(self.name, self.unit)


@dataclass
class ROBEntry:
    id: int                        # slot index + 1, stable for the GUI
    busy: bool = False
    seq: Optional[int] = None
    pc: Optional[int] = None
    op: Optional[str] = None
    text: str = ""
    dest_reg: Optional[int] = None
    value: Optional[int] = None    # register result, or the value a STORE will write
    ready: bool = False
    state: str = ""                # Issued / Executing / Written / Committing
    write_cycle: Optional[int] = None
    address: Optional[int] = None  # STORE effective address
    taken: Optional[bool] = None   # BEQ outcome
    target: Optional[int] = None   # BEQ / CALL / RET target

    def clear(self) -> None:
        self.__init__(self.id)


@dataclass
class TimelineRow:
    seq: int
    pc: int
    text: str
    issue: Optional[int] = None
    exec_start: Optional[int] = None
    exec_end: Optional[int] = None
    write: Optional[int] = None
    commit: Optional[int] = None
    flushed: bool = False


class Simulator:
    _STATE = ("cycle", "pc", "stalled", "seq_counter", "regs", "reg_status", "mem", "rs", "rob",
              "rob_head", "rob_count", "timeline", "committed", "branches", "mispredictions",
              "events")

    def __init__(self, program: list[Instruction], start_addr: int = 0,
                 data: Optional[dict[int, int]] = None, init_regs: Optional[dict[int, int]] = None):
        self.program = {ins.addr: ins for ins in program}
        self.start_addr = start_addr
        self._init_data = dict(data or {})
        self._init_regs = dict(init_regs or {})
        self._history: deque = deque(maxlen=5000)       # snapshots for step_back()
        self._setup()

    def _setup(self) -> None:
        self.cycle, self.pc, self.stalled, self.seq_counter = 0, self.start_addr, False, 0
        self.regs = [0] * NUM_REGS
        for r, v in self._init_regs.items():
            self.regs[r] = v
        self.reg_status: list[Optional[int]] = [None] * NUM_REGS     # ROB id of the pending writer
        self.mem = dict(self._init_data)
        self.rs = [RSEntry(f"{RS_PREFIX[u]}{i + 1}", u) for u in UNIT_ORDER for i in range(RS_COUNT[u])]
        self.rob = [ROBEntry(i + 1) for i in range(ROB_SIZE)]
        self.rob_head = self.rob_count = 0
        self.timeline: list[TimelineRow] = []
        self.committed = self.branches = self.mispredictions = 0
        self.events: list[str] = []
        self._history.clear()

    # ---- public API ----------------------------------------------------------------------
    @property
    def done(self) -> bool:
        return self.pc not in self.program and self.rob_count == 0

    def reset(self) -> dict:
        self._setup()
        return self.snapshot()

    def step(self) -> dict:
        """Advance one clock cycle and return the snapshot."""
        if self.done:
            return self.snapshot()
        self._history.append(copy.deepcopy({k: getattr(self, k) for k in self._STATE}))
        self.cycle += 1
        self.events = []
        self._free_rs: list[RSEntry] = []       # released at the end of the cycle
        self._pop_rob = False
        self._redirect: Optional[int] = None    # new PC, applied at the end of the cycle

        self._commit()
        self._write()
        self._execute()
        self._issue()

        for rs in self._free_rs:
            rs.clear()
        if self._pop_rob:
            self.rob[self.rob_head].clear()
            self.rob_head = (self.rob_head + 1) % ROB_SIZE
            self.rob_count -= 1
        if self._redirect is not None:
            self.pc, self.stalled = self._redirect, False
        return self.snapshot()

    def step_back(self) -> dict:
        """Undo the last cycle (no-op at cycle 0)."""
        if self._history:
            for k, v in self._history.pop().items():
                setattr(self, k, v)
        return self.snapshot()

    def run(self, max_cycles: int = 10_000) -> dict:
        while not self.done and self.cycle < max_cycles:
            self.step()
        return dict(self.snapshot(), timed_out=not self.done)

    # ---- stages --------------------------------------------------------------------------
    def _event(self, msg: str) -> None:
        self.events.append(f"C{self.cycle}: {msg}")

    def _operand(self, reg: int) -> tuple[Optional[int], Optional[int]]:
        """(value, None) when known now, else (None, id of the ROB entry that will produce it)."""
        tag = self.reg_status[reg] if reg else None
        if tag is None:
            return self.regs[reg], None
        producer = self.rob[tag - 1]
        return (producer.value, None) if producer.ready else (None, tag)

    def _issue(self) -> None:
        instr = None if self.stalled else self.program.get(self.pc)
        if instr is None:
            return
        unit = UNIT_OF[instr.op]
        rs = next((r for r in self.rs if r.unit == unit and not r.busy), None)
        if self.rob_count == ROB_SIZE or rs is None:
            self._event(f"issue stalled ({instr.text}): "
                        + ("ROB full" if self.rob_count == ROB_SIZE else f"no free {RS_PREFIX[unit]} station"))
            return

        seq, self.seq_counter = self.seq_counter, self.seq_counter + 1
        entry = self.rob[(self.rob_head + self.rob_count) % ROB_SIZE]
        entry.busy, entry.seq, entry.pc, entry.op, entry.text = True, seq, instr.addr, instr.op, instr.text
        entry.dest_reg, entry.state = writes(instr), "Issued"
        operands = [self._operand(r) for r in reads(instr)] + [(None, None)] * 2
        (vj, qj), (vk, qk) = operands[:2]
        rs.busy, rs.op, rs.dest, rs.seq, rs.text, rs.a = True, instr.op, entry.id, seq, instr.text, instr.imm
        rs.vj, rs.qj, rs.vk, rs.qk = vj, qj, vk, qk
        rs.ready_cycle = self.cycle                      # cannot start before the next cycle
        if entry.dest_reg:                               # R0 is never renamed
            self.reg_status[entry.dest_reg] = entry.id
        self.rob_count += 1
        self.timeline.append(TimelineRow(seq, instr.addr, instr.text, issue=self.cycle))
        self._event(f"{instr.text} issued -> {rs.name}, ROB{entry.id}")
        self.pc += 1
        self.stalled = instr.op in ("CALL", "RET")       # wait for the target

    def _execute(self) -> None:
        for rs in self.rs:
            if not rs.busy or rs.finished:
                continue
            row = self.timeline[rs.seq]
            if not rs.started:
                if rs.qj is not None or rs.qk is not None or rs.ready_cycle >= self.cycle:
                    continue
                rs.started, rs.remaining, row.exec_start = True, LATENCY[rs.op], self.cycle
                self.rob[rs.dest - 1].state = "Executing"
                self._event(f"{rs.text} starts executing in {rs.name}")
            if rs.op == "LOAD" and rs.remaining == 2 and self._older_store_conflicts(rs):
                continue                                  # address known, memory read must wait
            rs.remaining -= 1
            if rs.op == "LOAD" and rs.remaining == 2:     # the 2-cycle address computation is done
                rs.a = to16(rs.vj + rs.a)
            if rs.remaining == 0:
                rs.finished, rs.done_cycle, row.exec_end = True, self.cycle, self.cycle
                self._finish(rs)
                self._event(f"{rs.text} finished executing")

    def _older_store_conflicts(self, load: RSEntry) -> bool:
        """An older uncommitted STORE with an unknown or identical address blocks the read.
        (Stations run in order LOAD < STORE, so a store's address becomes visible a cycle later.)"""
        return any(e.busy and e.op == "STORE" and e.seq < load.seq and e.address in (None, load.a)
                   for e in self.rob)

    def _finish(self, rs: RSEntry) -> None:
        """Compute the execute-stage outcome of an instruction."""
        entry = self.rob[rs.dest - 1]
        if rs.op in ALU_OPS:
            rs.result = alu_compute(rs.op, rs.vj, rs.vk)
        elif rs.op == "LOAD":
            rs.result = self.mem.get(rs.a, 0)
        elif rs.op == "STORE":
            entry.address, rs.result = to16(rs.vj + rs.a), rs.vk
        elif rs.op == "BEQ":
            entry.taken, entry.target = rs.vj == rs.vk, entry.pc + 1 + rs.a
        elif rs.op == "CALL":
            rs.result, entry.target = entry.pc + 1, entry.pc + 1 + rs.a
        else:                                             # RET
            entry.target = rs.vj

    def _write(self) -> None:
        waiting = [r for r in self.rs if r.finished and not r.written and r.done_cycle < self.cycle]
        if not waiting:
            return
        rs = min(waiting, key=lambda r: r.seq)            # oldest first on the single CDB
        entry = self.rob[rs.dest - 1]
        entry.value, entry.ready, entry.state, entry.write_cycle = rs.result, True, "Written", self.cycle
        for other in self.rs:                             # broadcast to the waiting stations
            if rs.dest in (other.qj, other.qk):
                if other.qj == rs.dest:
                    other.vj, other.qj = rs.result, None
                if other.qk == rs.dest:
                    other.vk, other.qk = rs.result, None
                other.ready_cycle = self.cycle
        if rs.op in ("CALL", "RET"):
            self._redirect = entry.target
        self.timeline[rs.seq].write = self.cycle
        rs.written = True
        self._free_rs.append(rs)
        self._event(f"{rs.text} (ROB{entry.id}) wrote its result")

    def _commit(self) -> None:
        if self.rob_count == 0:
            return
        head = self.rob[self.rob_head]
        if not head.ready or head.write_cycle >= self.cycle:
            return
        if head.op == "STORE" and head.state != "Committing":     # first of the two commit cycles
            head.state = "Committing"
            self._event(f"{head.text} (ROB{head.id}) started its memory write")
            return
        if head.op == "STORE":
            self.mem[head.address] = head.value
        elif head.dest_reg:
            self.regs[head.dest_reg] = head.value
            if self.reg_status[head.dest_reg] == head.id:        # a younger writer may own the tag
                self.reg_status[head.dest_reg] = None
        self.timeline[head.seq].commit = self.cycle
        self.committed += 1
        self._pop_rob = True
        self._event(f"{head.text} (ROB{head.id}) committed")
        if head.op == "BEQ":
            self.branches += 1
            if head.taken:
                self._flush(head)

    def _flush(self, beq: ROBEntry) -> None:
        """A taken BEQ was mispredicted: drop everything younger and restart at its target.
        The BEQ is the ROB head and its station is already free, so every station still busy
        belongs to a younger (wrong-path) instruction, and no older register writer is pending."""
        self.mispredictions += 1
        for rs in self.rs:
            rs.clear()
        for entry in self.rob:
            if entry is not beq:
                entry.clear()
        self.rob_count = 1                                # only the BEQ, popped at the end of the cycle
        self.reg_status = [None] * NUM_REGS
        for row in self.timeline[beq.seq + 1:]:
            row.flushed = True
        self.stalled, self._redirect = True, beq.target
        self._event(f"{beq.text} was taken: flushed younger instructions, PC -> {beq.target}")

    # ---- snapshot --------------------------------------------------------------------------
    def stats(self) -> dict:
        return {"cycles": self.cycle, "committed": self.committed, "branches": self.branches,
                "mispredictions": self.mispredictions,
                "ipc": self.committed / self.cycle if self.cycle else 0.0,
                "mispredict_pct": 100.0 * self.mispredictions / self.branches if self.branches else 0.0}

    def snapshot(self) -> dict:
        tail = (self.rob_head + self.rob_count) % ROB_SIZE
        return {
            "cycle": self.cycle, "pc": self.pc, "done": self.done,
            "rs": [{"name": r.name, "busy": r.busy, "op": r.op, "vj": r.vj, "vk": r.vk,
                    "qj": r.qj, "qk": r.qk, "a": r.a, "dest": r.dest, "remaining": r.remaining,
                    "text": r.text} for r in self.rs],
            "rob": [{"id": e.id, "busy": e.busy, "text": e.text, "state": e.state,
                     "dest": f"R{e.dest_reg}" if e.dest_reg is not None else None,
                     "value": e.value, "ready": e.ready,
                     "head": i == self.rob_head and self.rob_count > 0, "tail": i == tail}
                    for i, e in enumerate(self.rob)],
            "reg_status": {f"R{i}": t for i, t in enumerate(self.reg_status)},
            "regs": list(self.regs), "memory": dict(self.mem),
            "timeline": [asdict(row) for row in self.timeline],
            "stats": self.stats(), "events": list(self.events),
        }
