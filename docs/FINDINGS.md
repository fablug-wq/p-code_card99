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

## Files

- `pcode99/extract.py` — ROM/GROM out of `p-code-card.ts`.
- `pcode99/dis9900.py` — TMS9900 disassembler with flow tracing and the
  address words of each instruction (for relocation).
- `harness/pcode_card.cjs` — the real card for ti99-headless.
- `harness/pcode_trace.cjs` — the same with a trace (executed addresses per
  bank, RAM PCs, GROM accesses by PC and GROM page, CRU writes).
- `tests/test_reference.py` — the real card boots to `Command: E(dit, R(un`.
