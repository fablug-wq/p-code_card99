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


if __name__ == "__main__":
    unittest.main()
