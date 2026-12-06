"""femTomas ISA definitions shared by the parser, the simulator core and the GUI."""
from __future__ import annotations

from dataclasses import dataclass

NUM_REGS = 8                 # R0..R7, R0 is hard-wired to 0
WORD_MASK = 0xFFFF           # 16-bit words and addresses
ROB_SIZE = 8

ALU_OPS = ("ADD", "SUB", "NOR", "MUL")

# Functional-unit class of every instruction, its stations, and their names.
UNIT_OF = {"LOAD": "LOAD", "STORE": "STORE", "BEQ": "BEQ", "CALL": "CALLRET", "RET": "CALLRET",
           "ADD": "ADDSUB", "SUB": "ADDSUB", "NOR": "NOR", "MUL": "MUL"}
UNIT_ORDER = ("LOAD", "STORE", "BEQ", "CALLRET", "ADDSUB", "NOR", "MUL")
RS_COUNT = {"LOAD": 2, "STORE": 1, "BEQ": 2, "CALLRET": 1, "ADDSUB": 2, "NOR": 1, "MUL": 1}
RS_PREFIX = {"LOAD": "LOAD", "STORE": "STORE", "BEQ": "BEQ", "CALLRET": "CALL/RET",
             "ADDSUB": "ADD", "NOR": "NOR", "MUL": "MUL"}

# Execute-stage length in cycles.  LOAD = 2 (address) + 2 (memory read); STORE = 2 (address),
# its 2-cycle memory write happens during commit.
LATENCY = {"LOAD": 4, "STORE": 2, "BEQ": 1, "CALL": 1, "RET": 1,
           "ADD": 2, "SUB": 2, "NOR": 1, "MUL": 12}


def to16(x: int) -> int:
    """Wrap an integer to an unsigned 16-bit word."""
    return x & WORD_MASK


def alu_compute(op: str, b: int, c: int) -> int:
    if op == "ADD":
        return to16(b + c)
    if op == "SUB":
        return to16(b - c)
    if op == "NOR":
        return to16(~(b | c))
    return to16(b * c)                      # MUL keeps the low 16 bits of the product


@dataclass
class Instruction:
    op: str                  # 'LOAD','STORE','BEQ','CALL','RET','ADD','SUB','NOR','MUL'
    rA: int | None = None
    rB: int | None = None
    rC: int | None = None
    imm: int | None = None   # signed offset (already sign-extended by the parser)
    text: str = ""           # original line, for display
    addr: int = 0            # instruction address (word address)


def reads(instr: Instruction) -> tuple[int, ...]:
    """Source registers in (Vj, Vk) order.  STORE reads its base register, then the value."""
    if instr.op in ALU_OPS:
        return instr.rB, instr.rC
    return {"LOAD": (instr.rB,), "STORE": (instr.rB, instr.rA), "BEQ": (instr.rA, instr.rB),
            "CALL": (), "RET": (1,)}[instr.op]


def writes(instr: Instruction) -> int | None:
    """Destination register, or None when the instruction writes none."""
    if instr.op in ALU_OPS or instr.op == "LOAD":
        return instr.rA
    return 1 if instr.op == "CALL" else None
