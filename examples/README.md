# Example programs

`DEMO.DSK` is a p-System disk (volume DEMO:) with these three programs,
source (`.TEXT`) and compiled (`.CODE`), and the USERLIB.TEXT of
`out/WORK.DSK` (pcode99/romvol.py), for the cartridge with the disks in
ROM. Put it in DSK1 and run one with X(ecute, e.g. `X` `GRAFICA`.

- `primi.pas` (PRIMI): the primes up to 2000, sieve of Eratosthenes.
- `grafica.pas` (GRAFICA): ten sprites moving on their own in graphics
  mode (units SUPPORT and SPRITE of SYSTEM.LIBRARY); a key ends it.
- `musica.pas` (MUSICA): Frere Jacques as a round on two voices (unit
  SOUND); a key ends it.

The programs that use library units name the library for the compiler:
`{$U #10:SYSTEM.LIBRARY}` before `USES`. The disk was made in
ti99-headless: the sources added with pcode99/ucsd.py, compiled with the
cartridge's compiler (from ROM), each run with X(ecute.
