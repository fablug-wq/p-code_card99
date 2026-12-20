"""The cartridge runs the p-System's Assembler and Linker (ASM-LNK.DSK): an
assembly procedure with a VAR parameter is assembled, a Pascal program that
calls it (EXTERNAL) is compiled, the two are linked and the result runs.

TI's p-System disks: data/disks/ (or the folder named by PCODE99_DISKS)."""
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

from pcode99 import build, ucsd
from test_compiler import DISKS, GRAM

HAVE_DISKS = all(os.path.exists(os.path.join(DISKS, n))
                 for n in ("COMPILER.DSK", "ASM-LNK.DSK", "EDT-FIL.DSK"))

# R10: the p-machine's stack (the VAR parameter's address on top), R11: return.
ASM = """\
        .PROC   SET42,1
        MOV     *R10+,R0
        LI      R1,42
        MOV     R1,*R0
        B       *R11
        .END
"""

PAS = """\
PROGRAM T;
VAR I: INTEGER;
PROCEDURE SET42(VAR X: INTEGER); EXTERNAL;
BEGIN
  I := 7;
  SET42(I);
  WRITELN('I=', I);
END.
"""


def rows(m):
    return [r.rstrip() for r in m.screen_text() if r.strip()]


@unittest.skipUnless(AVAILABLE, "ti99-headless not set up (see README)")
@unittest.skipUnless(HAVE_DISKS, "no p-System disks in %s" % DISKS)
class AssemblerLinker(unittest.TestCase):

    def step(self, m, keys, frames=900, until=None):
        m.type(keys)
        m.frames(frames)
        for _ in range(30):
            text = rows(m)
            if until is None or any(until in r for r in text):
                break
            m.frames(300)
        return text

    def test_assemble_link_run(self):
        with tempfile.TemporaryDirectory() as out:
            build.main(["--out", out])
            with open(os.path.join(DISKS, "COMPILER.DSK"), "rb") as f:
                comp = f.read()
            comp = ucsd.add_text(comp, "T.TEXT", PAS)
            comp = ucsd.add_text(comp, "N.TEXT", ASM)
            dsk = {1: comp, 2: os.path.join(DISKS, "ASM-LNK.DSK"),
                   3: os.path.join(DISKS, "EDT-FIL.DSK")}
            with Machine(os.path.join(out, "PCODE8.bin"), grom=os.path.join(out, "PCODEG.bin"),
                         dsk=dsk, cards=[GRAM]) as m:
                m.menu(2)
                m.wait_text("Command", max_frames=6000)
                for k in ("A", "#4:N\r", "#4:N\r"):      # Assemble N.TEXT to N.CODE
                    self.step(m, k)
                text = self.step(m, "\r", until="on this assembly")   # no listing
                self.assertTrue(any("on this assembly" in r for r in text), text)
                for k in ("C", "#4:T\r"):                # Compile T.TEXT
                    self.step(m, k)
                text = self.step(m, "#4:T\r", until="lines compiled")
                self.assertIn("7      lines compiled", text)
                for k in ("L", "#4:T\r", "#4:N\r", "\r", "\r"):   # host, lib, no more, no map
                    self.step(m, k)
                text = self.step(m, "#4:TL.CODE\r", until="Copying proc")
                self.assertIn("   Copying proc SET42", text)
                self.step(m, "X")
                text = self.step(m, "#4:TL\r", until="I=")
                self.assertEqual(text[-1], "I=42", text)


if __name__ == "__main__":
    unittest.main()
