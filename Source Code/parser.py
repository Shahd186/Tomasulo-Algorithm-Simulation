"""Parse femTomas program and data files."""

import re
from dataclasses import dataclass


try:
    from isa import Instruction
except ModuleNotFoundError as error:
    if error.name != "isa":
        raise

    @dataclass
    class Instruction:
        """Contract-compatible instruction for standalone GUI development."""

        op: str
        rA: int | None
        rB: int | None
        rC: int | None
        imm: int | None
        text: str
        addr: int


def parse_integer(text):
    """Accept signed decimal or hexadecimal, including decimal leading zeroes."""
    token = text.strip()
    if not re.fullmatch(r"[+-]?(?:[0-9]+|0[xX][0-9a-fA-F]+)", token):
        raise ValueError(f"invalid integer {token!r}")
    return int(token, 16 if token.lstrip("+-").lower().startswith("0x") else 10)


def _bounded(value, low, high, label):
    if not low <= value <= high:
        raise ValueError(f"{label} must be between {low} and {high}")
    return value


def _register(token):
    if not re.fullmatch(r"R[0-7]", token, re.IGNORECASE):
        raise ValueError(f"expected R0 through R7, got {token!r}")
    return int(token[1])


def _lines(text):
    for number, raw in enumerate(text.splitlines(), 1):
        line = re.split(r"[#;]", raw, maxsplit=1)[0].strip()
        if line:
            yield number, line


def _operands(op, args):
    r_a = r_b = r_c = imm = None
    if op in {"LOAD", "STORE"}:
        match = re.fullmatch(r"([^\s,]+)(?:\s*,\s*|\s+)([^\s(),]+)\s*\(\s*([^\s(),]+)\s*\)", args)
        if not match:
            raise ValueError(f"expected {op} register, offset(base)")
        reg, offset, base = match.groups()
        r_a, r_b = _register(reg), _register(base)
        imm = _bounded(parse_integer(offset), -16, 15, "offset")
    elif op in {"ADD", "SUB", "NOR", "MUL", "BEQ"}:
        pieces = re.split(r"\s*,\s*|\s+", args)
        if len(pieces) != 3 or not all(pieces):
            raise ValueError(f"{op} requires three operands")
        r_a, r_b = map(_register, pieces[:2])
        if op == "BEQ":
            imm = _bounded(parse_integer(pieces[2]), -16, 15, "offset")
        else:
            r_c = _register(pieces[2])
    elif op == "CALL":
        imm = _bounded(parse_integer(args), -64, 63, "CALL offset")
    elif op == "RET":
        if args:
            raise ValueError("RET takes no operands")
    else:
        raise ValueError(f"unknown opcode {op!r}")
    return r_a, r_b, r_c, imm


def parse_program(text: str, start_addr: int) -> list[Instruction]:
    _bounded(start_addr, 0, 65535, "start address")
    program = []
    for number, line in _lines(text):
        try:
            address = _bounded(start_addr + len(program), 0, 65535, "instruction address")
            fields = line.split(maxsplit=1)
            op = fields[0].upper()
            args = fields[1] if len(fields) == 2 else ""
            r_a, r_b, r_c, imm = _operands(op, args)
            program.append(Instruction(op=op, rA=r_a, rB=r_b, rC=r_c,
                                       imm=imm, text=line, addr=address))
        except ValueError as error:
            raise ValueError(f"Program line {number}: {error}") from error
    if not program:
        raise ValueError("Enter at least one instruction.")
    return program


def parse_data(text: str) -> dict[int, int]:
    data = {}
    for number, line in _lines(text):
        try:
            fields = line.split()
            if len(fields) != 2:
                raise ValueError("expected an address and a value")
            address, value = map(parse_integer, fields)
            _bounded(address, 0, 65535, "memory address")
            _bounded(value, -32768, 65535, "16-bit value")
            if address in data:
                raise ValueError(f"duplicate memory address {address}")
            data[address] = value & 0xFFFF
        except ValueError as error:
            raise ValueError(f"Data line {number}: {error}") from error
    return data
