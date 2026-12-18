"""A TMS9900 disassembler that also says where an instruction can go next and
which of its words hold an address, for relocating code.

decode(image, base, addr) -> Instr
"""
from dataclasses import dataclass, field

REG = ["R%d" % i for i in range(16)]

# Format I: two general operands (opcode in the top 4 bits).
FMT1 = {0x4: "SZC", 0x5: "SZCB", 0x6: "S", 0x7: "SB", 0x8: "C", 0x9: "CB",
        0xA: "A", 0xB: "AB", 0xC: "MOV", 0xD: "MOVB", 0xE: "SOC", 0xF: "SOCB"}
# Format II: jumps and CRU bit instructions (top byte).
FMT2 = {0x10: "JMP", 0x11: "JLT", 0x12: "JLE", 0x13: "JEQ", 0x14: "JHE",
        0x15: "JGT", 0x16: "JNE", 0x17: "JNC", 0x18: "JOC", 0x19: "JNO",
        0x1A: "JL", 0x1B: "JH", 0x1C: "JOP", 0x1D: "SBO", 0x1E: "SBZ", 0x1F: "TB"}
# Format III/IV/IX: register destination, general source (top 6 bits).
FMT3 = {0x08: "COC", 0x09: "CZC", 0x0A: "XOR", 0x0B: "XOP", 0x0C: "LDCR",
        0x0D: "STCR", 0x0E: "MPY", 0x0F: "DIV"}
# Format VI: one general operand (top 10 bits, >0400->07FF).
FMT6 = {0x10: "BLWP", 0x11: "B", 0x12: "X", 0x13: "CLR", 0x14: "NEG",
        0x15: "INV", 0x16: "INC", 0x17: "INCT", 0x18: "DEC", 0x19: "DECT",
        0x1A: "BL", 0x1B: "SWPB", 0x1C: "SETO", 0x1D: "ABS"}
SHIFTS = {0x08: "SRA", 0x09: "SRL", 0x0A: "SLA", 0x0B: "SRC"}
# Immediate group >0200->03FF, by bits 5-10.
IMM = {0x0200: ("LI", "ri"), 0x0220: ("AI", "ri"), 0x0240: ("ANDI", "ri"),
       0x0260: ("ORI", "ri"), 0x0280: ("CI", "ri"), 0x02A0: ("STWP", "r"),
       0x02C0: ("STST", "r"), 0x02E0: ("LWPI", "i"), 0x0300: ("LIMI", "i"),
       0x0340: ("IDLE", ""), 0x0360: ("RSET", ""), 0x0380: ("RTWP", ""),
       0x03A0: ("CKON", ""), 0x03C0: ("CKOF", ""), 0x03E0: ("LREX", "")}


@dataclass
class Instr:
    addr: int
    words: list            # the instruction's words
    text: str
    op: str
    # Next addresses when execution goes on: fall through and/or targets.
    falls: bool = True
    targets: list = field(default_factory=list)
    # Words (by address) that hold a memory address or an immediate:
    # (word address, value, kind) kind: 'sym' @addr, 'idx' @addr(Rn),
    # 'imm' immediate of LI/AI/CI/ANDI/ORI, 'wp' LWPI.
    refs: list = field(default_factory=list)
    indirect: bool = False  # B/BL/BLWP/X through a register or a table
    valid: bool = True

    @property
    def size(self):
        return 2 * len(self.words)

    def __str__(self):
        return "%04X  %-15s %s" % (self.addr, " ".join("%04X" % w for w in self.words), self.text)


def _word(image, base, addr):
    i = addr - base
    if i < 0 or i + 1 >= len(image):
        return None
    return (image[i] << 8) | image[i + 1]


def _operand(image, base, ts, s, nxt, words, refs):
    """One general operand; nxt: the address of the next extra word."""
    if ts == 0:
        return REG[s], nxt, None
    if ts == 1:
        return "*" + REG[s], nxt, None
    if ts == 3:
        return "*" + REG[s] + "+", nxt, None
    w = _word(image, base, nxt)
    if w is None:
        return "?", nxt + 2, None
    words.append(w)
    if s == 0:
        refs.append((nxt, w, "sym"))
        return "@>%04X" % w, nxt + 2, ("sym", w)
    refs.append((nxt, w, "idx"))
    return "@>%04X(%s)" % (w, REG[s]), nxt + 2, ("idx", w)


def decode(image, base, addr):
    w = _word(image, base, addr)
    if w is None:
        return Instr(addr, [], "?", "?", valid=False, falls=False)
    words, refs = [w], []
    nxt = addr + 2
    top4 = w >> 12
    if top4 >= 4:
        op = FMT1[top4]
        td, d, ts, s = (w >> 10) & 3, (w >> 6) & 15, (w >> 4) & 3, w & 15
        src, nxt, _ = _operand(image, base, ts, s, nxt, words, refs)
        dst, nxt, _ = _operand(image, base, td, d, nxt, words, refs)
        return Instr(addr, words, "%-5s %s,%s" % (op, src, dst), op, refs=refs)
    if w >= 0x2000:
        op = FMT3[w >> 10]
        d, ts, s = (w >> 6) & 15, (w >> 4) & 3, w & 15
        src, nxt, _ = _operand(image, base, ts, s, nxt, words, refs)
        if op in ("LDCR", "STCR"):
            return Instr(addr, words, "%-5s %s,%d" % (op, src, d if d else 16), op, refs=refs)
        if op == "XOP":
            return Instr(addr, words, "%-5s %s,%d" % (op, src, d), op, refs=refs, falls=False, indirect=True)
        return Instr(addr, words, "%-5s %s,%s" % (op, src, REG[d]), op, refs=refs)
    if w >= 0x1000:
        op = FMT2[w >> 8]
        disp = w & 0xFF
        if disp >= 0x80:
            disp -= 0x100
        if op in ("SBO", "SBZ", "TB"):
            return Instr(addr, words, "%-5s %d" % (op, disp), op)
        tgt = (addr + 2 + 2 * disp) & 0xFFFF
        if op == "JMP":
            if disp == 0:
                return Instr(addr, words, "NOP", "NOP")
            return Instr(addr, words, "JMP   >%04X" % tgt, op, falls=False, targets=[tgt])
        return Instr(addr, words, "%-5s >%04X" % (op, tgt), op, targets=[tgt])
    if w >= 0x0800 and w < 0x0C00:
        op = SHIFTS[w >> 8]
        c, r = (w >> 4) & 15, w & 15
        return Instr(addr, words, "%-5s %s,%d" % (op, REG[r], c), op)
    if w >= 0x0400:
        op = FMT6.get(w >> 6)
        if op is None:
            return Instr(addr, words, "DATA >%04X" % w, "DATA", valid=False, falls=False)
        ts, s = (w >> 4) & 3, w & 15
        src, nxt, info = _operand(image, base, ts, s, nxt, words, refs)
        ins = Instr(addr, words, "%-5s %s" % (op, src), op, refs=refs)
        if op == "B":
            ins.falls = False
            if info and info[0] == "sym":
                ins.targets = [info[1]]
            elif ts == 1 and s == 11:
                ins.text = "RT"
            else:
                ins.indirect = True
        elif op == "BL":
            if info and info[0] == "sym":
                ins.targets = [info[1]]
            else:
                ins.indirect = True
        elif op == "BLWP":
            ins.indirect = True     # the vector is data: the caller decides
        elif op == "X":
            ins.indirect = True
        return ins
    if w >= 0x0200:
        key = w & 0xFFE0
        if key not in IMM:
            return Instr(addr, words, "DATA >%04X" % w, "DATA", valid=False, falls=False)
        op, form = IMM[key]
        r = w & 15
        if "i" in form:
            iw = _word(image, base, nxt)
            if iw is None:
                return Instr(addr, words, "?", op, valid=False, falls=False)
            words.append(iw)
            refs.append((nxt, iw, "wp" if op == "LWPI" else "imm"))
        if form == "ri":
            text = "%-5s %s,>%04X" % (op, REG[r], words[1])
        elif form == "r":
            text = "%-5s %s" % (op, REG[r])
        elif form == "i":
            text = "%-5s >%04X" % (op, words[1])
        else:
            text = op
        ins = Instr(addr, words, text, op, refs=refs)
        if op == "RTWP":
            ins.falls = False
            ins.indirect = True
        return ins
    return Instr(addr, words, "DATA >%04X" % w, "DATA", valid=False, falls=False)


def inline_words(image, base, target, link):
    """How many inline words a routine at target takes after the call: the
    reads through *R11+ (BL, link 11) or *R14+ (BLWP, link 14) in its first
    straight-line instructions. None if it cannot be said."""
    n, a = 0, target
    for _ in range(12):
        ins = decode(image, base, a)
        if not ins.valid:
            return None
        n += ins.text.count("*R%d+" % link)
        if not ins.falls or ins.targets or ins.indirect:
            break
        a += ins.size
    return n


def trace(image, base, entries, data=(), vectors=True, limit=None):
    """Follow the code from the entries. Returns {addr: Instr}.
    data: addresses known to be read as data (never decoded as code).
    Calls skip the inline words their routine takes (inline_words)."""
    end = base + len(image) if limit is None else limit
    data = set(data)
    code, todo = {}, list(entries)
    while todo:
        a = todo.pop()
        while base <= a < end and a not in code:
            ins = decode(image, base, a)
            if not ins.valid:
                break
            code[a] = ins
            for t in ins.targets:
                if base <= t < end:
                    todo.append(t)
            if ins.op == "BLWP" and vectors and ins.refs and ins.refs[0][2] == "sym":
                v = ins.refs[0][1]
                pc = _word(image, base, v + 2)
                if pc is not None and base <= pc < end:
                    todo.append(pc)
            if not ins.falls:
                break
            a += ins.size
            skip = 0
            if ins.op == "BL" and ins.targets and base <= ins.targets[0] < end:
                skip = inline_words(image, base, ins.targets[0], 11) or 0
            elif ins.op == "BLWP" and ins.refs and ins.refs[0][2] == "sym":
                pc = _word(image, base, ins.refs[0][1] + 2)
                if pc is not None and base <= pc < end:
                    skip = inline_words(image, base, pc, 14) or 0
            a += 2 * skip
            while a in data:
                a += 2
    return code
