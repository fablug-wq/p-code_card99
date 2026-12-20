# TI's UCSD p-System IV.0 disks

Disk images (90K, TI controller format) of the p-System's own disks, used
with permission:

- `COMPILER.DSK` — SYSTEM.COMPILER, SCREENOPS.CODE, COMMANDIO.CODE, SYSTEM.LIBRARY
- `EDT-FIL.DSK` — SYSTEM.FILER, SYSTEM.EDITOR, SYSTEM.PASCAL, SYSTEM.SYNTAX, MODRS232.CODE
- `ASM-LNK.DSK` — SYSTEM.ASSMBLER, SYSTEM.LINKER, 9900.OPCODES, 9900.ERRORS

tests/test_compiler.py compiles and runs a program from COMPILER.DSK.

The build puts them in the ROM too (pcode99/romvol.py): units #10-#12,
named ROMCOMP, ROMEDIT and ROMASM.
