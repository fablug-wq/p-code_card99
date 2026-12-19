"""The cartridge runs the p-System's compiler: a program with REAL, long
integers (INTEGER[20]) and strings, compiled from disk and run, prints what
it prints on the real card. The compiler uses REALOPS and LONGOPS, which the
cartridge swaps into GRAM (the pager, pcode99/build.py).

TI's p-System disks are not in this repository: put COMPILER.DSK (Compiler
disk) and EDT-FIL.DSK (Editor/Filer disk) in data/disks/ or in the folder
named by PCODE99_DISKS."""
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
from test_reference import screen40

DISKS = os.environ.get("PCODE99_DISKS", os.path.join(ROOT, "data", "disks"))
HAVE_DISKS = all(os.path.exists(os.path.join(DISKS, n)) for n in ("COMPILER.DSK", "EDT-FIL.DSK"))
GRAM = (os.path.join(ROOT, "harness", "gram.cjs"), {})

PROGRAM = """\
PROGRAM T;
VAR X, Y: REAL; L, M: INTEGER[20]; I: INTEGER; S: STRING;
BEGIN
  X := 1.5; X := X * 2.0;
  WRITELN('R=', X);
  WRITELN('S=', SQRT(16.0));
  WRITELN('SIN=', SIN(0.5):8:4, ' COS=', COS(0.5):8:4);
  WRITELN('EXP=', EXP(1.0):8:4, ' LN=', LN(10.0):8:4);
  WRITELN('ATAN=', ATAN(1.0):8:4, ' LOG=', LOG(100.0):8:4);
  Y := 7.0 / 2.0;
  WRITELN('T=', TRUNC(Y), ' RO=', ROUND(Y), ' A=', ABS(-2.5):5:1, ' SQR=', SQR(1.5):6:2);
  WRITELN('PWR=', PWROFTEN(3):8:1);
  L := 123456789; L := L * 1000; M := L DIV 7;
  WRITELN('L=', L, ' M=', M);
  I := TRUNC(L DIV 1000000000);
  STR(L, S); WRITELN('STR=', S, ' I=', I);
  S := CONCAT('AB', 'CD'); INSERT('X', S, 2); DELETE(S, 4, 1);
  WRITELN(S, ' ', POS('X', S), ' ', LENGTH(S), ' ', COPY(S, 2, 2));
  IF X > Y THEN WRITELN('GT') ELSE WRITELN('LE');
END.
"""

# What the real card prints (js99er's P-Code card, same disks).
EXPECTED = [
    "R= +3.0000000000000e+000",
    "S= +4.0000000000000e+000",
    "SIN=  0.4794 COS=  0.8776",
    "EXP=  2.7183 LN=  2.3026",
    "ATAN=  0.7854 LOG=  2.0000",
    "T=3 RO=4 A=  2.5 SQR=  2.25",
    "PWR=  1000.0",
    "L=123456789000 M=17636684142",
    "STR=123456789000 I=123",
    "AXBD 2 4 XB",
    "LE",
]


def rows(m):
    return [r.rstrip() for r in screen40(m) if r.strip()]


@unittest.skipUnless(AVAILABLE, "ti99-headless not set up (see README)")
@unittest.skipUnless(HAVE_DISKS, "no p-System disks in %s" % DISKS)
class Compiler(unittest.TestCase):

    def test_compile_and_run(self):
        with tempfile.TemporaryDirectory() as out:
            build.main(["--out", out])
            with open(os.path.join(DISKS, "COMPILER.DSK"), "rb") as f:
                comp = ucsd.add_text(f.read(), "T.TEXT", PROGRAM)
            dsk = {1: comp, 2: os.path.join(DISKS, "EDT-FIL.DSK")}
            with Machine(os.path.join(out, "PCODE8.bin"), grom=os.path.join(out, "PCODEG.bin"),
                         dsk=dsk, cards=[GRAM]) as m:
                m.menu(2)
                m.wait_text("Command", max_frames=6000)
                m.type("C")                              # Compile
                m.frames(600)
                m.type("#4:T\r")                         # the source: disk 1 (unit #4)
                m.frames(300)
                m.type("#4:T\r")                         # the code file
                for _ in range(40):
                    m.frames(300)
                    text = rows(m)
                    if text and text[0].startswith("Command") or any("rror" in r for r in text):
                        break
                self.assertIn("19     lines compiled", text, "\n".join(text))
                m.type("R")                              # Run
                for _ in range(20):
                    m.frames(300)
                    text = rows(m)
                    if text and text[-1] == EXPECTED[-1]:
                        break
                self.assertEqual(text[-len(EXPECTED):], EXPECTED, "\n".join(text))


if __name__ == "__main__":
    unittest.main()
