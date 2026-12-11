"""Manager photos: the natural-colour circle plus the printed treatments the
app uses wherever a face is drawn bigger than a small circle.

    .venv/bin/python scripts/manager_photos.py --retone
        rebuild every manager's treatments from what is in assets/managers/
    .venv/bin/python scripts/manager_photos.py photo.jpg --name "Jacob Butler"
    .venv/bin/python scripts/manager_photos.py photo.jpg --id 964725862010503168 [--box L,T,R,B]
        a new (better) photo: writes the circle, tries a background-free
        cut-out, and rebuilds that manager's treatments
    .venv/bin/python scripts/manager_photos.py --retone --sheet out.png
        also writes a contact sheet of every manager in every look

Files in assets/managers/ (the app finds them by name; nothing else to wire):

  <id>.webp       natural colour, for circles up to ~64px (the only place a
                  face is shown in natural colour). Today these are ~55px
                  circle crops from a league graphic, upscaled to 160px.
  <id>_cut.png    optional: a background-free cut-out of a real photo (macOS
                  Vision, see cutout()). When present the treatments are
                  printed from it instead of from the circle.
  <id>_g.webp     LOOKS["g"]: gold on deep purple - "you" on the covers
  <id>_p.webp     LOOKS["p"]: lilac on deep purple - "them"
  <id>_k.webp     LOOKS["k"]: ink on paper - neutral (the Managers page)

Why a printed treatment and not the photo: the sources are tiny. Blown up to
a cover they read as blurry; pushed to two inks with a halftone dot screen
they read as a screen-printed fight poster, where coarse is the point. No AI
upscaling or face restoration, ever - only resampling, levels and inks.

The Vision cut-out needs macOS 14+ and the Xcode command line tools; it is
never required. Without it (or when it finds no clean subject) the circle is
used, feathered at its rim so it dissolves into the cover.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kreeper import config  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "managers"

# Baked size of a treatment. The fight cover draws a face as a square the
# height of its band (~176-200 CSS px); 360 covers that on a 2x phone screen
# without making the dot screen any finer than it needs to be.
SIZE = 360
CIRCLE = 160

#   name: (ramp stops dark -> light, halftone strength, contrast slope, intercept)
# Two inks each: the ramp runs from the dark ink through the light ink to a
# near-white paper, so the dots (multiplied in the dark ink) carry the shape.
LOOKS = {
    "g": ([(0.00, (22, 10, 52)), (0.30, (60, 30, 110)), (0.62, (214, 160, 16)),
           (0.84, (255, 206, 31)), (1.00, (255, 244, 196))], .55, 1.18, -.06),
    "p": ([(0.00, (14, 8, 34)), (0.32, (42, 26, 94)), (0.64, (110, 80, 200)),
           (0.86, (178, 160, 240)), (1.00, (238, 232, 255))], .55, 1.18, -.06),
    "k": ([(0.00, (12, 10, 18)), (0.35, (52, 48, 60)), (0.70, (160, 156, 166)),
           (1.00, (250, 247, 240))], .5, 1.2, -.08),
}
# The dark ink the dots are printed in, per look.
DOT_INK = {"g": (34, 16, 74), "p": (10, 6, 26), "k": (12, 10, 18)}
# Where to look in a CIRCLE source, as a box in fractions of it, for a
# manager whose circle is not a head-and-shoulders crop. Brandon Clifton's is
# a full-body flex shot: the treatment frames his head and chest. Ignored once
# a real photo (a _cut.png) is in.
FOCUS = {"964703051971887104": (.14, .0, .86, .72)}
# Dot pitch in baked pixels: ~3.5 CSS px on the cover. Finer and it reads as
# a blurry photo again; coarser and the eyes go.
CELL = 7

_SWIFT = r'''
import Foundation
import Vision
import CoreImage
let args = CommandLine.arguments
guard args.count >= 3, let src = CIImage(contentsOf: URL(fileURLWithPath: args[1])) else { exit(2) }
let req = VNGenerateForegroundInstanceMaskRequest()
let handler = VNImageRequestHandler(ciImage: src)
do { try handler.perform([req]) } catch { exit(3) }
guard let obs = req.results?.first else { exit(4) }
// keep the instance that owns the middle of the frame (a group photo hands
// back the neighbours' shoulders too)
let map = obs.instanceMask
CVPixelBufferLockBaseAddress(map, .readOnly)
let mw = CVPixelBufferGetWidth(map), mh = CVPixelBufferGetHeight(map)
let row = CVPixelBufferGetBytesPerRow(map)
let px = CVPixelBufferGetBaseAddress(map)!.assumingMemoryBound(to: UInt8.self)
var counts = [Int: Int]()
for dy in -12...12 { for dx in -12...12 {
    let x = min(mw - 1, max(0, mw / 2 + dx * mw / 90))
    let y = min(mh - 1, max(0, mh * 9 / 20 + dy * mh / 90))
    let v = Int(px[y * row + x]); if v > 0 { counts[v, default: 0] += 1 }
} }
CVPixelBufferUnlockBaseAddress(map, .readOnly)
let keep = counts.max(by: { $0.value < $1.value }).map { IndexSet(integer: $0.key) } ?? obs.allInstances
guard let buf = try? obs.generateMaskedImage(ofInstances: keep, from: handler,
                                             croppedToInstancesExtent: false) else { exit(5) }
let out = CIImage(cvPixelBuffer: buf)
let ctx = CIContext()
guard let data = ctx.pngRepresentation(of: out, format: .RGBA8,
        colorSpace: CGColorSpace(name: CGColorSpace.sRGB)!) else { exit(6) }
try? data.write(to: URL(fileURLWithPath: args[2]))
'''


def cutout(src: Path) -> Image.Image | None:
    """The subject on a transparent background via macOS Vision, or None when
    the machine can't do it or the mask is not a believable person (nearly
    the whole frame, or a sliver). Never required."""
    with tempfile.TemporaryDirectory() as td:
        swift, png = Path(td) / "cut.swift", Path(td) / "cut.png"
        swift.write_text(_SWIFT)
        try:
            r = subprocess.run(["swift", str(swift), str(src), str(png)], capture_output=True, timeout=180)
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            print(f"  ! no cut-out ({e.__class__.__name__}); printing from the circle")
            return None
        if r.returncode or not png.exists():
            print(f"  ! Vision found no subject (exit {r.returncode}); printing from the circle")
            return None
        cut = Image.open(png).convert("RGBA")
    a = cut.getchannel("A")
    share = sum(a.point(lambda v: 1 if v > 128 else 0).getdata()) / (a.width * a.height)
    if not .12 < share < .85:
        print(f"  ! cut-out covers {share:.0%} of the frame - not a clean subject; printing from the circle")
        return None
    return cut


def square(im: Image.Image, size: int) -> Image.Image:
    """Centre square crop, biased to the top so a head isn't cut off."""
    w, h = im.size
    side = min(w, h)
    left = (w - side) // 2
    top = min(max(0, (h - side) // 4), h - side)
    return im.crop((left, top, left + side, top + side)).resize((size, size), Image.LANCZOS)


def circle(im: Image.Image, size: int = CIRCLE) -> Image.Image:
    """A square photo as the app's circle file: RGBA, transparent corners."""
    sq = square(im.convert("RGB"), size * 4)
    m = Image.new("L", sq.size, 0)
    ImageDraw.Draw(m).ellipse((0, 0, sq.width - 1, sq.height - 1), fill=255)
    sq.putalpha(m)
    return sq.resize((size, size), Image.LANCZOS)


def _ramp(stops):
    """256-entry RGB lookup through the colour stops."""
    out = []
    for i in range(256):
        t = i / 255
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t <= t1:
                f = 0 if t1 == t0 else (t - t0) / (t1 - t0)
                out.append(tuple(round(c0[k] + (c1[k] - c0[k]) * f) for k in range(3)))
                break
    return out


def _norm_lum(im: Image.Image, is_circle: bool = False) -> Image.Image:
    """Luminance stretched across the subject only (1% clip each end), so a
    transparent or dark surround can't pin the black point. For a circle the
    levels are read from its middle (where the face is), not the background
    at the rim; then the midtones are lifted until the face's median sits at
    mid-grey, so a dim photo prints a face rather than a shadow."""
    mask = im.getchannel("A").point(lambda a: 255 if a > 128 else 0)
    if is_circle:
        w, h = im.size
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).ellipse((w * .22, h * .14, w * .78, h * .74), fill=255)
        mask = ImageChops.multiply(mask, m)
    lum = im.convert("L")
    hist = lum.histogram(mask=mask)
    total = sum(hist) or 1
    acc, lo = 0, 0
    for i, n in enumerate(hist):
        acc += n
        if acc >= total * 0.01:
            lo = i
            break
    acc, hi = 0, 255
    for i in range(255, -1, -1):
        acc += hist[i]
        if acc >= total * 0.01:
            hi = i
            break
    span = max(1, hi - lo)
    lum = lum.point(lambda v: max(0, min(255, round((v - lo) * 255 / span))))
    hist = lum.histogram(mask=mask)
    acc, med = 0, 128
    for i, n in enumerate(hist):
        acc += n
        if acc >= total / 2:
            med = max(8, i)
            break
    import math
    gamma = min(1.0, max(.7, math.log(.5) / math.log(med / 255)))   # lift only, never darken
    return lum.point(lambda v: round(255 * (v / 255) ** gamma))


def _halftone(rgb: Image.Image, lum: Image.Image, cell: int, ink, strength: float) -> Image.Image:
    """A dot screen in `ink` laid over the print: bigger dots where it is
    darker, on a 45-degree grid like a real screen. Drawn at 4x and reduced
    so the dots are round, not stair-stepped."""
    w, h = lum.size
    k = 4
    dots = Image.new("L", (w * k, h * k), 0)
    d = ImageDraw.Draw(dots)
    small = lum.filter(ImageFilter.BoxBlur(cell / 2))
    sp = small.load()
    step = cell * k
    # 45-degree screen: rows half a cell apart, every other row offset by half
    rows = range(0, int(h * k / (step / 2)) + 2)
    for j in rows:
        cy = j * step / 2
        off = (step / 2) if j % 2 else 0
        x = off
        while x < w * k + step:
            sx, sy = min(w - 1, max(0, int(x / k))), min(h - 1, max(0, int(cy / k)))
            dark = 1 - sp[sx, sy] / 255
            r = step * .5 * dark ** .55
            if r > k * .35:
                d.ellipse((x - r, cy - r, x + r, cy + r), fill=255)
            x += step
    dots = dots.resize((w, h), Image.LANCZOS)
    inked = Image.composite(Image.new("RGB", (w, h), ink), rgb, dots)
    return Image.blend(rgb, inked, strength)


def _feather(alpha: Image.Image, is_circle: bool) -> Image.Image:
    """A circle source has a hard round rim (the crop, not the person):
    dissolve it from ~70% of the radius out so the print fades into the band.
    A real cut-out keeps its own edge, just softened a touch."""
    if not is_circle:
        return alpha.filter(ImageFilter.GaussianBlur(1.2))
    w, h = alpha.size
    # radial_gradient is 256px, 0 at the centre and 255 at the corners, so
    # the inscribed circle's rim is at 181
    g = Image.radial_gradient("L").resize((w, h), Image.BILINEAR)
    lo, hi = .70 * 181, .99 * 181       # full ink to 70% of the radius, gone by the rim
    ramp = g.point(lambda v: 255 if v <= lo else 0 if v >= hi else round(255 * ((hi - v) / (hi - lo)) ** 1.3))
    return ImageChops.multiply(alpha, ramp)


def treat(src: Image.Image, look: str, size: int = SIZE, is_circle: bool = True,
          focus=None) -> Image.Image:
    """One printed treatment of a manager: square, two inks plus a halftone
    dot screen, alpha feathered so it sits straight on a cover band."""
    stops, strength, slope, icpt = LOOKS[look]
    im = src.convert("RGBA")
    if focus and is_circle:
        w, h = im.size
        im = im.crop((round(focus[0] * w), round(focus[1] * h), round(focus[2] * w), round(focus[3] * h)))
    if im.width != im.height:
        side = max(im.size)
        pad = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        pad.paste(im, ((side - im.width) // 2, side - im.height))   # a cut-out stands on the floor
        im = pad
    im = im.resize((size, size), Image.LANCZOS)
    # the circles are JPEG-ish 55px blow-ups: a little blur first so the
    # dot screen prints the face, not the compression blocks
    rgb = Image.merge("RGB", im.split()[:3]).filter(ImageFilter.GaussianBlur(size / 220))
    rgb.putalpha(im.getchannel("A"))
    lum = _norm_lum(rgb, is_circle)
    lum = lum.point(lambda v: max(0, min(255, round((v / 255 * slope + icpt) * 255))))
    table = _ramp(stops)
    out = Image.merge("RGB", tuple(lum.point([c[k] for c in table]) for k in range(3)))
    out = _halftone(out, lum, CELL * size // SIZE or 1, DOT_INK[look], strength)
    out.putalpha(_feather(im.getchannel("A"), is_circle))
    return out


def source(oid: str) -> tuple[Image.Image, bool] | None:
    """The best source on disk for a manager: his cut-out if one was made,
    else his circle. (image, is_circle) or None when he has no photo."""
    cut = OUT / f"{oid}_cut.png"
    if cut.exists():
        return Image.open(cut).convert("RGBA"), False
    for ext in ("webp", "jpg", "png"):
        f = OUT / f"{oid}.{ext}"
        if f.exists():
            return Image.open(f).convert("RGBA"), True
    return None


def write_looks(oid: str) -> list[Path]:
    got = source(oid)
    if got is None:
        print(f"{config.manager_name(oid)}: no photo - initials until one is added")
        return []
    src, is_circle = got
    out = []
    for look in LOOKS:
        f = OUT / f"{oid}_{look}.webp"
        treat(src, look, SIZE, is_circle, FOCUS.get(oid)).save(f, quality=86, method=6)
        out.append(f)
    print(f"{config.manager_name(oid)}: {', '.join(p.name for p in out)}"
          f" (from {'cut-out' if not is_circle else 'circle'})")
    return out


def sheet(path: Path) -> None:
    """Every manager: natural circle (64px, as the app shows it), then each
    look at cover size on its band colour."""
    ids = list(config.managers())
    cell, pad = 200, 10
    bands = {"g": (75, 45, 159), "p": (28, 18, 56), "k": (245, 240, 230)}
    W = pad + (64 + pad) + len(LOOKS) * (cell + pad)
    H = pad + len(ids) * (cell + pad)
    sh = Image.new("RGB", (W, H), (245, 240, 230))
    for r, oid in enumerate(ids):
        y = pad + r * (cell + pad)
        got = source(oid)
        nat = OUT / f"{oid}.webp"
        if nat.exists():
            c = Image.open(nat).convert("RGBA").resize((64, 64), Image.LANCZOS)
            sh.paste(c, (pad, y + (cell - 64) // 2), c)
        for k, look in enumerate(LOOKS):
            x = pad + 64 + pad + k * (cell + pad)
            sh.paste(bands[look], (x, y, x + cell, y + cell))
            f = OUT / f"{oid}_{look}.webp"
            if got and f.exists():
                t = Image.open(f).convert("RGBA").resize((cell, cell), Image.LANCZOS)
                sh.paste(t, (x, y), t)
    path.parent.mkdir(parents=True, exist_ok=True)
    sh.save(path)
    print(f"contact sheet: {path}")


def resolve(name: str | None, oid: str | None) -> str:
    if oid:
        if oid not in config.managers():
            sys.exit(f"{oid} is not a manager in config.yaml")
        return oid
    want = (name or "").strip().lower()
    hits = [k for k, m in config.managers().items() if want and want in m["name"].lower()]
    if len(hits) != 1:
        sys.exit(f"--name {name!r} matched {len(hits)} managers; use --id instead")
    return hits[0]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo", type=Path, nargs="?")
    ap.add_argument("--retone", action="store_true", help="rebuild every manager's treatments from disk")
    ap.add_argument("--name", help="any part of the manager's name in config.yaml")
    ap.add_argument("--id", dest="oid", help="his Sleeper user id")
    ap.add_argument("--box", help="LEFT,TOP,RIGHT,BOTTOM to crop to one person first")
    ap.add_argument("--no-cutout", action="store_true", help="skip the Vision cut-out")
    ap.add_argument("--sheet", type=Path, help="also write a contact sheet PNG here")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    if a.retone:
        for oid in config.managers():
            write_looks(oid)
    elif a.photo:
        oid = resolve(a.name, a.oid)
        src = Image.open(a.photo).convert("RGB")
        if a.box:
            src = src.crop(tuple(int(x) for x in a.box.split(",")))
        for old in OUT.glob(f"{oid}.*"):          # one natural file per manager
            old.unlink()
        circle(src).save(OUT / f"{oid}.webp", quality=88, method=6)
        print(f"{config.manager_name(oid)}: wrote {oid}.webp")
        (OUT / f"{oid}_cut.png").unlink(missing_ok=True)
        if not a.no_cutout:
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td) / "src.png"
                square(src, 900).save(tmp)
                cut = cutout(tmp)
            if cut is not None:
                cut.save(OUT / f"{oid}_cut.png", optimize=True)
        write_looks(oid)
    else:
        ap.error("a photo is required unless --retone")
    if a.sheet:
        sheet(a.sheet)


if __name__ == "__main__":
    main()
