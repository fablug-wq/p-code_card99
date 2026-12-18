"""The real P-Code card (js99er's) in ti99-headless: the reference the
cartridge is compared with. It boots UCSD p-System IV.0 to its command line
with no disk, and the trace card says what the card's code did."""
import os
import sys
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

from pcode99 import paths


def screen40(m):
    """The 40-column text screen (the p-System uses text mode)."""
    v, r = m.vram(), m.vregs()
    nt = (r[2] & 0xF) * 0x400
    return [bytes(v[nt + 40 * y:nt + 40 * y + 40]).decode("latin1") for y in range(24)]


@unittest.skipUnless(AVAILABLE, "ti99-headless not set up (see README)")
class ReferenceCard(unittest.TestCase):

    def test_boots_to_command_line(self):
        card = (os.path.join(ROOT, "harness", "pcode_card.cjs"), {"ts": paths.pcode_ts()})
        with Machine(None, cards=[card]) as m:
            for _ in range(20):
                m.frames(120)
                text = screen40(m)
                if text[0].startswith("Command: E(dit, R(un"):
                    break
            self.assertTrue(text[0].startswith("Command: E(dit, R(un"), "\n".join(text))
            self.assertIn("U.C.S.D.  p-System  IV.0", "\n".join(text))


if __name__ == "__main__":
    unittest.main()
