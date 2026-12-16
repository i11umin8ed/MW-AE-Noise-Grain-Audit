"""Make results/noise_side_by_side.png: the same area of Add Grain's noise picture from the 2014 plug-in, the 2027
plug-in and Mick West's code, side by side, with the same area from the wrong frame as a control.

  python3 tools/make_figure.py

Reads results/noise_2014.npy and results/noise_2027.npy (saved by tools/aex_harness/aex_check.py --picture; their
SHA-256 is checked against the JSON results) and computes Mick West's values with tools/addgrain_noise.py.
Needs numpy and Pillow.

Random noise always looks alike to the eye, so the figure does not rely on looks alone. Its bottom row shows each
picture minus the 2014 plug-in's, at the same brightness scale: flat grey means no difference. The wrong frame
looks just as "similar" in the top row, and the bottom row shows that it is not the same.
"""
import hashlib
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import addgrain_noise as gen  # noqa: E402

RESULTS = os.path.join(ROOT, "results")
SCALE = 64.0          # brightness: 128 + value x 64 (the noise has a spread of about 1, so 95 % of it fits)
ZOOM_PIXELS = 16      # the enlarged corner, in noise pixels
GAP, MARGIN = 14, 24


def load_picture(build):
    with open(os.path.join(RESULTS, "aex_check_%s.json" % build)) as fh:
        info = json.load(fh)["picture"]
    values = np.load(os.path.join(RESULTS, info["file"]))
    if hashlib.sha256(np.ascontiguousarray(values, np.float32).tobytes()).hexdigest() != info["sha256_of_values"]:
        raise SystemExit("%s is not the picture that the %s run saved" % (info["file"], build))
    return info, values.astype(np.float64)


def to_image(values):
    return Image.fromarray(np.clip(np.rint(128.0 + values * SCALE), 0, 255).astype(np.uint8), "RGB")


def enlarged(values, size):
    corner = values[:ZOOM_PIXELS, :ZOOM_PIXELS]
    return to_image(corner).resize((size, size), Image.NEAREST)


def font(size, bold=False):
    path = "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if bold else "")
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def describe(diff):
    biggest = float(np.abs(diff).max())
    if biggest == 0.0:
        return "identical: difference 0"
    if biggest < 1e-3:
        return "largest difference %.7f" % biggest
    return "typical difference %.1f" % float(np.abs(diff).mean())


def main():
    info14, p14 = load_picture("2014")
    info27, p27 = load_picture("2027")
    keys = ("frame_index", "random_seed", "x", "y", "width", "height")
    if any(info14[k] != info27[k] for k in keys):
        raise SystemExit("the two saved pictures are of different areas")
    f, s, x, y, w, h = (info14[k] for k in keys)
    mw = gen.raw_noise(f, s, x, y, w, h, 3).astype(np.float64)
    wrong = gen.raw_noise(f + 1, s, x, y, w, h, 3).astype(np.float64)

    columns = [("Adobe plug-in, 2014", p14), ("Adobe plug-in, 2027", p27), ("Mick West's code", mw),
               ("Control: Mick West's code,", wrong)]
    sub = ["After Effects CC 12.2.1", "After Effects 2027", "addgrain_noise.py", "wrong frame (%d) on purpose" % (f + 1)]

    title_f, head_f, small_f = font(22, True), font(15, True), font(13)
    panel = w
    width = MARGIN * 2 + 4 * panel + 3 * GAP
    row_label_h, head_h, cap_h = 26, 44, 22
    top = 102
    rows_y = []
    yy = top + head_h
    for _ in range(3):
        rows_y.append(yy + row_label_h)
        yy += row_label_h + panel + cap_h
    height = yy + 48
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)

    d.text((MARGIN, 16), "Add Grain noise from Adobe's plug-in and from Mick West's code", font=title_f, fill="black")
    d.text((MARGIN, 48), "Frame %d, Random Seed %d: pixels %d-%d across and %d-%d down of a 1280 x 720 picture."
           % (f, s, x, x + w - 1, y, y + h - 1), font=small_f, fill="black")
    d.text((MARGIN, 66), "Red, green and blue show the noise of each colour, before Add Grain blurs, colours and "
                         "blends it into the image.", font=small_f, fill="black")

    xs = [MARGIN + i * (panel + GAP) for i in range(4)]
    for i, (name, _) in enumerate(columns):
        d.text((xs[i], top), name, font=head_f, fill="black")
        d.text((xs[i], top + 20), sub[i], font=small_f, fill="black")

    labels = ["The noise picture (%d x %d pixels)" % (w, h),
              "Top-left %d x %d pixels, enlarged" % (ZOOM_PIXELS, ZOOM_PIXELS),
              "Each picture minus the 2014 plug-in's, same brightness scale: flat grey means no difference"]
    for r in range(3):
        d.text((MARGIN, rows_y[r] - row_label_h + 4), labels[r], font=head_f, fill="black")

    for i, (_, values) in enumerate(columns):
        img.paste(to_image(values), (xs[i], rows_y[0]))
        img.paste(enlarged(values, panel), (xs[i], rows_y[1]))
        if i == 0:
            d.rectangle([xs[i], rows_y[2], xs[i] + panel - 1, rows_y[2] + panel - 1], outline="black")
            d.text((xs[i] + 12, rows_y[2] + panel // 2 - 10), "(the reference)", font=small_f, fill="black")
        else:
            diff = values - p14
            img.paste(to_image(diff), (xs[i], rows_y[2]))
            d.text((xs[i], rows_y[2] + panel + 4), describe(diff), font=small_f, fill="black")

    d.text((MARGIN, height - 30), "Made by tools/make_figure.py from results/noise_2014.npy, results/noise_2027.npy "
                                  "(saved by tools/aex_harness/aex_check.py) and tools/addgrain_noise.py.",
           font=small_f, fill=(90, 90, 90))
    out = os.path.join(RESULTS, "noise_side_by_side.png")
    img.save(out, optimize=True)
    print("wrote", os.path.relpath(out, ROOT))
    for (name, values) in columns[1:]:
        print("  %s minus 2014: %s" % (name.rstrip(","), describe(values - p14)))


if __name__ == "__main__":
    main()
