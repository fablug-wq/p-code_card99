"""A message on the screen while the p-System starts (about half a minute
with nothing on it: the p-System initializes itself, in p-code, before it
loads its character set and says "Welcome").

The p-System sets up text mode (name table >0800, patterns >0000) and clears
the screen before its first sector read (after the init of DSK1, which comes
before the last clear). So the first sector read that goes through the ROM
disk routine (romvol.py; every disk call does) draws the message: the patterns of its characters, from
the p-System's own character set (card GROM >E3C2 + 8 * character), and the
lines in the name table. When the p-System loads its character set and
clears the screen for "Welcome", the message goes.
"""
from .romvol import asm

LINES = ((11, "U.C.S.D. p-System is starting."), (13, "Please wait..."))
FONT = 0xE3C2                    # card GROM: 8 bytes a character
NAMES = 0x0800                   # VDP: text mode name table (40 columns)
PATTERNS = 0x0000                # VDP: pattern table

FLAG = 0x3910                    # set once the message is drawn
BANNER = 0x3912                  # code (BL @BANNER, from the ROM disk routine)


def vdp_writes(grom):
    """[(VDP address, bytes)]: the characters' patterns, then the lines."""
    out = []
    for c in sorted(set("".join(t for _, t in LINES)) - {" "}):
        a = FONT + 8 * ord(c)
        out.append((PATTERNS + 8 * ord(c), grom[a:a + 8]))
    for row, text in LINES:
        out.append((NAMES + 40 * row + (40 - len(text)) // 2, text.encode("ascii")))
    return out


def low(grom, end):
    """{address: words} for low memory, below end: the flag, the code (called
    with BL, uses R0-R3) and its data ([VDP address | >4000, bytes, words]...,
    0)."""
    data = []
    for addr, b in vdp_writes(grom):
        b = bytes(b) + (b"\0" if len(b) % 2 else b"")   # a NUL draws nothing
        data += [addr | 0x4000, len(b)] + [int.from_bytes(b[i:i + 2], "big")
                                           for i in range(0, len(b), 2)]
    data.append(0)
    code = asm([
        0xC020, FLAG,            # MOV  @FLAG,R0     drawn already?
        (0x1600, "done"),        # JNE  done
        0xD020, 0x834D,          # MOVB @>834D,R0    a read (>FF)? not the
        (0x1500, "done"),        # JGT  done         init (>01): the screen
        (0x1300, "done"),        # JEQ  done         is cleared once more after it
        0x0720, FLAG,            # SETO @FLAG
        0x0200, ("@", "data"),          # LI   R0,data
        0x0201, 0x8C02,          # LI   R1,>8C02     VDP address
        "next",
        0xC0B0,                  # MOV  *R0+,R2
        (0x1300, "done"),        # JEQ  done
        0x06C2, 0xD442,          # SWPB R2 / MOVB R2,*R1
        0x06C2, 0xD442,          # SWPB R2 / MOVB R2,*R1
        0xC0F0,                  # MOV  *R0+,R3      bytes
        "copy",
        0xD830, 0x8C00,          # MOVB *R0+,@>8C00
        0x0603,                  # DEC  R3
        (0x1600, "copy"),        # JNE  copy
        (0x1000, "next"),        # JMP  next
        "done",
        0x045B,                  # RT
        "data",
    ] + data, BANNER)
    assert BANNER + 2 * len(code) <= end
    return {FLAG: [0], BANNER: code}
