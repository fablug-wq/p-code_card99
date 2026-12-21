"""UCSD p-System disk images (the directory at block 2, big-endian, as the
TI-99/4A p-System writes it): a blank work disk, a text file added, for the
tests."""
import struct

BLOCK = 512
DIR = 2 * BLOCK          # the directory: volume entry + 77 file entries of 26 bytes
ENTRY = 26
TEXTFILE = 3


def text_pages(text):
    """A .TEXT file's body: a 1K header (zeros), then 1K pages of lines
    (DLE + 32 + indent, the line, CR), each page padded with NULs."""
    body, page = bytearray(), bytearray()
    for line in text.splitlines():
        s = line.lstrip(" ")
        ind = len(line) - len(s)
        rec = (bytes([16, 32 + ind]) if ind else b"") + s.encode("ascii") + b"\r"
        if len(page) + len(rec) > 1023:
            body += page + bytes(1024 - len(page))
            page = bytearray()
        page += rec
    body += page + bytes(1024 - len(page))
    return bytes(1024) + bytes(body)


def add_text(img, name, text):
    """The disk image with name (e.g. "T.TEXT") added after the last file."""
    d = bytearray(img)
    dirb = d[DIR:DIR + 4 * BLOCK]
    nf = struct.unpack(">H", dirb[16:18])[0]
    last = dirb[ENTRY * nf:ENTRY * nf + ENTRY]
    first = struct.unpack(">H", last[2:4])[0] if nf else 6
    data = text_pages(text)
    nblk = len(data) // BLOCK
    eov = struct.unpack(">H", dirb[14:16])[0]      # the volume's blocks
    assert first + nblk <= eov and nf < 77, "no room on the disk"
    e = bytearray(ENTRY)
    struct.pack_into(">HHH", e, 0, first, first + nblk, TEXTFILE)
    e[6] = len(name)
    e[7:7 + len(name)] = name.encode("ascii")
    struct.pack_into(">H", e, 22, BLOCK)            # bytes in the last block
    e[24:26] = last[24:26] if nf else dirb[20:22]   # the last file's date, or the volume's
    dirb[ENTRY * (nf + 1):ENTRY * (nf + 2)] = e
    struct.pack_into(">H", dirb, 16, nf + 1)
    d[DIR:DIR + 4 * BLOCK] = dirb
    d[first * BLOCK:first * BLOCK + len(data)] = data
    return bytes(d)


def blank(img, name="WORK"):
    """The disk image with an empty directory and the volume name name: a
    work disk (sector 0, the TI controller's, stays as it is)."""
    d = bytearray(img)
    dirb = bytearray(d[DIR:DIR + 4 * BLOCK])
    dirb[6] = len(name)
    dirb[7:14] = name.encode("ascii").ljust(7, b"\0")
    struct.pack_into(">H", dirb, 16, 0)
    dirb[ENTRY:] = bytes(len(dirb) - ENTRY)
    d[DIR:DIR + 4 * BLOCK] = dirb
    d[6 * BLOCK:] = bytes(len(d) - 6 * BLOCK)
    return bytes(d)
