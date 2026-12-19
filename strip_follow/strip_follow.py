#!/usr/bin/env python3
"""Follow one Add Grain strip through the drone video, with a red box on every frame that should show it.

The rule (Mick West's docs/ALGORITHM.md, Random Seed 0, Animation Speed 1):
  grain frame G = video frame + 36. Phase p = G mod 32, block b = G >> 5.
  The grain of strip c in frame G is set by the pair (p, key), with key = (c + 8) XOR b.
  So two frames show the same grain picture only when they have the same phase, i.e. they are a multiple of
  32 frames apart. And the strip that carries a given key moves: in block b it is strip (key XOR b) - 8.
  Strips are 32 grain px = 21.33 video px wide, numbered from the left edge of the 1280 px frame (x = 0),
  so strip c covers video x from c * 64/3 to (c + 1) * 64/3. The picture is x 160-1119 (strips 8-51 are
  fully inside it; 7 and 52 straddle its edge; 0-6 and 53-59 are in the flat black bars, which have no grain).

Give one frame and one strip (default: video frame 0, strip 41). The script finds every frame 0-1488 a
multiple of 32 away, works out where that strip's grain is in each, and writes:
  frames/     the video frame, red box around the strip
  residual/   the Cb plane with the picture taken out (frame minus the mean of the 8 frames before and the 8
              after), enlarged 2x, red box around the strip. The grain is much easier to see here.
  strips.png  the boxed strip cut out of every residual frame, side by side, with their average at the right.
              Row 2, a control: no swap (the starting strip in every frame), which should not line up.
              Row 3, another control: row 1's boxes 16 frames later (the strip test's control distance). Those
              frames share one phase, so row 3 is another of the 32 grain pictures: it lines up within its own
              row, but should not match row 1.
  follow.csv  frame, grain frame, block, strip, x range, and how well each strip matches the others
  grid_overlay.png  a transparent 1280x720 PNG with the 60-strip grid and numbers, to lay over any frame
  frames.mp4, residual.mp4  the boxed frames of frames/ and residual/ as videos, --fps of them a second
  card.png    row 1 of strips.png redrawn at 1280 x 800 (the video's size), with the frame and strip numbers
  both.mp4    frames.mp4, then residual.mp4, then card.png held for --card-seconds (default 10)

Usage:  python3 strip_follow.py VIDEO [--frame 0] [--strip 41] [--offset 36] [--out DIR] [--fps 2] [--card-seconds 10]
Needs ffmpeg, numpy and Pillow.
"""
import argparse, csv, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
OFFSET = 36
KEY0 = 8
N_STRIPS = 60
LAST = 1488                      # the stated form uses frames 0-1488
PIC = (8, 51)                    # strips fully inside the picture
STRIP_PX = 64 / 3                # 21.33 video px

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def font(size, bold=False, mono=False):
    """DejaVu fonts where they are (most Linux systems); elsewhere Pillow's own font, by name or built in."""
    path = FONT_MONO if mono else FONT_B if bold else FONT
    for name in (path, os.path.basename(path)):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size)
    except TypeError:                         # Pillow before 10.1
        return ImageFont.load_default()


def decode_cb(path, n):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    fs = W * H * 3 // 2
    out = []
    while len(out) < n:
        b = p.stdout.read(fs)
        if len(b) < fs:
            break
        out.append(np.frombuffer(b, np.uint8)[W * H:W * H + W * H // 4].reshape(H // 2, W // 2))
    p.stdout.close(); p.wait()
    return np.stack(out)


def decode_rgb(path, frames):
    """RGB pictures of the given frame numbers, as FFmpeg shows them."""
    expr = "+".join("eq(n\\,%d)" % f for f in frames)
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vf", "select=" + expr, "-fps_mode", "passthrough",
           "-frames:v", str(len(frames)), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    arr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    return dict(zip(sorted(frames), arr))


def residual(cb, t):
    """Frame t minus the mean of 16 other frames: the 8 before and the 8 after it (Mick West's strip test).
    Within 8 frames of either end, the 16 nearest frames on the one side that exists are used instead."""
    lo, hi = t - 8, t + 8
    if lo < 0:
        lo, hi = 0, 16
    if hi > len(cb) - 1:
        lo, hi = len(cb) - 17, len(cb) - 1
    idx = [i for i in range(lo, hi + 1) if i != t]
    return cb[t].astype(np.float64) - cb[idx].astype(np.float64).mean(0), (t - 8 < 0 or t + 8 > len(cb) - 1)


def upsample3(f):
    """Linear upsampling by 3 along x, so a 10.67-Cb-px strip becomes 32 columns (as in the strip test)."""
    w = f.shape[-1]
    x = np.clip((np.arange(3 * w) + 0.5) / 3 - 0.5, 0, w - 1)
    x0 = np.floor(x).astype(int); x1 = np.minimum(x0 + 1, w - 1); a = x - x0
    return f[..., x0] * (1 - a) + f[..., x1] * a


def strip_crop(res, c):
    """The 32 x 360 crop of strip c from a residual (Cb, 360 x 640)."""
    u = upsample3(res)
    return u[:, 32 * c:32 * (c + 1)]


def unit(a):
    a = a - a.mean()
    n = np.linalg.norm(a)
    return a / n if n > 0 else a * np.nan


def where(c):
    if c < 0 or c >= N_STRIPS:
        return "off screen"
    if PIC[0] <= c <= PIC[1]:
        return "picture"
    if c in (PIC[0] - 1, PIC[1] + 1):
        return "edge"
    return "black bar"


def to_grey(a, lim):
    return np.clip(128 + 127 * a / lim, 0, 255).astype(np.uint8)


def x_range(c):
    return c * STRIP_PX, (c + 1) * STRIP_PX


def ruler(draw, y0, c_mark, f_small):
    """Strip ruler in the caption band: a tick at every strip edge, numbers every 4 strips, the marked strip red."""
    for c in range(N_STRIPS + 1):
        x = round(c * STRIP_PX)
        draw.line([(x, y0), (x, y0 + (8 if c % 4 == 0 else 4))], fill=(150, 150, 150))
    for c in range(0, N_STRIPS, 4):
        if abs(c - c_mark) >= 2:
            draw.text((c * STRIP_PX + STRIP_PX / 2, y0 + 10), str(c), fill=(150, 150, 150), font=f_small, anchor="mt")
    if 0 <= c_mark < N_STRIPS:
        x0, x1 = x_range(c_mark)
        draw.rectangle([x0, y0, x1, y0 + 8], fill=(230, 30, 30))
        draw.text(((x0 + x1) / 2, y0 + 10), str(c_mark), fill=(255, 80, 80), font=font(13, True), anchor="mt")


def framed(img_rgb, row, title, sub):
    """Put a caption band (with the strip ruler) above a 1280 x 720 picture and draw the red box."""
    band = 80
    out = Image.new("RGB", (W, H + band), (18, 18, 18))
    out.paste(Image.fromarray(img_rgb), (0, band))
    d = ImageDraw.Draw(out)
    d.text((10, 6), title, fill=(255, 255, 255), font=font(17, True))
    d.text((10, 28), sub, fill=(190, 190, 190), font=font(13))
    ruler(d, band - 30, row["strip"], font(11))
    if 0 <= row["strip"] < N_STRIPS:
        x0, x1 = x_range(row["strip"])
        d.rectangle([round(x0) - 2, band, round(x1) + 1, band + H - 1], outline=(255, 0, 0), width=2)
    return out


def grid_overlay(path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 159, H - 1], fill=(255, 255, 255, 28))
    d.rectangle([1120, 0, W - 1, H - 1], fill=(255, 255, 255, 28))
    for c in range(N_STRIPS + 1):
        x = round(c * STRIP_PX)
        inside = PIC[0] <= c <= PIC[1] + 1
        d.line([(x, 0), (x, H - 1)], fill=(0, 255, 255, 150 if inside else 70), width=1)
    f = font(11, True)
    for c in range(N_STRIPS):
        cx = c * STRIP_PX + STRIP_PX / 2
        for y in (4, H - 16):
            d.text((cx, y), str(c), fill=(0, 255, 255, 230), font=f, anchor="mt")
    d.text((80, H / 2), "black bar\n(no grain)", fill=(255, 255, 255, 160), font=font(12), anchor="mm", align="center")
    d.text((1200, H / 2), "black bar\n(no grain)", fill=(255, 255, 255, 160), font=font(12), anchor="mm", align="center")
    img.save(path)


def card(crops, vs, by_v, summary, a, fixed, path):
    """Row 1 of strips.png at the video's size: every followed strip side by side, its frame and strip number
    below it, and the mean of them all at the right. Columns keep the strip's shape (18 x 607 px for
    21.33 x 720 video px)."""
    img = Image.new("RGB", (W, 800), (18, 18, 18))
    d = ImageDraw.Draw(img)
    fo, fx, la = summary["followed"], summary["fixed"], summary["later"]
    n = len(vs)
    d.text((40, 16), "The same grain strip in %d frames, each 32 frames after the one before" % n,
           fill=(255, 255, 255), font=font(22, True))
    f14 = font(14)
    d.text((40, 50), "Start: video frame %d (grain frame %d), strip %d. Each column is the red-boxed strip of one frame, "
           "cut from the grain view (Cb residual); at the right, the mean of all %d."
           % (a.frame, a.frame + a.offset, a.strip, n),
           fill=(210, 210, 210), font=f14)
    d.text((40, 72), "Two of these strips match at %+.3f on average, and each matches the mean of the others at %+.3f "
           "(1 = identical, 0 = unrelated)." % (fo[0], fo[1]), fill=(210, 210, 210), font=f14)
    d.text((40, 94), "Controls, each against these strips: strip %d in every frame (no swap) %+.3f; the same boxes "
           "16 frames later %+.3f." % (fixed, fx[1], la[1]), fill=(210, 210, 210), font=f14)
    w, hs, pitch, y0 = 18, 607, 26, 124
    mono = font(10, mono=True)
    d.text((62, y0 + hs + 6), "frame", fill=(220, 220, 220), font=font(11), anchor="ra")
    d.text((62, y0 + hs + 20), "strip", fill=(255, 90, 90), font=font(11), anchor="ra")

    def put(arr, x, scaled=True):
        z = (arr - arr.mean()) / (arr.std() or 1) if scaled else arr
        g = Image.fromarray(to_grey(z, 2.5 if scaled else 1.5)).resize((w, hs), Image.BILINEAR)
        img.paste(g, (x, y0))

    x, prev = 70, None
    for v in vs:
        if prev is not None and v - prev > 32:      # frames left out (strip at the edge or in a black bar)
            x += 10
        put(crops[v], x)
        d.text((x + w / 2, y0 + hs + 6), str(v), fill=(220, 220, 220), font=mono, anchor="ma")
        d.text((x + w / 2, y0 + hs + 20), str(by_v[v]["strip"]), fill=(255, 90, 90), font=mono, anchor="ma")
        x += pitch
        prev = v
    x += 24 - (pitch - w)
    put(np.mean([(crops[v] - crops[v].mean()) / (crops[v].std() or 1) for v in vs], 0), x, scaled=False)
    d.text((x + w / 2, y0 + hs + 6), "mean", fill=(255, 255, 255), font=font(11, True), anchor="ma")
    gaps = [(p, v) for p, v in zip(vs, vs[1:]) if v - p > 32]
    if gaps:
        d.text((40, y0 + hs + 42), "Left out: frames " + ", ".join("%d-%d" % (p + 32, v - 32) for p, v in gaps) +
               " (the strip is at the picture's edge or in a black bar there). The small gap between columns marks "
               "them.", fill=(170, 170, 170), font=font(12))
    img.save(path)


def still_video(png, path, seconds):
    """One picture as a video with the same settings as make_video, so that the videos can be joined."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", "24", "-t", str(seconds), "-i", png,
           "-r", "24", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path]
    subprocess.run(cmd, check=True)


def make_video(folder, path, fps):
    """The PNGs of a folder, in frame order, as an H.264 video (24 fps, each PNG held for 1/fps s). The PNGs are
    piped in, so this works with any FFmpeg build (Windows builds have no file-name patterns)."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-f", "image2pipe", "-c:v", "png", "-i", "-",
           "-r", "24", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for name in sorted(n for n in os.listdir(folder) if n.startswith("v") and n.endswith(".png")):
        with open(os.path.join(folder, name), "rb") as f:
            p.stdin.write(f.read())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed making " + path)


def join_videos(paths, path):
    """Videos with the same size and settings, one after the other (copied, not encoded again)."""
    lst = path + ".txt"
    with open(lst, "w") as f:
        for p in paths:
            f.write("file '%s'\n" % os.path.abspath(p).replace("\\", "/").replace("'", "'\\''"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                    "-movflags", "+faststart", path], check=True)
    os.remove(lst)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video")
    ap.add_argument("--frame", type=int, default=0, help="video frame to start from (0-1488)")
    ap.add_argument("--strip", type=int, default=41, help="strip number in that frame (0-59, from the left edge)")
    ap.add_argument("--offset", type=int, default=OFFSET,
                    help="grain frame = video frame + offset (default 36; others are a control)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--fps", type=float, default=2, help="boxed frames a second in the two videos (default 2)")
    ap.add_argument("--card-seconds", type=float, default=10, help="how long both.mp4 shows card.png (default 10)")
    a = ap.parse_args()
    out = a.out or "follow_frame%d_strip%d" % (a.frame, a.strip) + ("" if a.offset == OFFSET else "_offset%d" % a.offset)
    for sub in ("frames", "residual"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)

    G0 = a.frame + a.offset
    phase, b0 = G0 & 31, G0 >> 5
    key = (a.strip + KEY0) ^ b0
    rows = []
    for b in range(0, 64):
        v = 32 * b + phase - a.offset
        if not 0 <= v <= LAST:
            continue
        c = (key ^ b) - KEY0
        x0, x1 = x_range(c)
        rows.append({"video_frame": v, "grain_frame": v + a.offset, "block": b, "strip": c,
                     "x_from": round(x0, 2), "x_to": round(x1, 2), "where": where(c)})
    print("start: video frame %d strip %d -> grain frame %d, phase %d, block %d, key %d" % (
        a.frame, a.strip, G0, phase, b0, key))

    cb = decode_cb(a.video, LAST + 1)
    rgb = decode_rgb(a.video, [r["video_frame"] for r in rows])

    # Crops of the strips inside the picture, in three rows:
    #   followed: the strip the rule gives in each frame
    #   fixed:    no swap - the strip the follow starts on (its first strip inside the picture), in every frame
    #   later:    the rule's strip 16 frames later. Those frames all have one phase, so this row is another of the
    #             32 grain pictures: it repeats within its own row, but it is not row 1's picture.
    by_v = {r["video_frame"]: r for r in rows}
    fixed = next(r["strip"] for r in rows if r["where"] == "picture")
    crops = {"followed": {}, "fixed": {}, "later": {}}
    for r in rows:
        v = r["video_frame"]
        res, one_sided = residual(cb, v)
        r["res"], r["one_sided"] = res, one_sided
        if r["where"] == "picture":
            crops["followed"][v] = strip_crop(res, r["strip"])
            crops["fixed"][v] = strip_crop(res, fixed)
            vl = v + 16 if v + 16 <= LAST else v - 16
            crops["later"][v] = strip_crop(residual(cb, vl)[0], r["strip"])
    vs = list(crops["followed"])
    Us = {k: np.stack([unit(crops[k][v]).ravel() for v in vs]) for k in crops}
    U = Us["followed"]
    iu = np.triu_indices(len(vs), 1)
    summary = {}
    for k, Uk in Us.items():
        within = float(np.mean((Uk @ Uk.T)[iu]))             # mean match between two strips of this row
        against = []
        for i, v in enumerate(vs):
            if k == "fixed" and by_v[v]["strip"] == fixed:   # the same crop as in row 1: leave it out
                continue
            m = float(Uk[i] @ unit(np.delete(U, i, 0).mean(0)))   # vs the mean of row 1's other strips
            by_v[v]["match_" + k] = m
            against.append(m)
        summary[k] = (within, float(np.mean(against)), len(against))

    # frames and residual frames
    for r in rows:
        v = r["video_frame"]
        title = "Video frame %d  =  grain frame %d   (block %d, phase %d)" % (v, v + a.offset, r["block"], phase)
        sub = "Strip %d, x %.1f-%.1f  (%s)" % (r["strip"], r["x_from"], r["x_to"], r["where"])
        if "match_followed" in r:
            sub += "   match with the other boxed strips: %+.2f" % r["match_followed"]
        framed(rgb[v], r, title, sub + "   [video frame]").save(os.path.join(out, "frames", "v%04d.png" % v))
        res = r["res"]
        pic = res[:, 81:559]                  # the picture's Cb columns
        sd = 1.4826 * np.median(np.abs(pic - np.median(pic)))   # robust spread: the plane does not set the scale
        lim = 3 * sd
        g = to_grey(res, lim if lim > 0 else 1)
        g = np.repeat(np.repeat(g, 2, 0), 2, 1)
        note = "   [Cb residual, 2x" + (", one-sided window" if r["one_sided"] else "") + "]"
        framed(np.stack([g] * 3, -1), r, title, sub + note).save(os.path.join(out, "residual", "v%04d.png" % v))

    # strips side by side
    S = 3                                     # crop 32 x 360 -> 32 x 1080 (3x in y: the same scale as in x)
    cw, gap, top, lab, left = 32, 6, 104, 40, 150
    n = len(vs)
    width = left + n * (cw + gap) + 30 + cw + 20
    height = top + 3 * (360 * S + lab) + 20
    img = Image.new("RGB", (width, height), (24, 24, 24))
    d = ImageDraw.Draw(img)
    d.text((12, 8), "One grain strip followed through the drone video (start: video frame %d, strip %d; grain frame = "
           "video frame + %d). Each column is one frame; the frames are 32 apart." % (a.frame, a.strip, a.offset),
           fill=(255, 255, 255), font=font(16, True))
    f13 = font(13)
    fo, fx, la = summary["followed"], summary["fixed"], summary["later"]
    d.text((12, 32), "Cb residual (frame minus the mean of the 8 frames before and the 8 after); each strip scaled to "
           "its own spread. The column at the right is the mean of the row, on one scale for all three rows: strips "
           "that share a pattern keep it, unrelated strips average out to grey.", fill=(200, 200, 200), font=f13)
    d.text((12, 52), "Row 1, the strip the rule gives: two of its strips match at %+.3f on average; each matches the "
           "mean of the others at %+.3f." % (fo[0], fo[1]), fill=(200, 200, 200), font=f13)
    d.text((12, 72), "Row 2, no swap (strip %d in every frame): %+.3f between two strips, %+.3f against row 1.   "
           "Row 3, row 1's boxes 16 frames later (another grain picture): %+.3f within the row, %+.3f against row 1."
           % (fixed, fx[0], fx[1], la[0], la[1]), fill=(200, 200, 200), font=f13)

    def column(arr, x, y, scaled=True):
        z = (arr - arr.mean()) / (arr.std() or 1) if scaled else arr
        g = to_grey(z, 2.5 if scaled else 1.5)
        img.paste(Image.fromarray(np.repeat(g, S, 0)), (x, y))

    names = (("followed", "1. followed strip\n(the rule's box)"),
             ("fixed", "2. no swap:\nstrip %d in\nevery frame" % fixed),
             ("later", "3. 16 frames later:\nrow 1's boxes,\nother grain"))
    for row_i, (k, name) in enumerate(names):
        y = top + row_i * (360 * S + lab)
        d.multiline_text((10, y + 360 * S / 2), name, fill=(255, 255, 255), font=font(13, True), anchor="lm")
        for i, v in enumerate(vs):
            x = left + i * (cw + gap)
            column(crops[k][v], x, y)
            s_lab = fixed if k == "fixed" else by_v[v]["strip"]
            d.text((x + cw / 2, y + 360 * S + 4), str(v + 16 if k == "later" and v + 16 <= LAST else v),
                   fill=(220, 220, 220), font=font(10), anchor="mt")
            d.text((x + cw / 2, y + 360 * S + 18), "s%d" % s_lab, fill=(255, 90, 90), font=font(10), anchor="mt")
        xa = left + n * (cw + gap) + 30
        # the mean of the row's strips (each first scaled to its own spread), on one fixed scale for all rows:
        # strips that share a pattern keep it; unrelated strips average out towards plain grey
        column(np.mean([(crops[k][v] - crops[k][v].mean()) / (crops[k][v].std() or 1) for v in vs], 0), xa, y,
               scaled=False)
        d.text((xa + cw / 2, y + 360 * S + 4), "mean", fill=(255, 255, 255), font=font(10, True), anchor="mt")
    img.save(os.path.join(out, "strips.png"))

    grid_overlay(os.path.join(out, "grid_overlay.png"))
    for sub in ("frames", "residual"):
        make_video(os.path.join(out, sub), os.path.join(out, sub + ".mp4"), a.fps)
    card(crops["followed"], vs, by_v, summary, a, fixed, os.path.join(out, "card.png"))
    still_video(os.path.join(out, "card.png"), os.path.join(out, "card.mp4"), a.card_seconds)
    join_videos([os.path.join(out, k + ".mp4") for k in ("frames", "residual", "card")],
                os.path.join(out, "both.mp4"))
    os.remove(os.path.join(out, "card.mp4"))

    keys = ["video_frame", "grain_frame", "block", "strip", "x_from", "x_to", "where", "match_followed",
            "match_fixed", "match_later", "one_sided"]
    with open(os.path.join(out, "follow.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("%+.3f" % r[k]) if k.startswith("match_") and k in r else r.get(k, "") for k in keys})
    for r in rows:
        print("frame %4d  grain %4d  block %2d  strip %2d  x %7.1f-%7.1f  %-10s %s" % (
            r["video_frame"], r["grain_frame"], r["block"], r["strip"], r["x_from"], r["x_to"], r["where"],
            "  ".join("%s %+.3f" % (k[6:], r[k]) for k in ("match_followed", "match_fixed", "match_later") if k in r)))
    print("strips in the picture: %d" % len(vs))
    for k, (within, against, cnt) in summary.items():
        print("%-9s within the row %+.3f   against row 1 (mean of the others) %+.3f   n %d" % (k, within, against, cnt))

if __name__ == "__main__":
    main()
