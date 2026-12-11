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


# Styles for the faces, the fight cover, the Managers page and the motion,
# injected once after the theme (app.py) so it wins ties. B&B's light kit:
# purple #4b2d9f, deep purple #2a1a5e / #1c1238, gold #ffce1f / #c99700.
# Spans set colours only on doubled classes with !important (the theme
# resets every markdown span); flex children holding a photo are flex:none.
CSS = """<style>
/* --- faces everywhere: natural-colour circles (64px or less) --- */
i.mf.mchip{ width:24px; height:24px; border:none; padding:0; background:#fff; color:#2a1a5e; font-size:9px; }
td.two .tw{ display:flex; align-items:center; gap:10px; min-width:0; } td.two .tw > div{ min-width:0; }
td.two .tw i.mf{ width:30px; height:30px; font-size:11px; }
.kx .sr-t{ display:flex; align-items:center; gap:10px; } .kx .sr-t > div{ min-width:0; }
.kx .sr-t i.mf{ width:38px; height:38px; } .kx .sr.me .sr-t i.mf{ border-color:#c99700; }
i.mf.lead{ border-color:#ffce1f !important; box-shadow:0 0 0 3px rgba(255,206,31,.38); }
i.mf.last{ border-color:#ff8fb1 !important; box-shadow:0 0 0 3px rgba(214,51,108,.16); }
.kx .sr-tag{ display:inline-block; vertical-align:2px; margin-left:8px; font-family:Inter,sans-serif; font-style:normal; font-size:9px;
  font-weight:700; letter-spacing:.12em; text-transform:uppercase; padding:2px 7px; border-radius:999px; background:#ffce1f; color:#2a1a5e;
  white-space:nowrap; }
.kx .sr-tag.meal{ background:rgba(214,51,108,.09); color:#c2255c; box-shadow:inset 0 0 0 1px rgba(214,51,108,.4); }
i.mf.mm-mf{ width:52px; height:52px; font-size:16px; }
.kx .mm.me .mm-s.a i.mf{ border-color:#ffce1f; }
@media (max-width:760px){
  i.mf.mm-mf{ width:30px; height:30px; font-size:11px; }
  .kx .mm-s{ gap:6px; padding:8px 8px; }
  /* the name + record wraps rather than clipping now a face shares the half */
  [data-testid="stMarkdownContainer"] .kx .mm-s span{ white-space:normal; line-height:1.3; }
  .kx .mm-s em.mrec{ white-space:nowrap; font-style:normal; }
  .kx .sr-t i.mf{ width:30px; height:30px; } .kx .sr-t{ gap:7px; }
  .kx .sr-tag{ margin-left:0; margin-top:2px; vertical-align:0; }
}
</style>"""
