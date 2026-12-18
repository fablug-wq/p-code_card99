"""The OS: volume in the P-Code card GROMs, and its new layout for a cartridge.

On the card, GROM address 0 holds a header ("FA 01 ...") whose words are a
table: the GROM address of volume block n is the word at 2*(n+2). The GROMs
are 6K on 8K boundaries; the p-System skips the gaps when it reads on
(the mask >17FE and the step >0802 in its RAM variables >2CDE/>2CE0), and
it runs the code segments in place from GROM.

A cartridge (FinalGROM99) has GROMs 3-7: 40K, linear, from >6000. The new
layout removes the gaps (the order and the offsets of the data stay as they
are, so everything read on across a gap reads on in the same way), drops
the 4K of 9900 code at >E800 (it goes to ROM) and, if asked, one segment.
"""
import struct

GAP_FREE = 0x17FE   # the p-System skips from xx17FE to the next GROM


def pos(a):
    """Gap-free position of a card GROM address."""
    return (a >> 13) * GAP_FREE + (a & 0x1FFF)


def table(grom):
    """{volume block: card GROM address} from the header."""
    n_words = 2 + grom[3]           # >0067: the highest block number (eov - 1)
    out = {}
    for i in range(0, n_words + 2):
        a = struct.unpack(">H", grom[2 * i:2 * i + 2])[0]
        blk = i - 2
        if blk >= 2 and a:
            out[blk] = a
    return out


def directory(grom, blocks):
    d = grom[blocks[2]:blocks[2] + 26 * 78]
    vol = {"name": d[7:7 + d[6]].decode(), "eov": struct.unpack(">H", d[14:16])[0],
           "files": struct.unpack(">H", d[16:18])[0]}
    files = []
    for i in range(vol["files"]):
        e = d[26 * (i + 1):26 * (i + 2)]
        first, nxt = struct.unpack(">HH", e[0:4])
        files.append({"name": e[7:7 + e[6]].decode(), "first": first, "next": nxt})
    return vol, files


def segments(grom, blocks, file_first):
    """Code segments of a code file: [(name, block, bytes)], following the
    chain of segment dictionaries (word 0xFE... of IV dictionaries is not
    used: the dictionaries are found as blocks whose name field is text)."""
    out = []
    for rel in range(0, 200):
        blk = file_first + rel
        if blk not in blocks:
            break
        sd = grom[blocks[blk]:blocks[blk] + 512]
        names = sd[64:192]
        if not all(32 <= c < 127 or c == 0 for c in names) or names[:1] == b"\x00":
            continue
        if not names[:8].decode("latin1").strip().isupper():
            continue
        for i in range(16):
            addr, leng = struct.unpack(">HH", sd[4 * i:4 * i + 4])
            if leng:
                out.append((sd[64 + 8 * i:72 + 8 * i].decode().strip(), file_first + addr, 2 * leng, blk, i))
    return out
