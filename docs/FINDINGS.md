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

## The FinalGROM99 cartridge (branch `finalgrom99`)

`python3 -m pcode99.build` writes `out/PCODE8.bin` (32K ROM, 4 banks) and
`out/PCODEG.bin` (40K GROM >6000->FFFF). It boots to `Command: E(dit, R(un`
like the card (tests/test_cartridge.py), without REALOPS and LONGOPS.

- **The gaps cannot be closed in the p-code.** Segment offsets (procedure
  dictionary, constant pool) count the 6K gaps, and so do the long jumps
  inside procedures that run across a gap (`UJPL +>0803` before the gap).
  Moving the code would mean rewriting p-code.
- **Virtual GROM addresses.** The p-System keeps the card's addresses
  (block table, mask >17FE / step >0802, base 0). The ROM translates every
  address it writes to the GROM port: `physical = v + TAB[v >> 12]`, 16
  words at >6038. The sites (card addresses): >4158 (IC, R8), >4190 (word
  read, R1), >4F70 and >50B2 (R4, port in R1: through bank 3), bank 1
  >584A, >5864, >597E, >5998, >59B4 (block reads and the block table, R6).
  R2 is the scratch register, saved in RAM >3532 (freed in the bank switch
  routines; the p-System never takes a real interrupt, it polls).
- **8K wrap.** A GROM's address counter wraps inside its 8K chip, so what
  is read in sequence must not cross a cartridge chip boundary. `layout.py`
  cuts the virtual space into 4K granules (A = >x000->x0FFF, B = >x1000->
  >x17FD of a card GROM), moves the segments that do not cross a gap so
  that none crosses >x1000, keeps the seven that do cross one at their
  offset in the GROM (GETCMD, FILEOPS: their GROM stays whole), and packs
  the granules into the five 8K chips. Blocks are read one at a time from
  their table entry, so they can move.
- **ROM space**: the card's power-up/boot code (>6038->6093 common) holds
  TAB and two glue routines; the cassette driver (bank 1 >5BC8->5F5C) is
  replaced by "volume not on line" and holds the bank 1 glue; bank 3 holds
  the bank 0 glue (entered and left at the same address with a different
  instruction in each bank).
- **Boot**: menu "P-SYSTEM" → bank 0 >7FFA `CLR @>6004` → bank 2 >7FFE
  `JMP >7F10`: copies the low-memory code from a stream in bank 2, then the
  card's init at >2004 (its second copy at >2008 becomes `CLR @>6000`).
- **Size**: without REALOPS and LONGOPS the volume is 36.5K of 40K.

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
- `harness/gromlog.cjs`, `harness/pchist.cjs`, `harness/cartwatch.cjs` —
  debugging: GROM addresses set, PC history before an address, writes to
  the cartridge space (bank switches).
