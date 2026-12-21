# p-code_card99

Turning the TI-99/4A P-Code card (UCSD p-System IV.0) into a cartridge.

Status: prototype for FinalGROM99 (32K RAM and a disk needed). In
ti99-headless it boots to the p-System's command line, and the compiler on
TI's p-System disk compiles and runs programs with REAL and long integers
like the card does. On a real TI (FinalGROM99 + APEDSK99) it boots and the
Editor works.

TI's three p-System disks are in the ROM too, as read-only volumes #10
(ROMCOMP: Compiler, SYSTEM.LIBRARY), #11 (ROMEDIT: Editor, Filer) and #12
(ROMASM: Assembler, Linker): with a blank p-System disk in DSK1 (the work
disk, where everything is written) the whole p-System runs from the
cartridge. DSK1-DSK3 stay the real drives. `out/WORK.DSK` is such a
blank disk, with a USERLIB.TEXT that lets programs find the library units
(SPRITE, SOUND, SPEECH, RANDOM...) in ROM when they run; to compile one,
name the library before `USES`: `{$U #10:SYSTEM.LIBRARY} USES RANDOM;`
(or copy SYSTEM.LIBRARY to the work disk). `examples/DEMO.DSK`: three
ready-to-run programs (primes, sprites, music). The p-System also starts
without a disk, but then it cannot write anything. While it starts (about
half a minute) the screen says "U.C.S.D. p-System is starting. Please
wait...". `docs/FINDINGS.md` says how
the card works and how the cartridge is built.

```
python3 -m pcode99.build      # out/PCODEC.bin (ROM, 256K) + out/PCODEG.bin (GROM, GRAM mode)
python3 -m pcode99.build --no-disks   # the ROM without the disks (64K, 8 banks)
```

For emulators (js99er, MAME): `out/PCODE.rpk`, ROM and GROM in one file
(turn GRAM on in js99er's options). In js99er pick a real disk controller
(TI): its default one ("Generic", its own DSR) reads sectors but ignores
sector writes, so whatever the p-System writes is lost without an error.

On the FinalGROM99's SD card: `PCODEC.bin` and `PCODEG.bin`, in the same
folder (one image, ROM + GROM). The menu shows one entry, `P-SYSTEM`, from
the GROM file: picking it loads both files. The GROM file asks for GRAM
mode (byte 3 = `G`): the cartridge swaps parts of the p-System into GRAM.

`data/disks/` holds TI's p-System disks (Compiler, Editor/Filer,
Assembler/Linker), the source of the ROM volumes; tests/test_compiler.py
compiles and runs a program from them, tests/test_assembler.py assembles a
procedure (SYSTEM.ASSMBLER), links it to a Pascal program (SYSTEM.LINKER)
and runs it, tests/test_romvol.py does the same with only a work disk in
DSK1 and the rest from ROM.

The card's ROM and GROM are not in this repository: they are read from
js99er's `p-code-card.ts`, which ti99-headless carries.

## Setup

```
git clone --depth 1 https://github.com/fablug-wq/ti99-headless tools/ti99-headless
(cd tools/ti99-headless && python3 -m ti99headless setup)
python3 -m unittest discover -s tests -v
```

`TI99HEADLESS` points to another clone. ti99-headless is not changed here.
