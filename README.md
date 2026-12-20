# p-code_card99

Turning the TI-99/4A P-Code card (UCSD p-System IV.0) into a cartridge.

Status: prototype for FinalGROM99 (32K RAM and a disk needed). In
ti99-headless it boots to the p-System's command line, and the compiler on
TI's p-System disk compiles and runs programs with REAL and long integers
like the card does. Not tested on a real TI yet. `docs/FINDINGS.md` says how
the card works and how the cartridge is built.

```
python3 -m pcode99.build      # out/PCODEC.bin (ROM, 8 banks) + out/PCODEG.bin (GROM, GRAM mode)
```

For emulators (js99er, MAME): `out/PCODE.rpk`, ROM and GROM in one file
(turn GRAM on in js99er's options).

On the FinalGROM99's SD card: `PCODEC.bin` and `PCODEG.bin`, in the same
folder (one image, ROM + GROM). The menu shows one entry, `P-SYSTEM`, from
the GROM file: picking it loads both files. The GROM file asks for GRAM
mode (byte 3 = `G`): the cartridge swaps parts of the p-System into GRAM.

`data/disks/` holds TI's p-System disks (Compiler, Editor/Filer,
Assembler/Linker); tests/test_compiler.py compiles and runs a program from
them, tests/test_assembler.py assembles a procedure (SYSTEM.ASSMBLER),
links it to a Pascal program (SYSTEM.LINKER) and runs it.

The card's ROM and GROM are not in this repository: they are read from
js99er's `p-code-card.ts`, which ti99-headless carries.

## Setup

```
git clone --depth 1 https://github.com/fablug-wq/ti99-headless tools/ti99-headless
(cd tools/ti99-headless && python3 -m ti99headless setup)
python3 -m unittest discover -s tests -v
```

`TI99HEADLESS` points to another clone. ti99-headless is not changed here.
