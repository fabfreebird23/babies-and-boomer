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

/* --- League > Managers: flip cards (app.render_managers + _MOTION_JS) --- */
.kx.mcards{ display:grid; grid-template-columns:repeat(auto-fill,minmax(200px,1fr)); gap:16px; margin-bottom:10px; }
.kx .mcard{ perspective:900px; height:316px; cursor:pointer; outline:none; -webkit-tap-highlight-color:transparent; }
.kx .mc-in{ position:relative; width:100%; height:100%; transform-style:preserve-3d; transition:transform .75s cubic-bezier(.3,1.3,.4,1); }
.kx .mcard.on .mc-in{ transform:rotateY(180deg); }
@media (hover:hover) and (pointer:fine){ .kx .mcard:hover:not(.on) .mc-in{ transform:rotateY(-12deg) rotateX(6deg); } }
.kx .mc-f, .kx .mc-b{ position:absolute; inset:0; border-radius:14px; overflow:hidden; backface-visibility:hidden; -webkit-backface-visibility:hidden;
  border:1px solid var(--line); background:var(--panel); box-shadow:0 6px 18px rgba(42,26,94,.08); }
/* focus ring sits OUTSIDE the card (outline + offset), so it never covers a name */
.kx .mcard:focus-visible .mc-f, .kx .mcard:focus-visible .mc-b{ outline:3px solid #c99700; outline-offset:3px; }
.kx .mcard.me .mc-f, .kx .mcard.me .mc-b{ border-color:#ffce1f; box-shadow:0 0 0 2px #ffce1f, 0 6px 18px rgba(42,26,94,.12); }
.kx .mc-ph{ height:76%; display:flex; align-items:center; justify-content:center; overflow:hidden; background:#f4efe4; }
.kx .mcard.me .mc-ph{ background:#4b2d9f; }
.kx .mc-ph img{ display:block; height:100%; width:auto; max-width:none; aspect-ratio:1 / 1; object-fit:cover !important; }
.kx .mc-ini{ font-family:'Oswald',sans-serif; font-style:normal; font-weight:700; font-size:56px; color:#4b2d9f; }
.kx .mc-rk{ position:absolute; z-index:1; top:8px; left:8px; font-family:'Oswald',sans-serif; font-style:normal; font-weight:700; font-size:13px;
  color:#2a1a5e; background:#ffce1f; padding:2px 8px; border-radius:6px; }
.kx .mc-ft{ padding:9px 12px; border-top:3px solid #ffce1f; min-width:0; }
.kx .mc-ft b{ display:block; font-family:'Oswald',sans-serif; font-weight:600; font-size:17px; line-height:1.2; color:var(--ink);
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .mc-ft small{ display:block; font-size:11.5px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .mc-b{ transform:rotateY(180deg); padding:13px 14px; display:flex; flex-direction:column; gap:6px; background:linear-gradient(160deg,#4b2d9f,#1c1238);
  border-color:#2a1a5e; }
.kx .mc-h{ flex:none; font-family:'Oswald',sans-serif; font-weight:600; font-size:17px; color:#fff; text-transform:uppercase; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .mc-row{ flex:none; display:flex; justify-content:space-between; align-items:baseline; gap:8px; line-height:1.25; border-bottom:1px solid rgba(255,255,255,.14); padding-bottom:4px; min-width:0; }
.kx .mc-row small, .kx .mc-row b{ margin:0; padding:0; line-height:1.25; } .kx .mc-row small{ flex:none; font-size:12px; color:#ddd4f7; } .kx .mc-row b{ font-family:'Anton',sans-serif; font-weight:400; font-size:16px; color:#ffce1f;
  text-align:right; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.kx .mc-note{ margin-top:auto; font-size:11px; color:#cfc6e8; }
@media (max-width:760px){
  .kx.mcards{ grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; } .kx .mcard{ height:284px; }
  .kx .mc-ph{ height:68%; } .kx .mc-ft{ padding:8px 10px; } .kx .mc-ft b{ font-size:15px; }
  .kx .mc-b{ padding:10px; gap:4px; } .kx .mc-h{ font-size:14px; }
  .kx .mc-row b{ font-size:13px; } .kx .mc-row small{ font-size:10.5px; }
}

/* --- 3D motion (Kreeper 699af74 + e09dc7a, in purple and gold) --- */
/* 1. fight-night entrance: app._intro adds .in once per page load (never on
   a rerun or Live's 30-second refresh): the halves fly in, VS spins in, the
   numbers rise, one impact shake */
.kx.gw.in .gw-s.l, .kx.xb.in .xb-s.me{ animation:bb-inL .9s cubic-bezier(.2,.9,.2,1) both; }
.kx.gw.in .gw-s.r, .kx.xb.in .xb-s.op{ animation:bb-inR .9s cubic-bezier(.2,.9,.2,1) both; }
[data-testid="stMarkdownContainer"] .kx.gw.in .gw-vs, [data-testid="stMarkdownContainer"] .kx.xb.in span.xb-vs{ animation:bb-vs 1s .5s cubic-bezier(.3,1.6,.4,1) backwards; }
.kx.gw.in .gw-m b, .kx.gw.in .gw-m em, .kx.xb.in .xb-m b, .kx.xb.in .xb-m em{ animation:bb-up .6s .9s ease-out both; }
.kx.gw.in, .kx.xb.in{ animation:bb-shake .35s 1s ease-out; }
@keyframes bb-inL{ from{ transform:perspective(900px) translateX(-55%) translateZ(-260px) rotateY(32deg); opacity:0; } to{ transform:none; opacity:1; } }
@keyframes bb-inR{ from{ transform:perspective(900px) translateX(55%) translateZ(-260px) rotateY(-32deg); opacity:0; } to{ transform:none; opacity:1; } }
@keyframes bb-vs{ 0%{ transform:perspective(400px) scale(3) rotateY(540deg) skewX(-10deg); opacity:0; } 70%{ opacity:1; }
  100%{ transform:perspective(400px) scale(1) rotateY(0) skewX(-10deg); } }
@keyframes bb-up{ from{ transform:translateY(14px); opacity:0; } to{ transform:none; opacity:1; } }
@keyframes bb-shake{ 0%,100%{ translate:0; } 25%{ translate:-5px 0; } 50%{ translate:4px 0; } 75%{ translate:-2px 0; } }
/* 2. tilt + a gold shine that follows the pointer (app._MOTION_JS sets the
   transform and --sx); the covers clip their halves already */
.kx.gw, .kx.xb{ position:relative; transition:transform .15s ease-out; }
.kx.gw::after, .kx.xb::after{ content:""; position:absolute; inset:0; z-index:4; pointer-events:none; mix-blend-mode:screen; border-radius:inherit;
  background:linear-gradient(105deg,transparent 35%,rgba(255,226,120,.22) 48%,transparent 60%); background-size:250% 100%;
  background-position:var(--sx,130%) 0; transition:background-position .15s ease-out; }
/* 3. split-flap scores on Live (app._flap): only the digits that changed
   flip, with a fading +N.N; purple tiles only on YOUR half of your card */
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fl{ display:inline-flex !important; gap:.05em; vertical-align:top; font-size:inherit !important;
  letter-spacing:0 !important; color:inherit !important; text-transform:none !important; overflow:visible !important; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fl span{ display:block !important; font-size:inherit !important; letter-spacing:0 !important;
  color:inherit !important; text-transform:none !important; white-space:nowrap; font-weight:inherit; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fl span.fd{ position:relative; display:inline-block !important; width:.6em; height:1.08em;
  line-height:1.08em; text-align:center; overflow:visible !important; perspective:3em; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fl span.fd.pt{ width:.26em; }
.kx .mm .fd.s{ background:#140c2e linear-gradient(transparent calc(50% - .5px),#05020f calc(50% - .5px),#05020f calc(50% + .5px),transparent calc(50% + .5px));
  border-radius:.08em; }
.kx .mm .fd.pt.s{ background:none; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd > span{ position:absolute !important; left:0; right:0; height:50%; overflow:hidden !important; background:#140c2e; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd > span > span{ position:absolute; left:0; right:0; height:1.08em; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .t, [data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .ft{ top:0; border-radius:.08em .08em 0 0; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .t > span, [data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .ft > span{ top:0; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .b, [data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .fb{ bottom:0; border-radius:0 0 .08em .08em; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .b > span, [data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .fb > span{ bottom:0; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .t{ border-bottom:1px solid #05020f; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .ft{ z-index:2; transform-origin:bottom; backface-visibility:hidden; animation:bb-ft .3s ease-in forwards; }
[data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .fb{ z-index:2; transform-origin:top; transform:rotateX(90deg); animation:bb-fb .3s .3s ease-out forwards; }
@keyframes bb-ft{ to{ transform:rotateX(-90deg); } } @keyframes bb-fb{ to{ transform:rotateX(0); } }
.kx .mm.me .mm-s.a .fd.s, [data-testid="stMarkdownContainer"] .kx .mm.me .mm-s.a .fd > span{ background-color:#2f1c78; }
.kx .mm.me .mm-s.a .fd.pt.s{ background:none; }
[data-testid="stMarkdownContainer"] .kx .mm.me .mm-s.a .fl span{ color:#fff !important; }
.kx .mm .fl-d{ display:inline-block; vertical-align:top; margin-left:6px; font-family:Inter,sans-serif; font-style:normal; font-size:12px; font-weight:700;
  color:#2a1a5e; background:#8ff0bf; border-radius:99px; padding:2px 7px; animation:bb-gain 2.4s ease-out both; }
@keyframes bb-gain{ 0%{ opacity:0; transform:translateY(6px); } 15%,70%{ opacity:1; transform:none; } 100%{ opacity:0; } }
@media (prefers-reduced-motion: reduce){
  .kx .mc-in{ transition:none; }
  .kx.gw.in *, .kx.xb.in *, .kx.gw.in, .kx.xb.in, .kx .fd .ft, .kx .fd .fb, .kx .fl-d{ animation:none !important; }
  [data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .ft{ display:none !important; }
  [data-testid="stMarkdownContainer"] .kx .mm .mm-s .fd .fb{ transform:none !important; }
  .kx.gw, .kx.xb, .kx.gw::after, .kx.xb::after{ transition:none; }
}
</style>"""
