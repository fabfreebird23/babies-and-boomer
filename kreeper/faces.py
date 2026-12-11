"""Manager photos: which file a face is drawn from, decided by how big it is
drawn. The one rule for every page:

  * up to NATURAL_MAX px (a circle on a row, a chip, a Live card) the
    natural-colour photo, assets/managers/<owner>.webp (or .jpg);
  * anything bigger gets a printed treatment baked by
    scripts/manager_photos.py - two inks and a halftone dot screen - because
    today's sources are ~55px crops and look blurry blown up, but read as a
    screen-printed poster once printed. LOOKS lists the treatments.

A real photo dropped into assets/managers/ (then `scripts/manager_photos.py
--retone`) is picked up with no code change.
"""
from __future__ import annotations

import base64
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "assets" / "managers"
NATURAL_MAX = 64
# g: gold on deep purple ("you"), p: lilac on deep purple ("them"),
# k: ink on paper (neutral)
LOOKS = ("g", "p", "k")
_MIME = {"webp": "image/webp", "jpg": "image/jpeg", "png": "image/png"}


def path(owner, look: str = "") -> Path | None:
    """The file for a manager's natural photo (look="") or a treatment."""
    if not owner:
        return None
    stem = f"{owner}_{look}" if look else str(owner)
    for ext in ("webp", "jpg", "png") if not look else ("webp",):
        f = DIR / f"{stem}.{ext}"
        if f.exists():
            return f
    return None


def look_for(px: float, look: str = "k") -> str:
    """"" (natural colour) for a face drawn at most NATURAL_MAX px across,
    else the treatment `look`."""
    if look and look not in LOOKS:
        raise ValueError(f"unknown look {look!r}; LOOKS = {LOOKS}")
    return "" if px <= NATURAL_MAX else (look or "k")


def data_uri(owner, look: str = "") -> str | None:
    f = path(owner, look)
    if f is None:
        return None
    return f"data:{_MIME[f.suffix[1:]]};base64," + base64.b64encode(f.read_bytes()).decode()


def uri(owner, px: float, look: str = "k") -> str | None:
    """The face for `owner` drawn `px` across: natural colour when small,
    the printed `look` when big. None when there is no such file (the caller
    shows initials, or its own fallback)."""
    return data_uri(owner, look_for(px, look))
