# P-Code card → cartridge: what the analysis found

Source: js99er's `p-code-card.ts` (the copy in ti99-headless,
`ti99headless/js99er/src/app/emulator/classes/p-code-card.ts`), run in
ti99-headless as an external card (`harness/pcode_card.cjs`), traced with
`harness/pcode_trace.cjs` over a boot to the p-System command line.

## The card

- **ROM, 12K real** (16K in js99er: two 8K banks at >4000->5FFF whose first
  4K are identical). Bank bit: CRU >1F80. Card on/off: CRU >1F00 bit 0.
  DSR header: power-up list only (>4010 → >4038), so the card takes over at
  power-up. The ROM is full: 20 free bytes at the end of bank 0, 46 in bank 1.
- **GROM, 8 × 6K = 48K**, on the card's own port: >5BFC read data, >5FFE
  write address. Same offsets as the console port (>9800 / >9C02 = base +
  >402), which helps.

## How the p-System uses it (from the trace)

- **p-code runs in place from GROMs 0-5.** The PME's inner loop is in the
  scratchpad (>8300->8346) and fetches with `MOVB *R13,Rx`: R13 of the PME
  workspace (>8380) holds the GROM read port (>5BFC); addresses are written
  with `MOVB Rx,@>0402(R13)` (ROM >4142->4164, >4180->41B4, and 6 more sites).
  So the p-code must sit in real GROMs, not in ROM banks.
- **GROM 7 >E800->F7FF holds 9900 code** that power-up copies to low memory
  (GROM >EF00 → RAM >2C84, i.e. RAM = GROM − >C27C): the BIOS parts, the DSR
  scan of other cards (>337E), and the bank switch routines:
  `>352C` (bank 1: `LI R12,>1F80 / SBO 0`) and `>353C` (bank 0: `SBZ 0`).
  This RAM code calls the card ROM by absolute address (`BLWP @>478E`,
  `B @>4142`, `B @>5F5E`, ...).
- At RAM >2CFC there is a table of GROM ports: `>5BFC, >9800, >9804, >9808,
  ...` — the p-System already knows several GROM bases.
- The only literal GROM port constants: `LI R4,>5FFE` at ROM >4048 (power-up)
  and `>5BFC` at GROM >EF7A (the table above). Everything else goes through
  R13 or R4/R10.
- Low memory >3906->3FFF is all zero after boot (the p-System reserves low
  memory up to >390C); whether it stays free is not known yet.

## What a cartridge needs

1. **Relocate the ROM code from >4000 to >6000** (two 8K banks, write-to-ROM
   banking >6000/>6002), in the ROM *and* in the GROM 7 code copied to RAM.
   Not every word in >4000->5FFF is an address (e.g. `LI R3,>4000` at RAM
   >3388 scans other cards' DSRs and must stay). `pcode99/dis9900.py` traces
   the code (seeded with the executed addresses from the trace): bank 0
   ~6.1K of code found, bank 1 ~4.0K, no overlaps.
2. **Bank switch**: the two RAM routines become `CLR @>6002 / RT` and
   `CLR @>6000 / RT` (they fit). Card on/off (CRU >1F00) can stay: nothing
   answers there.
3. **GROM port**: >5BFC → >9800 in the table, >5FFE → >9C02 at >4048.
4. **GROM space — the blocker.** The console GROMs 0-2 answer on every GROM
   base, so a cartridge has only GROMs 3-7 (40K with 8K GROMs) per base. The
   card needs 48K, and p-code GROMs 0-2 must move to other addresses:
   - *Two bases* (>9800 + >9804): base 0 slots 3-7 = p-code GROMs 3-7 at the
     same addresses; base 1 slots 3-5 = p-code GROMs 0-2 at +>6000. Every
     address write must then pick R13 (>9800/>9804) and add >6000 below
     >6000: ~8 sites, but the ROM has no free space, so the helper must live
     in RAM (>3906->3FFF?) or space must be won back. js99er supports
     several GROM bases in a cartridge (`.rpk`); FinalGROM99 does not
     (it answers all bases with the same 40K).
   - *One base (FinalGROM99)*: 48K does not fit in 40K; GROM 7 (boot code)
     could come from ROM, but GROMs 0-6 are still 42K, and the p-System's
     block → GROM address mapping would have to change.

## The FinalGROM99 cartridge

`python3 -m pcode99.build` writes `out/PCODEC.bin` (64K ROM, 8 banks; the
same file as `PCODE8.bin` for ti99-headless) and `out/PCODEG.bin` (40K GROM
>6000->FFFF, GRAM mode). The whole OS: volume is there, REALOPS and LONGOPS
included: it boots to `Command: E(dit, R(un` like the card
(tests/test_cartridge.py), and the p-System's own compiler, from its disk,
compiles and runs a program with REAL, INTEGER[20] and strings with the
same output as the card (tests/test_compiler.py).

- **The gaps cannot be closed in the p-code.** Segment offsets (procedure
  dictionary, constant pool) count the 6K gaps, and so do the long jumps
  inside procedures that run across a gap (`UJPL +>0803` before the gap).
  Moving the code would mean rewriting p-code.
- **Virtual GROM addresses.** The p-System keeps the card's addresses
  (block table, mask >17FE / step >0802, base 0). The ROM translates every
  address it writes to the GROM port: `physical = v + TAB[v >> 12]`, 16
  words in RAM (>3E20). The sites (card addresses): >4158 (IC, R8), >4190
  (word read, R1), >4F70 and >50B2 (R4, port in R1: through bank 3), bank 1
  >584A, >5864, >597E, >5998, >59B4 (block reads and the block table, R6).
  R2 is the scratch register, saved in RAM >3536 (freed in the bank switch
  routines; the p-System never takes a real interrupt, it polls).
- **8K wrap.** A GROM's address counter wraps inside its 8K chip, so what
  is read in sequence must not cross a cartridge chip boundary. `layout.py`
  cuts the virtual space into 4K granules (A = >x000->x0FFF, B = >x1000->
  >x17FD of a card GROM), moves the segments that do not cross a gap so
  that none crosses >x1000, keeps the ones that do cross one at their
  offset in the GROM (seven), and packs the granules ("pieces": the two of a card
  GROM stay together when something runs across >x1000) into the five 8K
  chips. Blocks are read one at a time from their table entry, so they can
  move. GROM >6000->602F is the cartridge's own GPL header (see *Menu
  entry*); its byte 3 is `G` (GRAM mode). The p-System's volume header
  moves (it reads byte 3 too).
- **Swapping (the pager).** The volume is 48K (36.5K without REALOPS and
  LONGOPS). Two 6K pieces take turns in one place of the GROM (the "slot"):
  card GROM 1 (the end of INITIALI, the start of GETCMD: the command line)
  and card GROM 6 (the end of REALOPS, the start of LONGOPS); the other
  parts of REALOPS and LONGOPS stay in the GROM. Both pieces are also in ROM
  (banks 4 and 5). TAB is 0 for the granules of the piece that is out: each
  translation tests for it (`JEQ`) and then calls the pager (`BLWP @>3E00`,
  `DATA 2*v`), which takes the other piece out of TAB, copies the piece from
  its ROM bank into the slot through the GROM write port (FinalGROM99's
  GRAM), puts it into TAB and returns to the bank it was called from (a
  signature word tells banks 0, 1 and 3 apart); the translation then runs
  again. The pager and TAB live in the low memory that the p-System leaves
  free (>390C->3FFF; >3E00->3FFF used), copied there at boot. A compile and
  run of the test program swaps 4 times.
- **ROM space**: the card's power-up/boot code (>6038->6093 common) holds
  two glue routines; bank 3 holds the bank 0 glue (entered and left at the
  same address with a different instruction in each bank); bank 1 is full,
  so its glue (five block-read translations) is in low memory (>3A80,
  copied at boot: RAM code runs in any bank).
- **Cassette** (unit #31 TAPE, bank 1 >5B22->5F5B): the card's driver,
  moved like the rest. Nothing ran it in the trace, and it reaches its
  routines through registers and passes its prompts' addresses inline, so
  its words were reviewed one by one (reloc.CASSETTE_CODE: every word in
  >4000->5FFF up to >5F05 is an address; the prompts' text after it is
  not). In js99er the Filer's Transfer to TAPE: shows the driver's
  prompts (REWIND, SET TO RECORD); after the key the driver waits on the
  TMS9901 timer (>5D30, TB 15) and js99er never answers it: the real card
  stops at the same address. Recording and playing a tape is left to a
  real TI.
- **Printer and RS232** (#6-#8): no RS232 card in ti99-headless; a
  Transfer to PRINTER: answers "Put in PRINTER:" as on the real card.
- **Library units** (SYSTEM.LIBRARY: MISC, SUPPORT, SPRITE, SOUND, BEEP,
  SPEECH, RANDOM): the compiler looks for them in *SYSTEM.LIBRARY (the
  root volume: the work disk) unless the program names the library,
  `{$U #10:SYSTEM.LIBRARY}` before `USES`; a run finds them through the
  root's USERLIB.TEXT, a list of library files (`#10:SYSTEM.LIBRARY`).
  The build writes out/WORK.DSK, a blank work disk with that USERLIB.TEXT
  (romvol.work_disk). Copying SYSTEM.LIBRARY to the work disk does both.
- **Relocation**: what the trace (data/exec.json: boot, Filer, Editor, a
  compile and a run with REAL, long integers and strings on the real card)
  runs is traced; the immediates that are ROM addresses are listed by hand
  (reloc.MOVE_IMM, e.g. return addresses in `LI R11,...`, `AI R1,>5146`
  for an `X *R1` table). Words of code the trace does not reach are moved
  when they look like ROM addresses. Missing one shows as a jump into
  >4000->5FFF (`harness/pchist.cjs`, `range` and `rangewp`).
- **Menu entry: in the GROM, not in the ROM.** FinalGROM99's SD loader
  (`avr/loader.c`) lists each .BIN file by its own header, and loads the G
  file only when the selected entry comes from a G file (`loadImage`:
  `*q == 'G'`, then the C file with the same name); the GRAM mode is byte 3
  of that same file. An entry in the ROM header loads the ROM alone: the
  p-System then reads no GROM and the screen stays blue (what the first
  build did on a real TI). So the GROM has the GPL header and the one
  program, "P-SYSTEM", whose GPL (>6020) is `CLR @>6000` (bank 0, also
  after a reset from another bank), `DST >7FFA,@>8300`, `XML >F0` (BL to
  the address in >8300); the ROM header has no program list
  (tests/test_cartridge.py models the loader's choice).
- **Boot**: menu "P-SYSTEM" → GROM >6020 → bank 0 >7FFA `CLR @>6004` → bank 2 >7FFE
  `JMP >7F10`: copies the low-memory code from a stream in bank 2 (the
  pager and TAB too), then the card's init at >2004 (its second copy at
  >2008 becomes `CLR @>6000`).
- **FinalGROM99 vs js99er, checked in the CPLD (`vhdl/src/basic.vhdl`):**
  a GRAM write goes to the address just set, then the address increments
  (like js99er); the GROM address wraps inside the 8K chip (like js99er);
  any write to >6000->7FFF selects bank (A7-A14) & mask (like js99er's
  write-to-ROM banking); the cartridge answers every GROM base (like
  js99er with one GROM base).
- **APEDSK99** (32K + disk on an Arduino) maps its DSR RAM at >4000 whatever
  the CRU base. The p-System's two CRU scans (interrupt list at >2060, DSR
  names at >337E) take that: it boots with an always-on DSR
  (harness/dsr_always.cjs, a test) and writes nothing to >4000->5FFF
  (harness/dsrwrites.cjs). `harness/apedsk99.cjs` is APEDSK99 itself: its
  DSR (APEDSK99.DSR, not in this repository) and the Arduino's FD1771 side
  ported from APEDSK99_012s; tests/test_apedsk99.py boots from it and writes
  a file with the Editor. On a DSK with APEDSK99's protect tab (VIB byte >10
  = 'P', `CALL PDSK`) the Editor says "ERROR: Writing out the file"
  (`CALL UDSK(n)` in TI BASIC takes the tab off).
- **Assembler and Linker** (ASM-LNK.DSK) run on the cartridge: a `.PROC`
  with a VAR parameter (its address on the p-machine stack, `*R10+`; return
  `B *R11`) linked to a Pascal program that declares it EXTERNAL
  (tests/test_assembler.py).
- **Real TI** (FinalGROM99 + APEDSK99): boots to the command line, the
  Editor works.
- **The disks in ROM** (`pcode99/romvol.py`). FinalGROM99 has 1 MB of SRAM,
  128 banks of 8K; the GROM takes banks 123-127 and 120-122 are reserved, so
  a ROM can have up to 120 banks (`vhdl/src/basic.vhdl`); the loader takes
  files up to 1 MB and masks the bank number with a power of 2
  (`avr/loader.c`). The three disks' used sectors (318, 216, 186: up to the
  end of the last file) take banks 6-28: a 256K ROM.
  The BIOS reads and writes a disk unit one 256-byte sector at a time
  through the controller's DSR (sector I/O: drive >834C, read >834D, VDP
  buffer >834E, sector >8350, error back in >8350), always with
  `BLWP @>33F6` from bank 1 (card >56B0 init, >58A2 transfer); the data then
  goes from the VDP buffer (>3F00) to where the p-System wants it (CPU RAM,
  VDP or GRAM). Both calls go to a RAM routine (>3D00->3DDF, copied at
  boot): drives 4-6 copy the sector from ROM into the VDP buffer, or answer
  a write with >34 (ioresult 16, write protect); other drives call >33F6.
  Units #10-#12 (drives 4-6) have no driver on the card (RAM >2C20 + 2 *
  unit is 0, so the p-System never initializes them): they get the disk
  units' record (>2C70). Units #15-#30 are GROM volumes (one per GROM
  base) and the PME runs code in place from them (ROM >4F50: port table
  >2CFA), so they are no place for ROM volumes. The p-System finds its
  SYSTEM.* files on any on-line unit (tried with SYSTEM.EDITOR on #9 and
  on #11). The ROM volumes are renamed (ROMCOMP, ROMEDIT, ROMASM): with
  two volumes of the same name the root volume COMPILR: was the one in ROM
  and the Assembler could not write. A whole session (compile, run,
  assemble, link, Filer) writes nothing to >390C->3DFF but the routine's
  workspace (harness/memuse.cjs). The routine is installed with
  `--no-disks` too, with no volumes (every call goes to the DSR).
- **Start-up message** (`pcode99/banner.py`). After the menu the screen
  stays empty for about 30 seconds (in js99er): the p-System initializes
  itself in p-code before it loads its character set and says "Welcome".
  It sets text mode (names >0800, patterns >0000) and clears the screen
  before its first sector read (DSK1's init comes before the last clear),
  so the first read through the ROM disk routine writes the patterns of
  the message's characters (the p-System's own: card GROM >E3C2 + 8 * c)
  and two lines; the p-System clears them some seconds before "Welcome".

## Files

- `pcode99/extract.py` — ROM/GROM out of `p-code-card.ts`.
- `pcode99/dis9900.py` — TMS9900 disassembler with flow tracing and the
  address words of each instruction (for relocation).
- `harness/pcode_card.cjs` — the real card for ti99-headless.
- `harness/pcode_trace.cjs` — the same with a trace (executed addresses per
  bank, RAM PCs, GROM accesses by PC and GROM page, CRU writes).
- `tests/test_reference.py` — the real card boots to `Command: E(dit, R(un`.
- `pcode99/reloc.py`, `pcode99/bootcode.py`, `pcode99/volume.py`,
  `pcode99/layout.py`, `pcode99/build.py` — the cartridge build.
- `tests/test_cartridge.py` — the layout's invariants; the cartridge boots.
- `tests/test_compiler.py`, `pcode99/ucsd.py` — compile and run a program
  from the p-System's disks (`data/disks/`).
- `pcode99/banner.py` — the start-up message.
- `pcode99/romvol.py`, `tests/test_romvol.py` — the disks in ROM: Filer,
  Editor, Compiler, Assembler and Linker from ROM with a blank work disk.
- `harness/gram.cjs` — turns on js99er's GRAM (FinalGROM99's GRAM mode).
- `harness/gromlog.cjs`, `harness/gromall.cjs`, `harness/pchist.cjs`,
  `harness/cartwatch.cjs`, `harness/memuse.cjs` — debugging: GROM
  addresses set, PC history before an address, writes to the cartridge
  space (bank switches), the RAM words used.
