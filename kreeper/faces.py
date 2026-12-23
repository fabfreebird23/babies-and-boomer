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


# Styles for the faces, the two printed covers and the Managers page, injected
# once after the theme (app.py) so they win ties. Colours come from the
# theme's tokens. Spans set colours only on doubled classes with !important
# (the theme resets every markdown span).
CSS = """<style>
/* --- faces everywhere: natural-colour circles (64px or less) --- */
td.two .tw{ display:flex; align-items:center; gap:12px; min-width:0; } td.two .tw > div{ min-width:0; }
td.two .tw i.mf{ width:32px; height:32px; font-size:12px; }
.kx .sr-t{ display:flex; align-items:center; gap:12px; } .kx .sr-t > div{ min-width:0; }
.kx .sr-t i.mf{ width:36px; height:36px; } .kx .sr.me .sr-t i.mf, .kx .mm.me .mm-s.a i.mf{ border-color:var(--gold); }
i.mf.lead{ border-color:var(--gold-d) !important; } i.mf.last{ border-color:var(--red) !important; }
i.mf.mm-mf{ width:52px; height:52px; font-size:16px; }
.kx .mm-s em.mrec{ white-space:nowrap; font-style:normal; }

/* --- the matchup cover and Game of the Week: each print is a square the
   full height of its band at the outer edge, the two facing each other, and
   fades out before the score --- */
.kx .xb-s .xb-ph.xb-mg, .kx .gw-s .gw-ph{ object-position:center 30% !important; }
.kx .xb-s .xb-ph.xb-mg, .kx .xb-s.op .xb-ph.xb-mg, .kx .gw-s .gw-ph{ opacity:1; }
.kx .xb-s.me.fight .xb-t{ text-align:right; }
@media (max-width:760px){
  /* a phone half is ~180px: the face fills only the top of the half and
     fades out; the name, score and odds sit below it, clear of the photo */
  .kx.xb.fight{ grid-template-columns:minmax(0,1fr) minmax(0,1fr); }
  .kx.xb.fight .xb-m{ grid-column:1 / -1; grid-row:2; }
  .kx .xb-s.fight{ min-height:196px; align-items:flex-end; padding:0 12px 12px; }
  .kx .xb-s.fight .xb-ph.xb-mg{ top:0; bottom:auto; height:112px; max-width:none; opacity:1;
    -webkit-mask-image:linear-gradient(to top,transparent 0,#000 38%); mask-image:linear-gradient(to top,transparent 0,#000 38%); }
  .kx .xb-s.op.fight{ justify-content:flex-start; }
  .kx .xb-s.me.fight .xb-t, .kx .xb-s.op.fight .xb-t{ text-align:left; } .kx .xb-s.me.fight{ justify-content:flex-start; }
  .kx.xb.fight .xb-t b{ font-size:40px; line-height:1.1; } .kx.xb.fight .xb-t i{ white-space:normal; line-height:1.35; }
  [data-testid="stMarkdownContainer"] .kx.xb.fight .xb-t span{ white-space:normal; line-height:1.35; }
}

/* --- League > Managers: flip cards (app.render_managers + _MOTION_JS) --- */
.kx.mcards{ display:grid; grid-template-columns:repeat(auto-fill,minmax(200px,1fr)); gap:16px; margin-bottom:12px; }
.kx .mcard{ perspective:900px; height:316px; cursor:pointer; outline:none; border-radius:12px; -webkit-tap-highlight-color:transparent; }
.kx .mc-in{ position:relative; width:100%; height:100%; transform-style:preserve-3d; transition:transform var(--slow) var(--ease); }
.kx .mcard.on .mc-in{ transform:rotateY(180deg); }
.kx .mc-f, .kx .mc-b{ position:absolute; inset:0; border-radius:12px; overflow:hidden; backface-visibility:hidden; -webkit-backface-visibility:hidden;
  border:1px solid var(--line); background:var(--panel); }
.kx .mcard.me .mc-f, .kx .mcard.me .mc-b{ border-color:var(--gold-d); box-shadow:0 0 0 1px var(--gold-d); }
/* the ring sits outside the card, so it never covers a name */
.kx .mcard:focus-visible .mc-f, .kx .mcard:focus-visible .mc-b{ outline:2px solid var(--purple); outline-offset:2px; }
@media (hover:hover){ .kx .mcard:hover .mc-f{ border-color:var(--purple-l); } }
.kx .mc-ph{ height:76%; display:flex; align-items:center; justify-content:center; overflow:hidden; background:var(--bg); }
.kx .mcard.me .mc-ph{ background:var(--purple); }
.kx .mc-ph img{ display:block; height:100%; width:auto; max-width:none; aspect-ratio:1 / 1; object-fit:cover !important; }
.kx .mc-ini{ font-family:var(--font-display); font-style:normal; font-weight:600; font-size:40px; color:var(--purple); }
.kx .mc-rk{ position:absolute; z-index:1; top:8px; left:8px; font-family:var(--font-display); font-style:normal; font-weight:600; font-size:13px;
  color:var(--ink); background:var(--panel); padding:2px 8px; border-radius:6px; }
.kx .mc-ft{ padding:12px; border-top:1px solid var(--line); min-width:0; }
.kx .mc-ft b{ display:block; font-family:var(--font-display); font-weight:600; font-size:16px; line-height:1.2; color:var(--ink);
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .mc-ft small{ display:block; font-size:12px; line-height:1.4; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .mc-b{ transform:rotateY(180deg); padding:12px 16px; display:flex; flex-direction:column; gap:8px; background:var(--purple-d); border-color:var(--purple-d); }
.kx .mc-h{ flex:none; font-family:var(--font-display); font-weight:600; font-size:16px; color:#fff; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .mc-row{ flex:none; display:flex; justify-content:space-between; align-items:baseline; gap:8px; line-height:1.25;
  border-bottom:1px solid rgba(255,255,255,.14); padding-bottom:4px; min-width:0; }
.kx .mc-row small{ flex:none; margin:0; padding:0; font-size:12px; line-height:1.25; color:var(--on-royal); }
.kx .mc-row b{ margin:0; padding:0; font-family:var(--font-display); font-weight:600; font-size:14px; line-height:1.25; color:var(--gold);
  text-align:right; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.kx .mc-note{ margin-top:auto; font-size:12px; color:var(--on-royal); }
@media (max-width:760px){
  .kx.mcards{ grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; } .kx .mcard{ height:288px; }
  .kx .mc-ph{ height:74%; } .kx .mc-b{ padding:12px; gap:4px; } .kx .mc-row b{ font-size:13px; }
}
@media (prefers-reduced-motion: reduce){ .kx .mc-in{ transition:none; } }
</style>"""
