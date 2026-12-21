"""Which words of the card's code hold an address in the card ROM (>4000->5FFF)
and must move by >2000 to the cartridge space (>6000->7FFF).

Three images hold such words: the two 8K ROM banks and the 9900 code the
power-up copies from GROM into low memory (bootcode.py). The code is found
by tracing (dis9900.trace) from the addresses the real card executed
(harness/pcode_trace.cjs, saved in data/exec.json) and from the pointer
tables below. In the code, the address operands move unless listed in
KEEP; immediates move only if listed in MOVE_IMM. Outside the code, words
move only inside the tables listed in TABLES, or one by one in MOVE_DATA.
Everything else in >4000->5FFF that is not moved is reported (unsure()),
for review.
"""
import json
import os

from . import dis9900 as d

ROM_LO, ROM_HI, SHIFT = 0x4000, 0x6000, 0x2000
RAM = "ram"

# Code operands that are NOT this card's ROM: the DSR headers of the other
# cards, read while scanning them (image, address of the instruction).
KEEP = {
    (RAM, 0x2074),   # CB @>2CAC,@>4000   is there a card (>AA)?
    (RAM, 0x207C),   # MOV @>400C,R0      its interrupt list
    (RAM, 0x332A),   # MOV @>400C,R2      its interrupt list
}

# Immediates that are addresses in the card ROM (the other immediates in
# >4000->5FFF are VDP write addresses (>4000 + VDP address), the VDP write
# bit, the GROM write port >5FFE (patched apart) or the DSR space >4000).
MOVE_IMM = {
    ("b0", 0x4232), ("b0", 0x480E), ("b0", 0x4888), ("b0", 0x48AE),
    ("b0", 0x4BF6), ("b0", 0x4C02), ("b0", 0x4C9C), ("b0", 0x4CC0),
    ("b0", 0x5018), ("b0", 0x52E8), ("b0", 0x52F6), ("b0", 0x533E),
    ("b0", 0x5AC2), ("b0", 0x5D56),
    # return addresses of code the trace did not run (the compiler runs it)
    ("b0", 0x4BD6), ("b0", 0x4CD4), ("b0", 0x4D12), ("b0", 0x4D1A), ("b0", 0x50D8),
    ("b0", 0x5D7A), ("b0", 0x5DA8), ("b0", 0x5DBC), ("b0", 0x5DC4), ("b0", 0x5EF4),
    ("b0", 0x5EDE),          # AI R1,>5146: R1 -> a JNE/JEQ/... table, run by X *R1 (>52C4)
    ("b1", 0x4232), ("b1", 0x480E), ("b1", 0x5330), ("b1", 0x53A2),
    ("b1", 0x53CE),
}

# Tables of addresses (image, first, last word address): every word in
# >4000->5FFF moves.
TABLES = [
    (RAM, 0x2C68, 0x2C8C, "bios"),   # unit drivers (read/write...): bank 1
    (RAM, 0x2DB2, 0x2FB0, "desc"),   # p-code opcode dispatch table
    (RAM, 0x2FB2, 0x2FFC, "code"),   # BIOS jump table (ROM >4DA8: B *R2)
]
# "desc": the entry points to a word (the operand decoder: a scratchpad
# routine or the next word) followed by the handler's code.

# Single data words that move: in the RAM code, operands of code that did
# not run in the trace, and a vector.
MOVE_DATA = {(RAM, a) for a in (0x2176, 0x2AB0, 0x34C6, 0x34F0, 0x34FE, 0x3504,
                                0x3508, 0x350E, 0x3556, 0x3564)}
# The cassette driver (bank 1 >5B22->5F5B, unit #31 TAPE): nothing ran it
# in the trace, and its code reaches routines through registers (BL *R9,
# B *R6) and passes text addresses inline (BLWP @>478E / DATA >5F40,...).
# Reviewed word by word: every word in >4000->5FFF from >5B22 to >5F05 is
# an address (code, constants in the common 4K, its prompts); from >5F06
# on, the prompts' text, none.
CASSETTE_CODE = (0x5B22, 0x5F06)
CASSETTE_TEXT = (0x5F06, 0x5F5C)

# A jump table in bank 1 (MOV @>5F8C(R4),R4 / B *R4): its first two words
# were traced as instructions (the code they point to runs right after).
MOVE_DATA |= {("b1", 0x5F8C), ("b1", 0x5F8E)}

# Text in the RAM code: the p-System's messages and the Pascal reserved
# words (>308E->3249). Never moved.
RAM_TEXT = [(0x2416, 0x2517), (0x2AF8, 0x2B25), (0x308E, 0x3249)]

# Words never moved (text, masks...): (image, word address).
KEEP_DATA = {("b1", a) for a in range(*CASSETTE_TEXT, 2)} | {
    ("b0", 0x406C), ("b0", 0x406E),           # "NOGO"
    ("b0", 0x5DD6),                            # ORI R0,>4000 (not traced)
    ("b0", 0x5A88),                            # constant >4201
    ("b0", 0x560C), ("b0", 0x5692), ("b0", 0x56A4),  # SZC instructions
    (RAM, 0x2CFE),                             # GROM port >5BFC (patched)
    (RAM, 0x2DAE),                             # bit table: >4000
}


def load_exec(path):
    ex = {"b0": set(), "b1": set(), RAM: set()}
    with open(path) as f:
        t = json.load(f)
    for x in t["exec"]:
        bk, a = x.split(":")
        ex["b%d" % int(bk)].add(int(a, 16))
    ex[RAM] = {int(x, 16) for x in t["ramExec"]}
    return ex


class Images:
    """b0, b1: 8K at >4000; ram: 8K at >2000."""

    def __init__(self, b0, b1, ram):
        self.img = {"b0": bytearray(b0), "b1": bytearray(b1), RAM: bytearray(ram)}
        self.base = {"b0": 0x4000, "b1": 0x4000, RAM: 0x2000}

    def word(self, name, a):
        i = a - self.base[name]
        b = self.img[name]
        return (b[i] << 8) | b[i + 1]


def table_words(images):
    out = {}
    for name, lo, hi, kind in TABLES:
        for a in range(lo, hi + 2, 2):
            out[(name, a)] = images.word(name, a)
    return out


def table_kind(name, a):
    for n, lo, hi, kind in TABLES:
        if n == name and lo <= a <= hi:
            return kind


def code_targets(images):
    """Code addresses the tables give: [(address, is_desc)]."""
    out = []
    for (name, a), v in table_words(images).items():
        if ROM_LO <= v < ROM_HI:
            kind = table_kind(name, a)
            if kind == "desc":
                out.append((v + 2, v))
            else:
                out.append((v, "b1" if kind == "bios" else None))
    return out


def trace_all(images, ex):
    """{image: {addr: Instr}}, and the descriptor words {(bank, addr)}.
    First from what ran; then each table target is added to the banks where
    it ran, or else to each bank where it decodes without overlapping."""
    seeds = {"b0": set(ex["b0"]) | {0x4038}, "b1": set(ex["b1"]),
             RAM: {a for a in ex[RAM] if 0x2004 <= a < 0x3580} | {0x2004}}
    codes = {}
    for name in ("b0", "b1", RAM):
        hi = 0x3580 if name == RAM else None
        codes[name] = d.trace(images.img[name], images.base[name], sorted(seeds[name]), limit=hi)
    descs = set()
    for v, desc in sorted(code_targets(images), key=lambda t: (t[0], str(t[1]))):
        if desc == "b1":                 # the unit drivers run in bank 1
            extra = d.trace(images.img["b1"], 0x4000, [v])
            for a, ins in extra.items():
                codes["b1"].setdefault(a, ins)
            continue
        ran = [bk for bk in ("b0", "b1") if v in ex[bk]]
        # The PME dispatches in bank 0; the other tables: where it decodes.
        banks = ran or (["b0"] if desc is not None else ["b0", "b1"])
        for bk in banks:
            if v in codes[bk] and not ran:
                pass
            extra = d.trace(images.img[bk], 0x4000, [v])
            if not ran and _overlaps(codes[bk], extra):
                continue
            for a, ins in extra.items():
                codes[bk].setdefault(a, ins)
            if desc is not None:
                descs.add((bk, desc))
    return codes, descs


def _overlaps(code, extra):
    for a, ins in extra.items():
        if a in code and code[a].size != ins.size:
            return True
        for k in range(a + 2, a + ins.size, 2):
            if k in code:
                return True
        for b, other in code.items():
            pass
    starts = set(code)
    for a, ins in extra.items():
        if a not in code:
            for b in range(a - 4, a, 2):
                if b in code and b + code[b].size > a:
                    return True
    return False


def relocations(images, codes, descs=()):
    """{(image, word address): new value} and the unsure words."""
    moves, unsure = {}, []
    covered = {}
    for name, code in codes.items():
        cov = set()
        for a, ins in code.items():
            for k in range(a, a + ins.size, 2):
                cov.add(k)
            for (wa, v, kind) in ins.refs:
                if not (ROM_LO <= v < ROM_HI):
                    continue
                if kind in ("sym", "idx"):
                    if (name, a) in KEEP:
                        continue
                    moves[(name, wa)] = v + SHIFT
                elif kind == "imm" and (name, a) in MOVE_IMM:
                    moves[(name, wa)] = v + SHIFT
        covered[name] = cov
    tw = table_words(images)
    for key, v in tw.items():
        if ROM_LO <= v < ROM_HI:
            moves[key] = v + SHIFT
    # BLWP vectors: the second word is the routine's address.
    for name, code in codes.items():
        for a, ins in code.items():
            if ins.op == "BLWP" and ins.refs and ins.refs[0][2] == "sym":
                v = ins.refs[0][1]
                if ROM_LO <= v < ROM_HI:
                    banks = [name] if name != RAM else ["b0", "b1"]
                    if v >= 0x5000 and name == RAM:
                        raise ValueError("BLWP to a banked vector from RAM: %04X" % a)
                    for bk in banks:
                        pc = images.word(bk, v + 2)
                        if ROM_LO <= pc < ROM_HI:
                            moves[(bk, v + 2)] = pc + SHIFT
    for bk, a in descs:
        v = images.word(bk, a)
        if ROM_LO <= v < ROM_HI:
            moves[(bk, a)] = v + SHIFT
    for key in MOVE_DATA:
        moves[key] = images.word(*key) + SHIFT
    for a in range(*CASSETTE_CODE, 2):
        v = images.word("b1", a)
        if ROM_LO <= v < ROM_HI:
            moves[("b1", a)] = v + SHIFT
    allcode = set(codes["b0"]) | set(codes["b1"])
    for name in ("b0", "b1", RAM):
        base = images.base[name]
        lo = 0x5000 if name == "b1" else base
        hi = 0x3580 if name == RAM else base + 0x2000
        cov = covered[name] | (covered["b0"] if name == "b1" else set())
        for a in range(lo, hi, 2):
            if a in cov or (name, a) in moves or (name, a) in KEEP_DATA or (name, a) in tw:
                continue
            v = images.word(name, a)
            if not (ROM_LO <= v < ROM_HI):
                continue
            if name == RAM:
                if not any(lo <= a <= hi for lo, hi in RAM_TEXT):
                    unsure.append((name, a, v, v in allcode))
            else:
                # In the ROM, the words left are operands of code that did
                # not run and pointers next to it (reviewed: see KEEP_DATA).
                moves[(name, a)] = v + SHIFT
    return moves, unsure


def apply(images, moves):
    for (name, a), v in moves.items():
        i = a - images.base[name]
        images.img[name][i] = v >> 8
        images.img[name][i + 1] = v & 0xFF
