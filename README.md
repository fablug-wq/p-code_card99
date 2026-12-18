# p-code_card99

Turning the TI-99/4A P-Code card (UCSD p-System IV.0) into a cartridge.

Status: analysis. `docs/FINDINGS.md` says how the card works, what a
cartridge needs and what blocks it (48K of GROM, of which a cartridge can
use 40K per GROM base).

The card's ROM and GROM are not in this repository: they are read from
js99er's `p-code-card.ts`, which ti99-headless carries.

## Setup

```
git clone --depth 1 https://github.com/fablug-wq/ti99-headless tools/ti99-headless
(cd tools/ti99-headless && python3 -m ti99headless setup)
python3 -m unittest discover -s tests -v
```

`TI99HEADLESS` points to another clone. ti99-headless is not changed here.
