"""The p-System's disks in ROM (pcode99/romvol.py): with only a blank work
disk in DSK1, the Filer, the Editor, the Compiler, the Assembler and the
Linker all come from the ROM volumes #10 (ROMCOMP), #11 (ROMEDIT) and #12
(ROMASM); what they write goes to DSK1 (#4), and a write to a ROM volume
is refused (write protect).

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

from pcode99 import build, romvol, ucsd
from test_compiler import DISKS, EXPECTED, GRAM, PROGRAM
from test_assembler import ASM, PAS

USES = """\
PROGRAM U;
{$U #10:SYSTEM.LIBRARY} USES RANDOM;
VAR I: INTEGER;
BEGIN
  SET_RND(1.0, 2.0);
  I := RND_INT(10);
  IF (I >= 0) AND (I <= 10) THEN WRITELN('RND OK')
END.
"""

HAVE_DISKS = all(os.path.exists(os.path.join(DISKS, n)) for n in romvol.DISKS)


def rows(m):
    return [r.rstrip() for r in m.screen_text() if r.strip()]


class Volumes(unittest.TestCase):

    @unittest.skipUnless(HAVE_DISKS, "no p-System disks in %s" % DISKS)
    def test_volumes_in_banks(self):
        vols = romvol.volumes(DISKS)
        self.assertEqual([len(v) // romvol.SECTOR for v in vols], [318, 216, 186])
        lo = romvol.low(6, [len(v) // romvol.SECTOR for v in vols])
        # first banks 6, 16, 23; 29 banks in all: a 256K ROM
        self.assertEqual(lo[romvol.VTAB], [0x600C, 318, 0x6020, 216, 0x602E, 186])
        self.assertEqual(len(romvol.banks(vols)), 23)

    def test_routine_fits(self):
        self.assertLessEqual(romvol.ROMPC + 2 * len(romvol.routine()), romvol.ROMWS)


@unittest.skipUnless(AVAILABLE, "ti99-headless not set up (see README)")
@unittest.skipUnless(HAVE_DISKS, "no p-System disks in %s" % DISKS)
class ROMVolumes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        build.main(["--out", cls.tmp.name])
        with open(os.path.join(cls.tmp.name, "WORK.DSK"), "rb") as f:
            cls.work = f.read()                     # blank, with USERLIB.TEXT

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def machine(self, work):
        out = self.tmp.name
        m = Machine(os.path.join(out, "PCODE8.bin"), grom=os.path.join(out, "PCODEG.bin"),
                    dsk={1: work}, cards=[GRAM])
        m.menu(2)
        m.wait_text("Command", max_frames=6000)
        return m

    def step(self, m, keys, frames=900, until=None):
        m.type(keys)
        m.frames(frames)
        for _ in range(40):
            text = rows(m)
            if until is None or any(until in r for r in text):
                break
            m.frames(300)
        return text

    def test_filer_lists_rom_volumes(self):
        with self.machine(self.work) as m:
            self.step(m, "F", 1200)
            text = self.step(m, "V", until="Prefix")
            for line in ("4 # WORK:", "10 # ROMCOMP:", "11 # ROMEDIT:", "12 # ROMASM:"):
                self.assertTrue(any(r.strip() == line for r in text), text)
            self.assertIn("Root vol is - WORK:", text)
            self.step(m, "L", 300)
            text = self.step(m, "#12\r", until="files")
            self.assertTrue(any(r.startswith("SYSTEM.LINKER") for r in text), text)
            self.assertIn("4/4 files, 87 unused, 87 in largest", text)

    def test_editor_writes_to_dsk1_not_to_rom(self):
        with self.machine(self.work) as m:
            self.step(m, "E", 600)
            self.step(m, "\r", 600)
            m.type("I"); m.frames(200); m.type("PROGRAM X;\rBEGIN\rEND.\r"); m.frames(100)
            m.press("CTRL", "C"); m.frames(200)
            m.type("Q"); m.frames(300); m.type("W"); m.frames(300)
            text = self.step(m, "#11:X\r", 1200, until="ERROR")
            self.assertTrue(any("ERROR: Writing out the file" in r for r in text), text)
            m.type(" "); m.frames(300)                 # back in the Editor
            m.type("Q"); m.frames(300); m.type("W"); m.frames(300)
            text = self.step(m, "#4:X\r", 1200, until="bytes long")
            self.assertIn("Your file is 32 bytes long.", text)
            disk = m.disk_image(1)
        self.assertIn(b"\x06X.TEXT", disk[1024:3072])

    def test_compile_and_run(self):
        work = ucsd.add_text(self.work, "T.TEXT", PROGRAM)
        with self.machine(work) as m:
            self.step(m, "C", 600)
            self.step(m, "#4:T\r", 300)
            text = self.step(m, "#4:T\r", until="Command")
            self.assertIn("19     lines compiled", text, "\n".join(text))
            m.type("R")
            for _ in range(20):
                m.frames(300)
                text = rows(m)
                if text and text[-1] == EXPECTED[-1]:
                    break
            self.assertEqual(text[-len(EXPECTED):], EXPECTED, "\n".join(text))

    def test_assemble_link_run(self):
        work = ucsd.add_text(ucsd.add_text(self.work, "T.TEXT", PAS), "N.TEXT", ASM)
        with self.machine(work) as m:
            for k in ("A", "#4:N\r", "#4:N\r"):
                self.step(m, k)
            text = self.step(m, "\r", until="on this assembly")
            self.assertTrue(any("on this assembly" in r for r in text), text)
            for k in ("C", "#4:T\r"):
                self.step(m, k)
            text = self.step(m, "#4:T\r", until="lines compiled")
            self.assertIn("7      lines compiled", text)
            for k in ("L", "#4:T\r", "#4:N\r", "\r", "\r"):
                self.step(m, k)
            text = self.step(m, "#4:TL.CODE\r", until="Copying proc")
            self.assertIn("   Copying proc SET42", text)
            self.step(m, "X")
            text = self.step(m, "#4:TL\r", until="I=")
            self.assertEqual(text[-1], "I=42", text)

    def test_uses_a_library_unit(self):
        # the compiler finds RANDOM through $U, the run through USERLIB.TEXT
        work = ucsd.add_text(self.work, "U.TEXT", USES)
        with self.machine(work) as m:
            self.step(m, "C", 600)
            self.step(m, "#4:U\r", 300)
            text = self.step(m, "#4:U\r", until="Command")
            self.assertIn("Using RANDOM", text)
            self.assertTrue(any("lines compiled" in r for r in text), text)
            text = self.step(m, "R", 1200, until="RND")
            self.assertEqual(text[-1], "RND OK", text)

    def test_printer_and_tape(self):
        # no RS232 card: the printer is not on line; the cassette driver
        # (back in bank 1) asks for the tape. Further on, js99er's 9901
        # timer never answers the driver's wait (the real card stops at
        # the same place, >5D30).
        work = ucsd.add_text(self.work, "T.TEXT", "BEGIN\nEND.\n")
        with self.machine(work) as m:
            self.step(m, "F", 1200)
            for k in ("T", "#4:T.TEXT\r"):
                self.step(m, k, 300)
            text = self.step(m, "PRINTER:\r", 600, until="Put in")
            self.assertIn("Put in PRINTER:", text)
            self.step(m, " ", 600)
            for k in ("T", "#4:T.TEXT\r"):
                self.step(m, k, 300)
            text = self.step(m, "TAPE:\r", 600, until="PRESS A KEY")
            self.assertIn("* REWIND TAPE -> PRESS A KEY *", text)
            text = self.step(m, " ", 600, until="RECORD")
            self.assertIn("*SET TO RECORD-> PRESS A KEY *", text)


if __name__ == "__main__":
    unittest.main()
