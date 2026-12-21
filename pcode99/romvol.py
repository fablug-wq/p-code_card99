"""The p-System's disks in ROM: read-only volumes on disk units #10-#12.

The card's BIOS reads and writes a disk unit (#4, #5, #9-#12: drives 1-6)
one 256-byte sector at a time, through the disk controller's DSR (sector
I/O, subprogram >10): drive in >834C, read (non-zero) or write in >834D, VDP
buffer in >834E, sector in >8350; the DSR answers with an error code in
>8350 (0: none). It calls the DSR with BLWP @>33F6 from two places in its
bank 1: the unit's init (card >56B0) and the sector transfer (card >58A2).

Both calls go to ROMDSK instead (RAM, copied at boot like the pager): for
drives 4-6 it copies the sector from the ROM banks of that volume into the
VDP buffer, or answers a write with >34 (the BIOS turns it into ioresult 16,
write protect); for any other drive it calls >33F6 as before. So DSK1-DSK3
stay the real drives, and #10, #11, #12 are the ROM volumes. Everything
else (the unit table, the copy from the VDP buffer to where the p-System
wants the data, the system files' search) is the BIOS's own disk code.

A volume keeps the sectors up to its last file (sector 0 of the image is
sector 0 of the volume, 32 sectors to a bank); sectors past them read as
zeros, as the volume's free space.
"""
import os
import struct

from . import ucsd

SECTOR = 256
PER_BANK = 0x2000 // SECTOR
FIRST_DRIVE = 4                  # drives 4, 5, 6: units #10, #11, #12
DISKS = ("COMPILER.DSK", "EDT-FIL.DSK", "ASM-LNK.DSK")
# The volumes' names in ROM: not the disks' own (COMPILR, EDT/FLR, ASM/LNK),
# so that one of those disks in a drive keeps a name of its own (with two
# volumes of the same name, the root volume COMPILR: is the one in ROM).
NAMES = ("ROMCOMP", "ROMEDIT", "ROMASM")

# Low memory (the p-System leaves >390C->3FFF free; the pager has >3E00).
ROMV = 0x3D00                    # BLWP vector
VTAB = 0x3D04                    # per volume: >6000 + 2 * first bank, sectors
ROMWS = 0x3DC0                   # workspace
ROMPC = 0x3D20                   # code
LOW_END = 0x3E00

DSR = 0x33F6                     # the BIOS's DSR call (BLWP vector)
SITES = (0x76B0, 0x78A2)         # bank 1: BLWP @>33F6 (init, sector I/O)


def used_sectors(img):
    """Sectors up to the end of the volume's last file (directory included)."""
    d = img[2 * 512:6 * 512]
    nf = struct.unpack(">H", d[16:18])[0]
    end = 6
    for i in range(1, nf + 1):
        end = max(end, struct.unpack(">H", d[26 * i + 2:26 * i + 4])[0])
    return 2 * end


def volumes(folder):
    """[image bytes cut to its used sectors, renamed] for the DISKS in folder."""
    out = []
    for name, vname in zip(DISKS, NAMES):
        with open(os.path.join(folder, name), "rb") as f:
            img = bytearray(f.read())
        d = 2 * 512                       # the directory's volume entry
        img[d + 6] = len(vname)
        img[d + 7:d + 14] = vname.encode("ascii").ljust(7, b"\0")
        out.append(bytes(img[:used_sectors(img) * SECTOR]))
    return out


def asm(items, base):
    """Words, labels (a str: the address of what follows), jumps ((opcode,
    label)) and label addresses (("@", label): a word) -> words."""
    at, labels = base, {}
    for it in items:
        if isinstance(it, str):
            labels[it] = at
        else:
            at += 2
    words, at = [], base
    for it in items:
        if isinstance(it, str):
            continue
        if isinstance(it, tuple) and it[0] == "@":
            it = labels[it[1]]
        elif isinstance(it, tuple):
            d = (labels[it[1]] - (at + 2)) // 2
            assert -128 <= d <= 127
            it = it[0] | (d & 0xFF)
        words.append(it)
        at += 2
    return words


def routine(n=len(DISKS), first_call=None):
    """The RAM routine (BLWP @ROMV): sector I/O for n ROM drives (0: none,
    every call goes to the DSR). R8 holds the volume's index (R0 cannot
    index). first_call: a routine to BL to on each call (banner.py)."""
    return asm(([0x06A0, first_call] if first_call else []) + [
        0xD220, 0x834C,          # MOVB @>834C,R8   drive
        0x0988,                  # SRL  R8,8
        0x0228, -FIRST_DRIVE & 0xFFFF,   # AI R8,-4
        (0x1100, "dsr"),         # JLT  dsr
        0x0288, n,               # CI   R8,n
        (0x1400, "dsr"),         # JHE  dsr
        0x0A28,                  # SLA  R8,2        4 bytes a volume
        0x0201, 0x3400,          # LI   R1,>3400    write: write protect
        0xD0A0, 0x834D,          # MOVB @>834D,R2   read?
        (0x1300, "done"),        # JEQ  done
        0x0205, 0x8C02,          # LI   R5,>8C02    VDP address: the buffer
        0xC1A0, 0x834E,          # MOV  @>834E,R6
        0x0266, 0x4000,          # ORI  R6,>4000
        0x06C6, 0xD546,          # SWPB R6 / MOVB R6,*R5
        0x06C6, 0xD546,          # SWPB R6 / MOVB R6,*R5
        0x0645,                  # DECT R5          >8C00: VDP data
        0x0207, SECTOR,          # LI   R7,256
        0x04C1,                  # CLR  R1
        0xC0A0, 0x8350,          # MOV  @>8350,R2   sector
        0x8A02, VTAB + 2,        # C    R2,@VTAB+2(R8)
        (0x1400, "zero"),        # JHE  zero        past the volume's data
        0xC0E8, VTAB,            # MOV  @VTAB(R8),R3   >6000 + 2 * first bank
        0xC102,                  # MOV  R2,R4
        0x0944,                  # SRL  R4,4
        0x0244, 0xFFFE,          # ANDI R4,>FFFE    (sector >> 5) * 2
        0xA0C4,                  # A    R4,R3
        0x0242, PER_BANK - 1,    # ANDI R2,31
        0x06C2,                  # SWPB R2          * 256
        0x0222, 0x6000,          # AI   R2,>6000
        0x04D3,                  # CLR  *R3         the sector's bank
        "copy",
        0xD572,                  # MOVB *R2+,*R5
        0x0607,                  # DEC  R7
        (0x1600, "copy"),        # JNE  copy
        0x04E0, 0x6002,          # CLR  @>6002      back to bank 1
        (0x1000, "done"),        # JMP  done
        "zero",
        0xD541,                  # MOVB R1,*R5
        0x0607,                  # DEC  R7
        (0x1600, "zero"),        # JNE  zero
        "done",
        0xD801, 0x8350,          # MOVB R1,@>8350   the DSR's answer
        0x0380,                  # RTWP
        "dsr",
        0x0420, DSR,             # BLWP @>33F6      a real drive
        0x0380,                  # RTWP
    ], ROMPC)


UNITS = 0x2C20                   # RAM: per unit, its driver record (0: none)
DISK = 0x2C70                    # the disk units' record (#4, #5, #9)


def patch_units(ram):
    """Units #10-#12 (drives 4-6) get the disk driver: on the card they have
    none, so the p-System never looks at them."""
    for u in range(10, 10 + len(DISKS)):
        a = UNITS + 2 * u - 0x2000
        assert ram[a:a + 2] == b"\0\0" and ram[UNITS + 18 - 0x2000:UNITS + 20 - 0x2000] == DISK.to_bytes(2, "big")
        ram[a:a + 2] = DISK.to_bytes(2, "big")


def low(bank0, sizes, first_call=None):
    """{address: words} for low memory: the vector, the volume table (the
    volumes from bank0 on, sizes in sectors) and the routine."""
    code = routine(len(sizes), first_call)
    assert ROMPC + 2 * len(code) <= ROMWS and ROMWS + 32 <= LOW_END
    vt, bank = [], bank0
    for n in sizes:
        vt += [0x6000 + 2 * bank, n]
        bank += (n + PER_BANK - 1) // PER_BANK
    assert VTAB + 2 * len(vt) <= ROMPC
    out = {ROMV: [ROMWS, ROMPC], ROMPC: code}
    if vt:
        out[VTAB] = vt
    return out


def banks(vols):
    """The volumes' ROM banks, 8K each, in order."""
    out = []
    for v in vols:
        for a in range(0, len(v), 0x2000):
            b = v[a:a + 0x2000]
            out.append(bytearray(b) + bytearray(0x2000 - len(b)))
    return out


# On the work disk: the library list the p-System reads when a program runs
# (it looks for the units a program USES in the files *USERLIB.TEXT names,
# * being the root volume: the work disk). The compiler does not read it:
# a program says {$U #10:SYSTEM.LIBRARY} before USES.
USERLIB = "#10:SYSTEM.LIBRARY\n"


def work_disk(folder, name="WORK"):
    """A blank p-System disk for DSK1 (from COMPILER.DSK's format), with
    USERLIB.TEXT."""
    with open(os.path.join(folder, DISKS[0]), "rb") as f:
        return ucsd.add_text(ucsd.blank(f.read(), name), "USERLIB.TEXT", USERLIB)
