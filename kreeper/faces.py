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

/* --- the fight-poster cover (app._hero_html): each print is a square the
   full height of its band at the outer edge, sized by height so a wide screen
   never zooms into a slice of a face; theirs is mirrored so the two face
   each other; both fade out before the score; VS on the seam --- */
.kx .xb-s.fight{ position:relative; }
.kx .xb-s .xb-ph.xb-mg{ position:absolute; top:0; bottom:0; height:100%; width:auto; max-width:62%; aspect-ratio:1 / 1; margin:0;
  object-fit:cover !important; object-position:center 30% !important; filter:none; mix-blend-mode:normal; opacity:1; z-index:0;
  -webkit-mask-image:linear-gradient(to right,#000 64%,transparent 100%); mask-image:linear-gradient(to right,#000 64%,transparent 100%); }
.kx .xb-s.me .xb-ph.xb-mg{ left:0; }
.kx .xb-s.op .xb-ph.xb-mg{ right:0; left:auto; transform:scaleX(-1); opacity:.95; }
.kx .xb-s.fight .xb-t{ position:relative; z-index:1; }
.kx .xb-s.me.fight .xb-t{ text-align:right; }
.kx .xb-s.fight .xb-t b{ text-shadow:0 2px 14px rgba(20,10,46,.55); }
[data-testid="stMarkdownContainer"] .kx span.xb-vs.xb-vs{ display:inline-block; font-family:'Oswald',sans-serif; font-weight:700; font-style:italic;
  font-size:20px; line-height:1; letter-spacing:.02em; color:#2a1a5e !important; background:#ffce1f; padding:4px 11px; border-radius:4px;
  transform:skewX(-10deg); margin-bottom:8px; box-shadow:0 6px 18px rgba(10,5,30,.45); }
@media (max-width:1100px){
  .kx .xb-s.fight .xb-ph.xb-mg{ bottom:0; height:100%; }
  .kx .xb-s.me.fight .xb-ph.xb-mg{ left:0; } .kx .xb-s.op.fight .xb-ph.xb-mg{ right:0; opacity:.95; }
}
@media (max-width:760px){
  /* a phone half is ~180px: the faces bleed in from the outer edges across
     only the top of each half and fade out downward; the name, score and odds
     sit below, so no text lands on a face; VS on the seam between them */
  .kx.xb.fight{ position:relative; grid-template-columns:minmax(0,1fr) minmax(0,1fr); }
  .kx .xb-s.fight{ min-height:196px; align-items:flex-end; padding:0 12px 10px; }
  .kx .xb-s.fight .xb-ph.xb-mg{ top:0; bottom:auto; height:118px; max-width:none; opacity:1;
    -webkit-mask-image:linear-gradient(to top,transparent 0,#000 38%); mask-image:linear-gradient(to top,transparent 0,#000 38%); }
  .kx .xb-s.op.fight .xb-ph.xb-mg{ opacity:.95; }
  .kx .xb-s.me.fight{ padding-right:22px; } .kx .xb-s.op.fight{ padding-left:22px; }
  .kx .xb-s.fight .xb-t{ text-align:left; } .kx .xb-s.me.fight .xb-t{ text-align:right; }
  [data-testid="stMarkdownContainer"] .kx.xb.fight .xb-t span{ white-space:normal; font-size:9.5px; letter-spacing:.1em; line-height:1.35; }
  .kx.xb.fight .xb-t b{ font-size:40px; }
  .kx.xb.fight .xb-t i{ white-space:normal; line-height:1.35; }
  [data-testid="stMarkdownContainer"] .kx.xb.fight span.xb-vs.xb-vs{ position:absolute; left:50%; top:59px; translate:-50% -50%; z-index:3;
    font-size:15px; margin:0; }
}

/* --- Game of the Week cover in print: same poster, both from the outer
   edges on the purple halves (app._gotw_cover; the ringed-circle band
   stays as the fallback when a print is missing) --- */
.kx .gw-s.fight{ position:relative; overflow:hidden; }
.kx .gw-s.fight .gw-ph{ position:absolute; top:0; bottom:0; height:100%; width:auto; max-width:58%; aspect-ratio:1 / 1; z-index:0;
  object-fit:cover !important; object-position:center 30% !important;
  -webkit-mask-image:linear-gradient(to right,#000 64%,transparent 100%); mask-image:linear-gradient(to right,#000 64%,transparent 100%); }
.kx .gw-s.l.fight .gw-ph{ left:0; } .kx .gw-s.r.fight .gw-ph{ right:0; transform:scaleX(-1); }
.kx .gw-s.fight .gw-t{ position:relative; z-index:1; }
.kx .gw-s.fight .gw-t b{ text-shadow:0 2px 14px rgba(20,10,46,.55); }
@media (max-width:760px){
  .kx .gw-s.fight{ min-height:196px; justify-content:flex-end; }
  .kx .gw-s.fight .gw-t{ flex:none; padding-top:0; }
  .kx .gw-s.fight .gw-ph{ bottom:auto; height:118px; max-width:none;
    -webkit-mask-image:linear-gradient(to top,transparent 0,#000 38%); mask-image:linear-gradient(to top,transparent 0,#000 38%); }
}
</style>"""
