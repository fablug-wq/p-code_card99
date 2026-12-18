"""Where things are: the ti99-headless clone and js99er's P-Code card source."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADLESS = os.environ.get("TI99HEADLESS", os.path.join(ROOT, "tools", "ti99-headless"))


def pcode_ts():
    """js99er's p-code-card.ts in the copy ti99-headless carries."""
    base = os.path.join(HEADLESS, "ti99headless", "js99er", "src", "app", "emulator")
    for sub in ("classes", "devices"):
        p = os.path.join(base, sub, "p-code-card.ts")
        if os.path.exists(p):
            return p
    raise FileNotFoundError("p-code-card.ts not found under " + base)
