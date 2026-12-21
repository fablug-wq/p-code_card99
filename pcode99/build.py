"""Build the P-Code cartridge for FinalGROM99: banked ROM + 40K GROM (GRAM).

ROM (write-to-ROM banking, >6000 + 2 * bank):
  bank 0, 1  the card's two ROM banks, moved from >4000 to >6000
  bank 2     the boot: the low-memory code the card copied from GROM >E804,
             moved too, the pager and TAB (copied to >3E00->3FFF)
  bank 3     the GROM address translation for bank 0's code
  bank 4, 5  the two GROM pieces that take turns in the slot (layout.Swap)
  bank 6...  the p-System's disks, read-only units #10-#12 (romvol.py; not
             with --no-disks); the ROM is padded to a power of 2 banks
GROM >6000->FFFF: a GPL header with the menu entry (gpl_menu: FinalGROM99
loads a G file only for an entry of its own), then the OS: volume (layout.py). The p-System keeps the card's
GROM addresses (gaps included: segment offsets and long jumps count them);
the ROM translates each address it writes to the GROM port (patch_xlat),
and the pager copies a swapped-out piece into GRAM when TAB says 0.

  python3 -m pcode99.build [--drop SEGMENT] [--out DIR] [--disks DIR | --no-disks]
"""
import argparse
import io
import os
import struct
import zipfile

from . import banner, bootcode, extract, layout, paths, reloc, romvol, volume

ROOT = paths.ROOT
SHIFT = 0x2000
DATA_BANK = 2
STREAM = 0x6100          # bank 2: the copied blocks, [address, words, data...]


def w16(buf, off, v):
    buf[off:off + 2] = struct.pack(">H", v & 0xFFFF)


def asm(words):
    return b"".join(struct.pack(">H", w) for w in words)


# ---------------------------------------------------------------- ROM

# Addresses in the cartridge ROM (the card's >4000 + >2000).
T0 = 0x3536              # RAM word (freed in the bank switch routines): R2 saved
COMMON = 0x6038          # common area: the card's power-up code, free (>6038->6093)
BOOT2 = 0x7F10           # bank 2: the boot
ENTRY = 0x7FFA           # bank 0: the menu's start address
GLUE1 = 0x3A80           # RAM: bank 1's translations (bank 1 has no room)
GLUE1_END = 0x3C00
GLUE3 = 0x7000           # bank 3
XLAT_BANK = 3
SWAP_BANK = 4            # banks 4, 5...: the swapped GROM pieces (the pager)
N_BANKS = 8

# The pager, in low memory the p-System leaves free (>390C->3FFF).
PAGEV = 0x3E00           # BLWP vector
CUR = 0x3E04             # descriptor of the piece in the slot
TABR = 0x3E20            # GROM delta for each 4K of virtual address (0: not here)
GP = 0x3E40              # per granule: its piece's descriptor (0: never swapped)
DESC = 0x3E60            # descriptors, 8 words each
PWS = 0x3EA0             # the pager's workspace
PAGER = 0x3EC0           # its code
RAM_END = 0x4000


def o(a):
    return a - 0x6000


def put(img, addr, words, expect=None, base=0x6000):
    at = addr - base
    if expect is not None:
        have = bytes(img[at:at + 2 * len(expect)])
        assert have == asm(expect), "%04X: %s, not %s" % (addr, have.hex(), asm(expect).hex())
    code = asm(words)
    img[at:at + len(code)] = code
    return addr + len(code)


def nops(img, lo, hi):
    for a in range(lo, hi, 2):
        w16(img, o(a), 0x1000)


def B(a):
    return [0x0460, a]


# Translation of a virtual GROM address (the card's layout, with the 6K
# gaps) in register v to the cartridge's GROM: v + TAB[v >> 12], R2 as the
# scratch register (saved in T0). TAB 0: the granule is not in the GROM
# now: BLWP to the pager (which copies it in from ROM), then once more.
def xl_head(v):
    return [0xC802, T0,               # MOV  R2,@T0
            0xC080 | v,               # MOV  Rv,R2
            0x09C2,                   # SRL  R2,12
            0xA082]                   # A    R2,R2


def glue(img, addr, v, port_write, post, retry, pre=(), base=0x6000):
    """pre + the translation of Rv + post, then the pager call for a TAB 0
    (BLWP @PAGEV / DATA 2*v / B @retry: retry sets R2 from Rv again)."""
    words = list(pre) + [0xC0A2, TABR, None, 0xA080 | v] + port_write + [0xC0A0, T0] + list(post)
    j = words.index(None)
    stub = addr + 2 * len(words)
    words[j] = jump(0x1300, addr + 2 * j, stub)       # JEQ stub
    words += [0x0420, PAGEV, 2 * v] + B(retry)
    return put(img, addr, words, base=base)


def jump(op, at, target):
    d = (target - (at + 2)) // 2
    assert -128 <= d <= 127, (hex(at), hex(target))
    return op | (d & 0xFF)


def at_r13():                         # MOVB R2,@>0402(R13), twice
    return [0xDB42, 0x0402, 0x06C2, 0xDB42, 0x0402]


def at_r1():                          # MOVB R2,@>0402(R1), twice
    return [0xD842, 0x0402, 0x06C2, 0xD842, 0x0402]


def at_r5():                          # MOVB R2,*R5, twice
    return [0xD542, 0x06C2, 0xD542]


def patch_xlat(b0, b1, b3, low):
    """Every place where the card's code writes a GROM address goes through
    the translation: the p-System keeps the addresses of the card's GROMs.
    Bank 1's translations go to low memory (into low: {address: words}).
    -> the address of INIT_RET (common area)."""
    for img in (b0, b1):
        # In-place p-code, IC in R8 (>4158 in the card), back with RT;
        # in-place word read, address in R1 (>4190), on at >619C.
        xa2 = COMMON
        xb2 = glue(img, xa2, 8, at_r13(), [0x045B], 0x615C)
        init_ret = glue(img, xb2, 1, at_r13(), B(0x619C), 0x6194, pre=[0xA082])
        put(img, 0x6158, xl_head(8) + B(xa2),
            [0xDB48, 0x0402, 0x1000, 0xDB60, 0x8391, 0x0402, 0x045B])
        put(img, 0x6190, xl_head(1)[:4] + B(xb2),
            [0xDB41, 0x0402, 0x1000, 0xDB60, 0x8383, 0x0402])
        end = put(img, init_ret, [0x020C, 0x8300, 0x045C])     # LI R12,>8300; B *R12
        assert end <= 0x6094, hex(end)
        nops(img, end, 0x6094)
        # Volume header and block table reads, R4 to the port in R1 (>4F70):
        # through bank 3, back to bank 0 (only bank 0 runs it).
        put(img, 0x6F70, [0xC802, T0, 0x04E0, 0x6000 + 2 * XLAT_BANK, 0x1009, 0x1000],
            [0xD844, 0x0402, 0x1000, 0xD860, 0x8389, 0x0402])
    # bank 3 continues the same addresses
    b3[0:0x1000] = b0[0:0x1000]
    g = GLUE3
    gd = g
    g = glue(b3, g, 4, at_r1(), B(0x6F74), gd, pre=xl_head(4)[2:])
    put(b3, 0x6F74, [0x04E0, 0x6000] + B(gd))            # CLR @>6000 (back) / entry
    # Block reads (>5094 path, bank 0 >50B2): R4 to the port in R1, B *R6
    gc = g
    g = glue(b3, g, 4, at_r1(), B(0x70B6), gc, pre=xl_head(4)[2:])
    put(b0, 0x70B2, [0xC802, T0, 0x04E0, 0x6000 + 2 * XLAT_BANK, 0x0456, 0x1000],
        [0xD844, 0x0402, 0x1000, 0xD860, 0x8389, 0x0402, 0x0456])
    put(b3, 0x70B6, [0x04E0, 0x6000] + B(gc))
    assert g <= 0x70B6 or g > 0x70BE
    # Bank 1: block reads and the volume table, R6 to *R5. In RAM: bank 1
    # is full now that the cassette driver is back.
    ram = bytearray(GLUE1_END - GLUE1)
    g = GLUE1
    for site in (0x784A, 0x7864, 0x797E, 0x7998, 0x79B4):
        put(b1, site, B(g) + [0x1000, 0x1000], [0xD546, 0x06C6, 0xD546, 0x06C6])
        g = glue(ram, g, 6, at_r5(), B(site + 8), g + 4, pre=xl_head(6), base=GLUE1)
    assert g <= GLUE1_END
    low[GLUE1] = list(struct.unpack(">%dH" % ((g - GLUE1) // 2), bytes(ram[:g - GLUE1])))
    return init_ret


def pager(sig, sv):
    """The pager (RAM >3E00->3FFF, copied at boot): BLWP @PAGEV / DATA 2*v
    from a translation that found TAB 0. Takes the piece in the slot out of
    TAB, copies the piece of v's granule from its ROM bank into the slot
    (GRAM), puts it in TAB and returns to the bank it was called from
    (told by the word at sig[0]: sig[1] in bank 0, sig[2] in bank 1, else
    bank 3). -> {address: words} for low memory."""
    sa, v0, v1 = sig
    code = [
        0xC07E,                  # MOV  *R14+,R1    2*v
        0xA04D,                  # A    R13,R1
        0xC051,                  # MOV  *R1,R1      v
        0x09C1,                  # SRL  R1,12
        0xA041,                  # A    R1,R1
        0xC0A1, GP,              # MOV  @GP(R1),R2  its descriptor
        0x1601,                  # JNE  +1
        0x10FF,                  # JMP  $           (never: no piece)
        0xC282,                  # MOV  R2,R10
        0xC0E0, CUR,             # MOV  @CUR,R3     out of TAB
        0xC123, 8,               # MOV  @8(R3),R4
        0x04E4, TABR,            # CLR  @TABR(R4)
        0xC123, 12,              # MOV  @12(R3),R4
        0x04E4, TABR,            # CLR  @TABR(R4)
        0xC020, sa,              # MOV  @sig,R0     the caller's bank
        0x0209, 0x6000,          # LI   R9,>6000
        0x0280, v0,              # CI   R0,v0
        0x1307,                  # JEQ  ok
        0x0209, 0x6002,          # LI   R9,>6002
        0x0280, v1,              # CI   R0,v1
        0x1302,                  # JEQ  ok
        0x0209, 0x6000 + 2 * XLAT_BANK,   # LI R9,>6006
        0xC0F2,                  # ok: MOV *R2+,R3  bank
        0xC132,                  # MOV  *R2+,R4     ROM address
        0xC172,                  # MOV  *R2+,R5     bytes
        0xC1B2,                  # MOV  *R2+,R6     GROM address
        0x0207, 0x9C02,          # LI   R7,>9C02
        0xD5C6, 0x06C6, 0xD5C6,  # MOVB R6,*R7 / SWPB R6 / MOVB R6,*R7
        0x04D3,                  # CLR  *R3         the piece's bank
        0x0208, 0x9C00,          # LI   R8,>9C00
        0xD634,                  # L: MOVB *R4+,*R8
        0x0605,                  # DEC  R5
        0x16FD,                  # JNE  L
        0x04D9,                  # CLR  *R9         back
        0xC132,                  # MOV  *R2+,R4     into TAB
        0xC932, TABR,            # MOV  *R2+,@TABR(R4)
        0xC132,                  # MOV  *R2+,R4
        0xC932, TABR,            # MOV  *R2+,@TABR(R4)
        0xC80A, CUR,             # MOV  R10,@CUR
        0x0380]                  # RTWP
    assert PAGER + 2 * len(code) <= RAM_END
    desc = []
    gp = [0] * 16
    for k, tabs in enumerate(sv.tabs):
        gs = sorted(tabs)
        gs = (gs + gs)[:2]
        d = DESC + 16 * k
        for g in gs:
            gp[g] = d
        desc += [0x6000 + 2 * (SWAP_BANK + k), 0x6000, len(sv.data[k]), 0x6000 + sv.at,
                 2 * gs[0], tabs[gs[0]], 2 * gs[1], tabs[gs[1]]]
    assert DESC + 2 * len(desc) <= PWS
    return {PAGEV: [PWS, PAGER, DESC], GP: gp, DESC: desc, PAGER: code}


def patch_boot(bank2, init_ret):
    """Bank 2: the boot, from the menu (bank 0 >7FFA: CLR @>6004, then bank 2
    >7FFE: JMP BOOT2). Copies the low-memory code (the stream), then the
    card's init (>2004), which switches back to bank 0 (patched >2008) and
    returns to INIT_RET (>8300 in R12, the PME)."""
    put(bank2, BOOT2, [
        0x02E0, 0x8380,          # LWPI >8380
        0x0204, 0x9C02,          # LI   R4,>9C02
        0x04E0, 0x3900,          # CLR  @>3900
        0x0201, STREAM,          # LI   R1,STREAM
        0xC171,                  # L: MOV *R1+,R5   address (0: end)
        0x1305,                  #    JEQ  done
        0xC1B1,                  #    MOV  *R1+,R6  words
        0xCD71,                  # L2: MOV *R1+,*R5+
        0x0606,                  #    DEC  R6
        0x16FD,                  #    JNE  L2
        0x10F9,                  #    JMP  L
        0x04C3,                  # done: CLR R3
        0x020B, init_ret,        # LI   R11,INIT_RET
        0x0460, 0x2004])         # B    @>2004
    put(bank2, 0x7FFE, [0x1000 | ((BOOT2 - 0x8000) // 2 & 0xFF)])


def patch_menu(b0):
    """The ROM's start address. The menu entry is in the GROM (gpl_menu):
    FinalGROM99 loads the GROM file only for an entry of the G file, so the
    ROM header lists nothing (it would be a second, ROM-only entry)."""
    w16(b0, 0x0006, 0)
    put(b0, ENTRY, [0x04E0, 0x6000 + 2 * DATA_BANK])  # CLR @>6004


# GPL at GROM >6020: CLR @>6000 (ROM bank 0, also after a reset from another
# bank), DST >7FFA,@>8300, XML >F0 (BL to the address in >8300: ENTRY).
GPL_START = 0x6020
GPL_STUB = bytes([0x86, 0x8F, 0xDD, 0x00,
                  0xBF, 0x00, ENTRY >> 8, ENTRY & 0xFF,
                  0x0F, 0xF0])


def gpl_menu(img):
    """GROM >6000: a GPL header (byte 3 'G': FinalGROM99's GRAM mode, which
    the pager needs) with one program, "P-SYSTEM", that starts the ROM."""
    head = bytes([0xAA, 0x01, 0x00, ord("G"), 0, 0, 0x60, 0x10]) + bytes(8)
    entry = asm([0x0000, GPL_START]) + bytes([8]) + b"P-SYSTEM"
    data = head + entry + bytes(GPL_START - 0x6000 - len(head) - len(entry)) + GPL_STUB
    assert len(data) <= layout.HEADER and not any(img[:layout.HEADER][4:])
    img[:len(data)] = data
    # No other GROM chip may look like a GPL header to the console or FinalGROM99.
    for c in range(1, layout.N_CHIPS):
        assert img[c * layout.CHIP] != 0xAA


def patch_ram(ram):
    """The low-memory code (8K image at >2000)."""
    r = lambda a: a - 0x2000
    # GROM: the OS: volume (port table >2CFA + 2*(unit-15)) moves from the
    # card's port to the console port. Its addresses stay the card's: the
    # ROM translates them (patch_xlat).
    assert ram[r(0x2CFE):r(0x2D00)] == b"\x5B\xFC"
    w16(ram, r(0x2CFE), 0x9800)
    # The init's second copy (BL @>6070): back to bank 0 instead.
    assert ram[r(0x2008):r(0x200C)] == asm([0x06A0, 0x6070])
    ram[r(0x2008):r(0x200C)] = asm([0x04E0, 0x6000])
    # Bank switch: CRU >1F80 bit 0 -> write to >6002 / >6000. Like the card's,
    # >352C and >353C keep R12 in >29A4, and >3540 (an entry too) takes it
    # back from there. >3536 (T0) is free.
    assert ram[r(0x352C):r(0x352E)] == b"\xC8\x0C"
    ram[r(0x352C):r(0x354C)] = asm([
        0xC80C, 0x29A4, 0x04E0, 0x6002, 0x045B,  # >352C MOV R12,@>29A4; CLR @>6002; RT
        0, 0, 0,                                 # >3536 free (T0)
        0xC80C, 0x29A4,                          # >353C MOV R12,@>29A4
        0x04E0, 0x6000, 0xC320, 0x29A4, 0x045B,  # >3540 CLR @>6000; MOV @>29A4,R12; RT
        0])


def signature(banks):
    """A ROM address whose word tells bank 0, bank 1 and bank 3 apart."""
    for a in range(0x7000, 0x8000, 2):
        w = [struct.unpack(">H", bytes(b[o(a):o(a) + 2]))[0] for b in banks]
        if len(set(w)) == 3:
            return a, w[0], w[1]
    raise SystemExit("no signature word")


def build_rom(rom, grom, tab, sv, vols=()):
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
    # No power-up routine (the card's, at >6038, is gone).
    for img in (b0, b1):
        w16(img, 0x0004, 0)
    bank2, b3 = bytearray(0x2000), bytearray(0x2000)
    glue1 = {}
    init_ret = patch_xlat(b0, b1, b3, glue1)
    assert b0[:0x1000] == b1[:0x1000]
    patch_menu(b0)
    patch_ram(ram)
    for site in romvol.SITES:               # the BIOS's DSR calls (bank 1)
        put(b1, site, [0x0420, romvol.ROMV], [0x0420, romvol.DSR])
    if vols:
        romvol.patch_units(ram)
    stream = bytearray()
    blocks = bootcode.blocks(grom)
    for addr, data in blocks:
        assert addr + len(data) <= 0x390C
        data = bytes(ram[addr - 0x2000:addr - 0x2000 + len(data)])
        stream += asm([addr, len(data) // 2]) + data
    # the pager and the TAB
    low = pager(signature((b0, b1, b3)), sv)
    low[TABR] = tab
    low.update(glue1)
    first = SWAP_BANK + len(sv.data)        # the ROM volumes' first bank
    rv = romvol.low(first, [len(v) // romvol.SECTOR for v in vols], banner.BANNER)
    rv.update(banner.low(grom, romvol.ROMV))
    assert not set(rv) & set(low) and max(rv) < PAGEV
    low.update(rv)
    end = 0
    for addr in sorted(low):                # no two blocks overlap
        assert addr >= end, "low memory >%04X overlaps" % addr
        end = addr + 2 * len(low[addr])
    for addr in sorted(low):
        stream += asm([addr, len(low[addr])] + low[addr])
    stream += asm([0])
    bank2[STREAM - 0x6000:STREAM - 0x6000 + len(stream)] = stream
    assert STREAM - 0x6000 + len(stream) <= o(BOOT2)
    patch_boot(bank2, init_ret)
    banks = [b0, b1, bank2, b3]
    for k, data in enumerate(sv.data):
        assert len(banks) == SWAP_BANK + k and len(data) <= 0x2000
        banks.append(bytearray(data) + bytearray(0x2000 - len(data)))
    assert len(banks) == first
    banks += romvol.banks(vols)
    while len(banks) < N_BANKS or len(banks) & (len(banks) - 1):
        banks.append(bytearray(0x2000))     # a power of 2 (FinalGROM99's mask)
    for b in banks:   # no ROM menu entry in any bank (see patch_menu)
        assert b[0] != 0xAA or b[6:8] == b"\0\0"
    return b"".join(bytes(b) for b in banks), moves


# ---------------------------------------------------------------- GROM

def build_grom(grom, drop=()):
    """The OS: volume rearranged in 40K (layout.py), some segments left out,
    some swapped. -> (GROM image, TAB, Swap)."""
    img, tab, us, ps, at, sv = layout.build(grom, drop)
    img = bytearray(img)
    gpl_menu(img)
    return bytes(img), tab, sv


LAYOUT = """<?xml version="1.0" encoding="utf-8"?>
<romset version="1.0">
   <resources>
      <rom id="romimage" file="PCODEC.bin"/>
      <rom id="gromimage" file="PCODEG.bin"/>
   </resources>
   <configuration>
      <pcb type="paged378">
         <socket id="rom_socket" uses="romimage"/>
         <socket id="grom_socket" uses="gromimage"/>
      </pcb>
   </configuration>
</romset>
"""


def rpk(crom, cgrom):
    """One file for emulators (js99er, MAME): ROM + GROM, write-to-ROM banking."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("layout.xml", LAYOUT)
        z.writestr("PCODEC.bin", crom)
        z.writestr("PCODEG.bin", cgrom)
    return buf.getvalue()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--drop", default="")
    ap.add_argument("--out", default=os.path.join(ROOT, "out"))
    ap.add_argument("--disks", default=os.path.join(ROOT, "data", "disks"),
                    help="folder with %s (ROM volumes #10-#12)" % ", ".join(romvol.DISKS))
    ap.add_argument("--no-disks", action="store_true", help="no ROM volumes (64K ROM)")
    args = ap.parse_args(argv)
    rom, grom = extract.extract(paths.pcode_ts())
    cgrom, tab, sv = build_grom(grom, tuple(x for x in args.drop.split(",") if x))
    vols = () if args.no_disks else romvol.volumes(args.disks)
    crom, moves = build_rom(rom, grom, tab, sv, vols)
    os.makedirs(args.out, exist_ok=True)
    for name, data in (("PCODE8.bin", crom), ("PCODEC.bin", crom), ("PCODEG.bin", cgrom)):
        with open(os.path.join(args.out, name), "wb") as f:
            f.write(data)
    with open(os.path.join(args.out, "PCODE.rpk"), "wb") as f:
        f.write(rpk(crom, cgrom))
    if vols:
        with open(os.path.join(args.out, "WORK.DSK"), "wb") as f:
            f.write(romvol.work_disk(args.disks))
    print("ROM %d bytes (%d words moved, %d ROM volumes), GROM %d bytes"
          % (len(crom), len(moves), len(vols), len(cgrom)))


if __name__ == "__main__":
    main()
