"""The OS: volume rearranged for a cartridge's 40K of GROM (FinalGROM99).

The p-System keeps the card's GROM addresses ("virtual" here): 8 GROMs of
6K on 8K boundaries, the gaps included in segment offsets and long jumps.
The cartridge ROM translates every address it writes to the GROM port:

    physical = virtual + TAB[virtual >> 12]

so each 4K of virtual address ("granule": A = >x000->x0FFF, B = >x1000->
x17FD of a card GROM) has its own place in the cartridge's GROMs. A GROM
address counter wraps inside its 8K chip, so what is read on in sequence
(a segment run in place, a block) never crosses a cartridge chip boundary
or the end of a granule, unless the two granules of one card GROM stay
together ("merged": a segment that runs across >x1000).

The segments that run across a card GROM gap ("straddlers") keep their
offset in the GROM (the gap stays where their code expects it); the others
move freely (the block table follows), and some segments can be left out.
"""
import random
import struct

from . import volume

GRANULE = 0x1000
B_END = volume.GAP_FREE          # >17FE: end of a card GROM's data
CHIP = 0x2000                    # cartridge GROM chip
N_CHIPS = 5                      # GROMs 3-7
BASE = 0x6000
FIXED_END = 0x34A                # header, block table, directory, block 6


class Unit:
    def __init__(self, name, start, end, blocks, data):
        self.name, self.start, self.end = name, start, end
        self.blocks = blocks         # [(block, gap-free offset in the unit)]
        self.data = bytearray(data)  # gap-free bytes
        g = B_END - (start & 0x1FFF)
        self.head = g if g < len(data) else None   # bytes before the gap
        self.at = None               # new virtual start

    def vaddr(self, off):
        if self.head is not None and off >= self.head:
            return ((self.at >> 13) + 1) * 0x2000 + off - self.head
        return self.at + off


def units(grom, drop):
    blocks = volume.table(grom)
    vol, files = volume.directory(grom, blocks)
    segs = volume.segments(grom, blocks, files[0]["first"])
    P = volume.pos
    eov = max(blocks)
    names = {blocks[s[1]]: s for s in segs}
    # the blocks after the last segment's code (dictionary 2, MISCINFO, CHARAC)
    last = names[max(names)]
    tail = min(blocks[b] for b in blocks if b >= last[1] + (last[2] + 511) // 512)
    bounds = sorted(set([0, FIXED_END, tail, blocks[eov]] + list(names)))
    stream = bytearray()
    for chip in range(8):
        stream += grom[chip * 0x2000:chip * 0x2000 + B_END]
    out = []
    for lo, hi in zip(bounds, bounds[1:]):
        name = names[lo][0] if lo in names else ("FIXED" if lo == 0 else ("TAIL" if lo == tail else "?"))
        bl = [(b, P(a) - P(lo)) for b, a in blocks.items() if lo <= a < hi and b != eov]
        out.append(Unit(name, lo, hi, sorted(bl), stream[P(lo):P(hi)]))
    dropped = [s for s in segs if s[0] in drop]
    # no code for a dropped segment: out of its dictionary
    for name, first, size, dict_blk, idx in dropped:
        d = blocks[dict_blk]
        for u in out:
            if u.start <= d < u.end:
                o = P(d) - P(u.start) + 4 * idx
                u.data[o:o + 4] = b"\0\0\0\0"
    keep = [u for u in out if u.name not in drop]
    return keep, blocks, eov


def place(us, rng):
    """Virtual placement: straddlers at their card GROM, the fixed part at 0,
    the rest in random free granule space. Returns {granule: [lo, hi)} used."""
    used = {}                        # granule -> list of (lo, hi) virtual

    def mark(lo, hi):
        g = lo >> 12
        used.setdefault(g, []).append((lo, hi))

    for u in us:
        u.at = None
        if u.name == "FIXED":
            u.at = 0
        elif u.head is not None:
            u.at = u.start
    for u in us:
        if u.at is None:
            continue
        n = len(u.data)
        if u.head is None:
            mark(u.at, u.at + n)
        else:
            mark(u.at, u.at + u.head)
            nxt = ((u.at >> 13) + 1) * 0x2000
            mark(nxt, nxt + n - u.head)
    free = []
    for c in range(8):
        for g in (2 * c, 2 * c + 1):
            lo = g * GRANULE
            hi = lo + (GRANULE if g % 2 == 0 else B_END - GRANULE)
            free.append([lo, hi])
    # cut the used parts out of the free list
    for g, spans in used.items():
        for lo, hi in spans:
            nf = []
            for a, b in free:
                if b <= lo or a >= hi:
                    nf.append([a, b])
                else:
                    if a < lo:
                        nf.append([a, lo])
                    if hi < b:
                        nf.append([hi, b])
            free = nf
    movable = [u for u in us if u.at is None]
    rng.shuffle(movable)
    movable.sort(key=lambda u: -len(u.data) if rng.random() < 0.7 else 0)
    for u in movable:
        n = len(u.data)
        fits = [f for f in free if f[1] - f[0] >= n]
        if not fits:
            return None
        f = rng.choice(fits) if rng.random() < 0.5 else min(fits, key=lambda f: f[1] - f[0])
        if f[1] & 0xFFF and f[1] & 0x1FFF != B_END:    # up against a straddler
            f[1] -= n
            u.at = f[1]
        else:
            u.at = f[0]
            f[0] += n
        mark(u.at, u.at + n)
    return used


def pieces(used):
    """[(granules, virtual lo, hi)]: what goes to one place in the cartridge.
    The two granules of a card GROM stay together when something runs
    across >x1000."""
    out = []
    for c in range(8):
        a, b = used.get(2 * c, []), used.get(2 * c + 1, [])
        if any(hi > (2 * c + 1) * GRANULE for lo, hi in a):
            sp = a + b
            out.append(((2 * c, 2 * c + 1), min(x for x, y in sp), max(y for x, y in sp)))
        else:
            for g, sp in ((2 * c, a), (2 * c + 1, b)):
                if sp:
                    out.append(((g,), min(x for x, y in sp), max(y for x, y in sp)))
    return out


def pack(ps, rng):
    """Pieces into the cartridge's chips: {piece index: physical offset}."""
    order = sorted(range(len(ps)), key=lambda i: -(ps[i][2] - ps[i][1]) + rng.random() * 600)
    room = [0] * N_CHIPS
    at = {}
    first = [i for i in order if 0 in ps[i][0]][0]     # the header stays at >6000
    order.remove(first)
    at[first] = 0
    room[0] = ps[first][2] - ps[first][1]
    for i in order:
        n = ps[i][2] - ps[i][1]
        best = [c for c in range(N_CHIPS) if room[c] + n <= CHIP]
        if not best:
            return None
        c = min(best, key=lambda c: CHIP - room[c] - n)
        at[i] = c * CHIP + room[c]
        room[c] += n
    return at


def build(grom, drop=("REALOPS", "LONGOPS"), seed=1, tries=20000):
    """-> (40K GROM image, TAB: 16 words, units)."""
    us, blocks, eov = units(grom, drop)
    rng = random.Random(seed)
    for _ in range(tries):
        used = place(us, rng)
        if used is None:
            continue
        ps = pieces(used)
        at = pack(ps, rng)
        if at is not None:
            break
    else:
        raise SystemExit("no layout fits in %d bytes" % (N_CHIPS * CHIP))
    tab = [0] * 16
    for i, (gs, lo, hi) in enumerate(ps):
        for g in gs:
            tab[g] = (BASE + at[i] - lo) & 0xFFFF
    img = bytearray(N_CHIPS * CHIP)

    def phys(v):
        return (v + tab[v >> 12] - BASE) & 0xFFFF

    for u in us:
        n = len(u.data)
        if u.head is None:
            p = phys(u.at)
            img[p:p + n] = u.data
        else:
            p = phys(u.at)
            img[p:p + u.head] = u.data[:u.head]
            nxt = ((u.at >> 13) + 1) * 0x2000
            q = phys(nxt)
            img[q:q + n - u.head] = u.data[u.head:]
    # the block table, in the fixed part (virtual 0 = physical >6000)
    fixed = phys(0)
    newaddr = {}
    for u in us:
        for b, off in u.blocks:
            newaddr[b] = u.vaddr(off)
    tailu = [u for u in us if u.name == "TAIL"][0]
    newaddr[eov] = tailu.vaddr(len(tailu.data))
    for b in range(2, eov + 1):
        a = newaddr.get(b, 0) if b in blocks else 0
        img[fixed + 2 * (b + 2):fixed + 2 * (b + 2) + 2] = struct.pack(">H", a)
    return bytes(img), tab, us, ps, at
