"""The cartridge (FinalGROM99 images from pcode99.build) in ti99-headless:
it boots to the p-System's command line like the real card, and its GROM
layout keeps what the p-System reads in sequence inside one GROM chip."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "ti99-headless"))
sys.path.insert(0, ROOT)

try:
    import ti99headless
    from ti99headless import Machine
    AVAILABLE = ti99headless.available()
except ImportError:
    AVAILABLE = False

from pcode99 import build, extract, layout, paths
from test_reference import screen40


class Layout(unittest.TestCase):

    def test_units_stay_in_one_chip(self):
        rom, grom = extract.extract(paths.pcode_ts())
        img, tab, us, ps, at, sv = layout.build(grom)
        self.assertEqual(len(img), 0xA000)
        self.assertNotEqual(img[0], 0xAA)                # no GPL header for the console
        self.assertEqual(img[3], ord("G"))               # FinalGROM99: GRAM mode
        for i, (gs, lo, hi) in enumerate(ps):
            p = at[i]
            self.assertEqual(p // 0x2000, (p + hi - lo - 1) // 0x2000, (gs, hex(lo)))
            self.assertGreaterEqual(p, layout.HEADER)
        # the swapped pieces: one slot, out of TAB but the first
        self.assertEqual(len(sv.idx), 2)
        self.assertEqual(sv.at // 0x2000, (sv.at + sv.size - 1) // 0x2000)
        for k, i in enumerate(sv.idx):
            for g in ps[i][0]:
                self.assertEqual(tab[g] != 0, k == 0, g)
        for g, v in enumerate(tab):                      # 0 means "swapped out" only
            self.assertTrue(v != 0 or any(g in ps[i][0] for i in sv.idx[1:]), g)
        for u in us:                                     # each part in one granule group
            spans = [(u.at, u.at + (u.head or len(u.data)))]
            if u.head is not None:
                nxt = ((u.at >> 13) + 1) * 0x2000
                spans.append((nxt, nxt + len(u.data) - u.head))
            for lo, hi in spans:
                g = [gs for gs, a, b in ps if a <= lo and hi <= b]
                self.assertTrue(g, (u.name, hex(lo), hex(hi)))


def fg99_entries(name, data):
    """What FinalGROM99's SD loader (avr/loader.c, genProgEntries) lists
    for one .BIN file: [(file, mode byte 3, start, menu name)]."""
    q = name[-1]
    pos = 0
    while True:
        b = data[pos:pos + 12]
        if len(b) < 8:
            return []
        if q != "G" and (b[0] != 0xAA or not 0x60 <= b[6] < 0x80):
            return []                                  # "invalid ROM image"
        if q == "G" and b[0] == 0xAA and b[1] >= 0x80:
            return [(name, b[3], None, "autostart")]
        nxt = b[6] << 8 | b[7]
        if q != "G" or (b[0] == 0xAA and nxt >= 0x6000):
            break
        pos += 0x2000
    out = []
    while nxt:
        e = data[nxt - 0x6000:nxt - 0x6000 + 5 + 20]
        start, n = e[2] << 8 | e[3], e[4]
        out.append((name, b[3], start, e[5:5 + n].decode("latin1")))
        nxt = e[0] << 8 | e[1]
    return out


class FinalGROM99(unittest.TestCase):
    """FinalGROM99 loads the G file (and then the C file) only for a menu
    entry of the G file (loadImage: *q == 'G'); GRAM mode is byte 3 of the
    file of that entry."""

    def test_one_entry_from_the_grom_file(self):
        with tempfile.TemporaryDirectory() as out:
            build.main(["--out", out])
            files = {}
            for n in ("PCODEC", "PCODEG"):
                with open(os.path.join(out, n + ".bin"), "rb") as f:
                    files[n] = f.read()
        entries = [e for n, d in files.items() for e in fg99_entries(n, d)]
        self.assertEqual(entries, [("PCODEG", ord("G"), build.GPL_START, "P-SYSTEM")])


@unittest.skipUnless(AVAILABLE, "ti99-headless not set up (see README)")
class Cartridge(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        build.main(["--out", cls.tmp.name])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def boot(self, m):
        m.menu(2)
        for _ in range(30):
            m.frames(120)
            text = screen40(m)
            if text[0].startswith("Command: E(dit, R(un"):
                return text
        self.fail("\n".join(text))

    def test_menu_lists_it_once(self):
        out = self.tmp.name
        with Machine(os.path.join(out, "PCODE8.bin"), grom=os.path.join(out, "PCODEG.bin"),
                     cards=[(os.path.join(ROOT, "harness", "gram.cjs"), {})]) as m:
            m.frames(100)
            m.press("SPACE", hold=6, gap=60)
            m.frames(60)
            text = "\n".join(m.screen_text())
            self.assertEqual(text.count("P-SYSTEM"), 1, text)
            self.assertIn("2 FOR P-SYSTEM", text)

    def test_boots_with_an_always_on_dsr(self):
        # Like APEDSK99: its DSR RAM answers at >4000 whatever the CRU base.
        out = self.tmp.name
        with Machine(os.path.join(out, "PCODE8.bin"), grom=os.path.join(out, "PCODEG.bin"),
                     disk="GENERIC",
                     cards=[(os.path.join(ROOT, "harness", "gram.cjs"), {}),
                            (os.path.join(ROOT, "harness", "dsr_always.cjs"), {})]) as m:
            self.assertTrue(m.card(1)["patched"])
            self.boot(m)

    def test_boots_to_command_line(self):
        out = self.tmp.name
        with Machine(os.path.join(out, "PCODE8.bin"), grom=os.path.join(out, "PCODEG.bin"),
                     cards=[(os.path.join(ROOT, "harness", "gram.cjs"), {})]) as m:
            text = self.boot(m)
            self.assertIn("U.C.S.D.  p-System  IV.0", "\n".join(text))
            m.type("X")                                  # eXecute: asks for a file
            m.frames(300)
            self.assertTrue(screen40(m)[0].startswith("What file?"), screen40(m)[0])
            m.type("\r")
            m.frames(300)
            self.assertTrue(screen40(m)[0].startswith("Command: E(dit, R(un"), screen40(m)[0])

    def test_message_while_it_starts(self):
        # the screen says the p-System is starting (banner.py) until the
        # p-System clears it for "Welcome"
        out = self.tmp.name
        with Machine(os.path.join(out, "PCODE8.bin"), grom=os.path.join(out, "PCODEG.bin"),
                     cards=[(os.path.join(ROOT, "harness", "gram.cjs"), {})]) as m:
            m.menu(2)
            m.frames(300)
            text = [r.strip() for r in screen40(m) if r.strip()]
            self.assertEqual(text, ["U.C.S.D. p-System is starting.", "Please wait..."])
            text = self.boot(m)
            self.assertNotIn("Please wait...", [r.strip() for r in text])

    def test_without_rom_volumes(self):
        # --no-disks: the 64K ROM of before, no units #10-#12
        with tempfile.TemporaryDirectory() as out:
            build.main(["--out", out, "--no-disks"])
            self.assertEqual(os.path.getsize(os.path.join(out, "PCODEC.bin")), 0x10000)
            with Machine(os.path.join(out, "PCODE8.bin"), grom=os.path.join(out, "PCODEG.bin"),
                         cards=[(os.path.join(ROOT, "harness", "gram.cjs"), {})]) as m:
                self.boot(m)
                m.type("F"); m.frames(1200)
                text = screen40(m)
                self.assertTrue(any(r.startswith("Can't find SYSTEM.FILER") for r in text), text)


if __name__ == "__main__":
    unittest.main()
