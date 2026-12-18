"""The 9900 code the card's power-up copies from GROM >E804 into low memory.

The card's routine at >4070 reads two words from the GROM (R5 = first RAM
address, R6 = end), writes R5 and R6-R5-2 at R5 and copies the next
R6-R5-4 GROM bytes after them. Power-up calls it once (>405E) and the code it
copied calls it a second time (GROM address going on).
"""


def blocks(grom, start=0xE804, count=2):
    """[(ram address, bytes as they end up in RAM)] for the copied blocks."""
    out, a = [], start
    for _ in range(count):
        r5 = int.from_bytes(grom[a:a + 2], "big")
        r6 = int.from_bytes(grom[a + 2:a + 4], "big")
        n = r6 - r5
        data = r5.to_bytes(2, "big") + (n - 2).to_bytes(2, "big") + grom[a + 4:a + 4 + n - 4]
        out.append((r5, bytes(data)))
        a += 4 + n - 4
    return out


def ram_image(grom):
    """Low memory >2000->3FFF with the copied blocks, zero elsewhere."""
    img = bytearray(0x2000)
    for addr, data in blocks(grom):
        img[addr - 0x2000:addr - 0x2000 + len(data)] = data
    return img
