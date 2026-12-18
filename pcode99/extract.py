"""Extract the P-Code card ROM and GROM from js99er's p-code-card.ts.

The ROM in js99er is 16K: two 8K banks seen at >4000->5FFF. The first 4K of
both banks is the same (on the card: a 4K chip at >4000 and an 8K chip paged
in 4K halves at >5000 by CRU bit >1F80). The GROM is 64K: eight 6K GROMs on
8K boundaries, on the card's own port (>5BFC read data, >5FFE write address).
"""
import re
import sys


def extract(ts_path):
    with open(ts_path, encoding="utf-8") as f:
        text = f.read()
    out = {}
    for name in ("PCODE_DSR_ROM", "PCODE_GROM"):
        m = re.search(r"export const %s = \[(.*?)\];" % name, text, re.S)
        if not m:
            raise ValueError("%s not found in %s" % (name, ts_path))
        body = re.sub(r"//.*", "", m.group(1))
        out[name] = bytes(int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", body))
    rom, grom = out["PCODE_DSR_ROM"], out["PCODE_GROM"]
    if len(rom) != 0x4000 or len(grom) != 0x10000 or rom[:0x1000] != rom[0x2000:0x3000]:
        raise ValueError("unexpected P-Code card layout")
    return rom, grom


def banks(rom):
    """The two 8K images as the CPU sees >4000->5FFF with the bank bit 0 / 1."""
    return rom[0:0x2000], rom[0x2000:0x4000]


if __name__ == "__main__":
    rom, grom = extract(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else "."
    open(out + "/pcode_rom.bin", "wb").write(rom)
    open(out + "/pcode_grom.bin", "wb").write(grom)
