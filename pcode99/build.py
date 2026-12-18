"""Build the P-Code cartridge for FinalGROM99: banked ROM + 40K GROM.

ROM (write-to-ROM banking, >6000 + 2 * bank):
  bank 0, 1  the card's two ROM banks, moved from >4000 to >6000
  bank 2     the low-memory code the card copied from GROM >E804, moved too,
             with the copy loop at the same addresses as in bank 0
  bank 3     empty (a power of two of banks)
GROM >6000->FFFF: the OS: volume without the 6K GROM gaps (volume.py).

  python3 -m pcode99.build [--drop SEGMENT] [--out DIR]
"""
import argparse
import os
import struct

from . import bootcode, extract, paths, reloc, volume

ROOT = paths.ROOT
SHIFT = 0x2000
DATA_BANK = 2
STREAM = 0x6100          # bank 2: the copied blocks, [address, words, data...]


def w16(buf, off, v):
    buf[off:off + 2] = struct.pack(">H", v & 0xFFFF)


def asm(words):
    return b"".join(struct.pack(">H", w) for w in words)


# ---------------------------------------------------------------- ROM

def patch_boot(b0, bank2):
    """The power-up (>6038) without GROM: the two blocks of low-memory code
    come from bank 2 (copy loop at >6074 in bank 2, entered from >6070 in
    bank 0)."""
    o = lambda a: a - 0x6000
    # >6044: boot
    boot = asm([
        0x02E0, 0x8380,          # LWPI >8380
        0x0204, 0x9C02,          # LI   R4,>9C02    (GROM write address port)
        0x04E0, 0x3900,          # CLR  @>3900
        0x0201, STREAM,          # LI   R1,STREAM   (bank 2)
        0x06A0, 0x6070,          # BL   @>6070      first block
        0x06A0, 0x2004,          # BL   @>2004      (calls >6070 again)
        0x020C, 0x8300,          # LI   R12,>8300
        0x045C,                  # B    *R12
    ])
    b0[o(0x6044):o(0x6044) + len(boot)] = boot
    for a in range(0x6044 + len(boot), 0x606C, 2):
        w16(b0, o(a), 0x1000)    # NOP
    # >6070 in bank 0: switch to bank 2; >6082: back here
    w16(b0, o(0x6070), 0x04E0)   # CLR @>6004
    w16(b0, o(0x6072), 0x6000 + 2 * DATA_BANK)
    for a in range(0x6074, 0x6082, 2):
        w16(b0, o(a), 0x1000)
    w16(b0, o(0x6082), 0x04C3)   # CLR R3     (as the card's loop left it)
    w16(b0, o(0x6084), 0x045B)   # RT
    for a in range(0x6086, 0x6092, 2):
        w16(b0, o(a), 0x1000)
    assert b0[o(0x6092):o(0x6094)] == b"\x06\x9B"   # the power-up's return (JEQ >6092)
    # >6074 in bank 2: the copy loop
    loop = asm([
        0xC171,                  # MOV  *R1+,R5     RAM address
        0xC1B1,                  # MOV  *R1+,R6     words
        0xCD71,                  # MOV  *R1+,*R5+
        0x0606,                  # DEC  R6
        0x16FD,                  # JNE  >6078
        0x04E0, 0x6000,          # CLR  @>6000      back to bank 0 (>6082)
    ])
    bank2[o(0x6074):o(0x6074) + len(loop)] = loop


def patch_menu(b0):
    """A program list in the cartridge header: "P-SYSTEM" starts the
    card's power-up routine (>6038)."""
    entry = 0x7FEC
    data = asm([0x0000, 0x6038]) + bytes([8]) + b"P-SYSTEM"
    b0[entry - 0x6000:entry - 0x6000 + len(data)] = data
    w16(b0, 0x0006, entry)


def patch_ram(ram):
    """The low-memory code (8K image at >2000)."""
    o = lambda a: a - 0x2000
    # GROM: the OS: volume (port table >2CFA + 2*(unit-15), base table
    # >2D6C + 2*(unit-15)) moves from the card's port to the console port,
    # at GROM >6000, without 6K gaps.
    assert ram[o(0x2CFE):o(0x2D00)] == b"\x5B\xFC"
    w16(ram, o(0x2CFE), 0x9800)
    assert ram[o(0x2D70):o(0x2D72)] == b"\x00\x00"
    w16(ram, o(0x2D70), 0x6000)
    assert ram[o(0x2CDE):o(0x2CE2)] == b"\x17\xFE\x08\x02"
    w16(ram, o(0x2CDE), 0xFFFF)  # never skip
    w16(ram, o(0x2CE0), 0x0000)
    # Bank switch: CRU >1F80 bit 0 -> write to >6002 / >6000.
    for addr, bank in ((0x352C, 1), (0x353C, 0)):
        assert ram[o(addr):o(addr) + 2] == b"\xC8\x0C"
        code = asm([0x04E0, 0x6000 + 2 * bank, 0x045B, 0x1000, 0x1000, 0x1000, 0x1000, 0x1000])
        ram[o(addr):o(addr) + 16] = code


def build_rom(rom, grom):
    b0, b1 = (bytearray(x) for x in extract.banks(rom))
    ram = bootcode.ram_image(grom)
    images = reloc.Images(b0, b1, ram)
    ex = reloc.load_exec(os.path.join(ROOT, "data", "exec.json"))
    codes, descs = reloc.trace_all(images, ex)
    moves, unsure = reloc.relocations(images, codes, descs)
    if unsure:
        raise SystemExit("unsure words: %s" % unsure)
    # The common 4K is one chip: moves found in either bank apply to both.
    common = {}
    for (name, a), v in moves.items():
        if name in ("b0", "b1") and a < 0x5000:
            common[a] = v
    for a, v in common.items():
        moves[("b0", a)] = v
        moves[("b1", a)] = v
    reloc.apply(images, moves)
    b0, b1, ram = images.img["b0"], images.img["b1"], images.img[reloc.RAM]
    assert b0[:0x1000] == b1[:0x1000]
    bank2 = bytearray(0x2000)
    patch_boot(b0, bank2)
    b1[0x0000:0x1000] = b0[0x0000:0x1000]
    patch_menu(b0)
    patch_ram(ram)
    stream = bytearray()
    for addr, data in bootcode.blocks(grom):
        data = bytes(ram[addr - 0x2000:addr - 0x2000 + len(data)])
        stream += asm([addr, len(data) // 2]) + data
    bank2[STREAM - 0x6000:STREAM - 0x6000 + len(stream)] = stream
    assert STREAM - 0x6000 + len(stream) <= 0x2000
    return bytes(b0) + bytes(b1) + bytes(bank2) + bytes(0x2000), moves


# ---------------------------------------------------------------- GROM

def build_grom(grom, drop=None):
    """The OS: volume at >6000, gaps removed; drop: a segment left out."""
    blocks = volume.table(grom)
    vol, files = volume.directory(grom, blocks)
    segs = volume.segments(grom, blocks, files[0]["first"])
    P = volume.pos
    stream = bytearray()
    for chip in range(8):
        stream += grom[chip * 0x2000:chip * 0x2000 + volume.GAP_FREE]
    end = P(blocks[max(blocks)])           # the end-of-volume entry
    cut = (end, end)
    if drop:
        seg = [s for s in segs if s[0] == drop]
        if not seg:
            raise SystemExit("no segment %s" % drop)
        name, first, size, dict_blk, idx = seg[0]
        nblk = (size + 511) // 512
        cut = (P(blocks[first]), P(blocks[first + nblk]))
        # Out of its dictionary: no code there any more.
        d = P(blocks[dict_blk]) + 4 * idx
        stream[d:d + 4] = b"\0\0\0\0"
    removed = cut[1] - cut[0]
    new = stream[:cut[0]] + stream[cut[1]:end]

    def where(a):
        p = P(a)
        if p >= cut[1]:
            p -= removed
        elif p > cut[0]:
            p = cut[0]
        return 0x6000 + p
    if len(new) > 0xA000:
        raise SystemExit("GROM too big: %d bytes, %d over 40K" % (len(new), len(new) - 0xA000))
    for blk, a in blocks.items():
        w16(new, 2 * (blk + 2), where(a))
    w16(new, 2 * (max(blocks) + 2), 0x6000 + len(new))
    return bytes(new) + bytes(0xA000 - len(new))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--drop", default="REALOPS")
    ap.add_argument("--out", default=os.path.join(ROOT, "out"))
    args = ap.parse_args(argv)
    rom, grom = extract.extract(paths.pcode_ts())
    crom, moves = build_rom(rom, grom)
    cgrom = build_grom(grom, args.drop)
    os.makedirs(args.out, exist_ok=True)
    for name, data in (("PCODE8.bin", crom), ("PCODEC.bin", crom), ("PCODEG.bin", cgrom)):
        open(os.path.join(args.out, name), "wb").write(data)
    print("ROM %d bytes (%d words moved), GROM %d bytes" % (len(crom), len(moves), len(cgrom)))


if __name__ == "__main__":
    main()
