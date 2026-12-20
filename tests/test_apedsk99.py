"""The cartridge with APEDSK99 (32K + disks on an Arduino): its own DSR
(TI's disk DSR adapted, always mapped at >4000) and the Arduino's FD1771
emulation, ported in harness/apedsk99.cjs. The p-System boots from it and
the Editor writes a file to #4 (DSK1); on a DSK with APEDSK99's protect tab
(byte >10 = 'P', CALL PDSK) the Editor says "ERROR: Writing out the file".

APEDSK99.DSR is not in this repository: data/apedsk99/APEDSK99.DSR (or the
path in APEDSK99_DSR), from https://github.com/jambuur/apedsk99 (TI/)."""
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
from test_compiler import DISKS, HAVE_DISKS, GRAM
from test_reference import screen40

DSR = os.environ.get("APEDSK99_DSR", os.path.join(ROOT, "data", "apedsk99", "APEDSK99.DSR"))


@unittest.skipUnless(AVAILABLE and HAVE_DISKS and os.path.exists(DSR),
                     "needs ti99-headless, data/disks and APEDSK99.DSR")
class APEDSK99(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        build.main(["--out", cls.tmp.name])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def edit_and_write(self, dsk1, editor_disk=True, volume="COMPILR"):
        dsk = {"1": dsk1}
        if editor_disk:
            dsk["2"] = os.path.join(DISKS, "EDT-FIL.DSK")
        ape = (os.path.join(ROOT, "harness", "apedsk99.cjs"), {"dsr": DSR, "dsk": dsk})
        out = self.tmp.name
        with Machine(os.path.join(out, "PCODE8.bin"), grom=os.path.join(out, "PCODEG.bin"),
                     disk="NONE", cards=[GRAM, ape]) as m:
            m.menu(2)
            for _ in range(40):
                m.frames(120)
                if screen40(m)[0].startswith("Command: E(dit, R(un"):
                    break
            self.assertIn("Welcome " + volume, "\n".join(screen40(m)))
            m.type("E"); m.frames(600); m.type("\r"); m.frames(600)
            m.type("I"); m.frames(200); m.type("PROGRAM X;\rBEGIN\rEND.\r"); m.frames(100)
            m.press("CTRL", "C"); m.frames(200)
            m.type("Q"); m.frames(300); m.type("W"); m.frames(300)
            m.type("#4:T\r"); m.frames(1500)
            return "\n".join(screen40(m)), m.card(1)["log"]

    def test_editor_writes_to_dsk1(self):
        text, log = self.edit_and_write(os.path.join(DISKS, "COMPILER.DSK"))
        self.assertIn("Your file is 32 bytes long.", text)
        self.assertGreater(log["writes"], 0)
        self.assertEqual(log["protected"], 0)

    def test_editor_from_rom_writes_to_work_disk(self):
        # only a blank work disk in DSK1: the Editor comes from ROM (#11)
        with open(os.path.join(DISKS, "COMPILER.DSK"), "rb") as f:
            work = ucsd.blank(f.read(), "WORK")
        p = os.path.join(self.tmp.name, "WORK.DSK")
        with open(p, "wb") as f:
            f.write(work)
        text, log = self.edit_and_write(p, editor_disk=False, volume="WORK")
        self.assertIn("Your file is 32 bytes long.", text)
        self.assertGreater(log["writes"], 0)

    def test_protected_dsk(self):
        with open(os.path.join(DISKS, "COMPILER.DSK"), "rb") as f:
            d = bytearray(f.read())
        d[0x10] = ord("P")
        p = os.path.join(self.tmp.name, "PROT.DSK")
        with open(p, "wb") as f:
            f.write(d)
        text, log = self.edit_and_write(p)
        self.assertIn("ERROR: Writing out the file", text)
        self.assertEqual(log["protected"], 1)


if __name__ == "__main__":
    unittest.main()
