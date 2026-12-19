# Following one Add Grain strip through the drone video

This folder holds a version of the strip test that you can check by eye.

It picks one strip of the grain in the MH370 drone video. Then it works out where Adobe After Effects' Add Grain
effect would put that same grain in every later frame that reuses it, and draws a red box there. If the rule is right,
the boxed strips all carry the same grain pattern. They do.

The test uses no noise generator and fits nothing: it only compares the video's frames with each other. Three things
are put in:

- the strip-order rule from Mick West's `docs/ALGORITHM.md`;
- the frame offset: grain frame = video frame + 36;
- the strip grid: strips 21.33 pixels wide, counted from the left edge of the frame.

![The followed strip in 43 frames, side by side](follow_frame0_strip41/card.png)

*Each column is the red-boxed strip of one frame, 32 frames after the one before. The light and dark horizontal bands
line up from column to column. At the right is the mean of all 43 columns, which keeps the bands.*

## The result in brief

The default run starts from strip 41 of video frame 0. The rule then gives one strip in each of 47 frames:
0, 32, 64 … 1472. In 43 of them the strip is inside the picture. In the other four it is at the edge of the picture or
in a black bar, where there is no grain, so they are left out.

| Row of [`strips.png`](follow_frame0_strip41/strips.png) | Two strips of the row match at | Each strip matches the mean of row 1's other strips at |
|---|---|---|
| 1. The strip the rule gives | **+0.353** | **+0.585** |
| 2. No swap: strip 41 in every frame | −0.007 | +0.014 |
| 3. Row 1's boxes, 16 frames later | +0.349 | +0.051 |

The numbers are correlations: +1 is the same pattern, 0 is unrelated. "Two strips match at" is the mean over every pair
of strips in the row (903 pairs for 43 strips).

- **The strips the rule picks share a pattern.** The size of the match, +0.353, is close to what Mick West's strip test
  reports for the same video (+0.335, measured over all strips of frames exactly 32 apart, in `docs/STRIP_TEST.md`).
  The match against the mean is higher, +0.585. The mean of 42 strips keeps their shared pattern and averages away
  most of the rest.
- **Without the swap there is nothing.** Row 2 watches strip 41 in every frame and finds no match.
- **The bands are not fixed in the video.** Row 3 takes the frames 16 later, which use another of the 32 grain
  pictures. Its strips line up with each other, but with other bands, and they do not match row 1. If the bands were
  something fixed in the video at those heights, row 3 would match row 1.
- **It is not a lucky start.** Every start frame from 0 to 31 (each a different grain picture) gives a match of +0.26
  to +0.44, and the no-swap control stays at about 0. See [Checks](#checks).
- **The offset matters.** Moving the offset puts the boxes in the wrong places, and the match falls. See
  [Checks](#checks).

## What the rule says

Add Grain draws its grain in vertical strips 32 pixels wide, in the 1920 × 1080 frame it was made for. This copy of
the video is 1280 × 720, so a strip is 21.33 pixels wide. The 60 strips are counted from the left edge of the frame
(x = 0): strip *c* covers x from *c* × 21.33 to (*c* + 1) × 21.33.

The effect has 32 grain pictures:

- **Phase.** Grain frame G (video frame + 36) uses picture G mod 32, called the *phase* here. So the same picture
  comes back every 32 frames.
- **Block.** A *block* is a run of 32 grain frames that starts at a multiple of 32: block = G ÷ 32, rounded down.
- **Key.** When a picture comes back in the next block, its strips are in another order. The grain of strip *c* in
  block *b* is set by a *key*: key = (*c* + 8) XOR *b*. (XOR is the bitwise exclusive-or of two whole numbers.) So
  the grain with a given key is in strip (key XOR *b*) − 8 of block *b*.

**A worked example.** Video frame 0 is grain frame 36: phase 4, block 1. Its strip 41 has key (41 + 8) XOR 1 = 48.
Video frame 480 is grain frame 516: also phase 4, but block 16. Key 48 is now in strip (48 XOR 16) − 8 = 32 − 8 = 24.
So the grain of strip 41 in frame 0 should be in strip 24 of frame 480.

**The picture and the black bars.** The video's picture is 4:3, at x 160 to 1119, with flat black bars on both sides.
The bars carry no grain: they are flat black in every frame, so there is nothing to compare. Strips 8 to 51 are fully
inside the picture, strips 7 and 52 straddle its edges, and strips 0–6 and 53–59 are in the bars. The comparisons use
only strips 8 to 51. Open [`grid_overlay.png`](follow_frame0_strip41/grid_overlay.png) over any frame to see the grid.

## The strip's path

| Video frames | Strip | Where |
|---|---|---|
| 0, 32 … 320 | 41, 42 … 51: one strip to the right every 32 frames | in the picture |
| 352 | 52 | across the picture's right edge: left out |
| 384, 416, 448 | 53, 54, 55 | in the right-hand black bar: left out |
| 480 … 960 | 24, 25 … 39 | in the picture. The jump from 55 to 24 is the reshuffle at grain frame 512 |
| 992 … 1472 | 8, 9 … 23 | in the picture. The jump from 39 to 8 is the reshuffle at grain frame 1024 |

Other strips take other paths. Some jump at every block; this one happens to step one strip at a time between its two
big jumps, which makes it easy to follow.

## What to look at

- **[`both.mp4`](follow_frame0_strip41/both.mp4)** (57 s):
  - 0:00–0:23.5: the 47 frames with the red box, at two frames a second;
  - 0:23.5–0:47: the same frames in the grain view;
  - 0:47–0:57: the montage card above.
- **[`residual/`](follow_frame0_strip41/residual)**: the grain view, one PNG per frame. This is the Cb (blue-difference)
  colour plane with the picture taken out: each frame minus the mean of the 8 frames before it and the 8 after it. What
  is left is mostly grain, which is why the strip test works in this plane. Moving things leave bright and dark
  smears, such as the plane in frame 512.
- **[`frames/`](follow_frame0_strip41/frames)**: the video frames themselves, with the same box. The grain is faint in
  these.
- **[`strips.png`](follow_frame0_strip41/strips.png)**: the boxed strip cut out of every frame, at full size, with the
  two control rows. Look for horizontal bands that line up across row 1, and compare the three mean columns at the
  right. They are drawn on one scale, so strips that share a pattern keep it and unrelated strips average out to grey.
  Row 2's mean is close to plain grey.
- **[`follow.csv`](follow_frame0_strip41/follow.csv)**: every frame's grain frame, block, strip, x range and match
  numbers. `match_followed` is the strip against the mean of row 1's other strips. `match_fixed` and `match_later` are
  rows 2 and 3 against that same mean.

### Where it is weak

Nine of the 43 strips match the mean of the others at less than +0.25:

| Frame | 224 | 608 | 672 | 736 | 768 | 1120 | 1152 | 1184 | 1280 |
|---|---|---|---|---|---|---|---|---|---|
| Match | +0.07 | +0.18 | +0.23 | +0.16 | −0.01 | +0.12 | +0.19 | −0.01 | +0.14 |

Frames 1120 to 1184 fall in frames 1052–1211. `docs/STRIP_TEST.md` finds the repeat weak there too: the picture moves
fast, and the residual still holds much of it. The other weak frames are not looked into here.

## Checks

### Every start frame from 0 to 31

Start frames 0 to 31 each have a different phase, so each run follows a different one of the 32 grain pictures. All
runs use strip 41 and offset 36:

| | Lowest | Mean | Highest |
|---|---|---|---|
| Row 1: two strips match at | +0.258 | +0.333 | +0.436 |
| Row 1: each strip against the mean of the others | +0.495 | +0.565 | +0.651 |
| Row 2 (no swap): two strips match at | −0.008 | +0.001 | +0.018 |
| Row 2 against row 1's mean | −0.057 | +0.003 | +0.051 |
| Row 3 (16 frames later) against row 1's mean | −0.168 | −0.001 | +0.195 |

Each line comes from the summary that the script prints at the end of a run. To repeat it, run the script with
`--frame 1`, `--frame 2` and so on up to `--frame 31`.

### Wrong offsets

The offset decides two things: where each block begins, and what number each block gets.

| Offset | Row 1, two strips match at (mean of the 32 start frames) | Lowest of the 32 |
|---|---|---|
| **36** | **+0.333** | **+0.258** |
| 35 | +0.327 | +0.242 |
| 37 | +0.326 | +0.187 |
| 4 (block numbers 1 lower) | +0.134 | +0.077 |
| 68 (block numbers 1 higher) | +0.147 | +0.076 |
| 100 (block numbers 2 higher) | +0.101 | +0.046 |

- **Offsets 35 and 37** move every block's start by one frame. That changes the boxes for only one of the 32 start
  frames, and it is the one that suffers:
  - At offset 36, video frames 27 and 28 are on either side of a block's start (grain frames 63 and 64).
  - Offset 35 puts frame 28 in the wrong block, and its match falls from +0.436 to +0.242
    (`--frame 28 --offset 35`).
  - Offset 37 puts frame 27 in the wrong block, and its match falls from +0.397 to +0.187
    (`--frame 27 --offset 37`).

  So this test alone puts the block starts where offset 36 puts them.
- **Offsets 4, 68 and 100** keep the block starts but number the blocks differently, and the match falls to a third
  or less. It does not fall to 0, because XOR with nearby block numbers often gives the same strip. For example,
  2 XOR 4 and 3 XOR 5 are both 6, so many boxes still land on the right strips.

## How to run it

You need:

- Python 3 with numpy and Pillow (`pip install numpy pillow`);
- FFmpeg 5.1 or newer, with libx264, on your PATH;
- the drone video: `videos/drone.mp4` from Mick West's MH370-Noise-Generator repository. Check that you have the same
  file: its SHA-256 is `f11499cc30c23b6ab3cc3284bf601597c16f243e828b55d93a039fbecc07d251` (1280 × 720, 24 frames a
  second, 3,282 frames; `docs/SOURCES.md` there lists the same hash).

Then, from this folder:

```bash
python3 strip_follow.py ../../videos/drone.mp4
```

This makes `follow_frame0_strip41/` in the current folder. It took about 11 seconds and 2.4 GB of memory here (Linux,
Python 3.12.3, numpy 1.26.4, Pillow 10.2.0, FFmpeg 6.1.1), and the folder is about 38 MB. Without the DejaVu fonts
(found on most Linux systems), the labels use Pillow's own font.

| Option | Default | What it does |
|---|---|---|
| `--frame N` | 0 | The video frame to start from (0–1488) |
| `--strip C` | 41 | The strip in that frame (0–59, counted from the left edge of the frame) |
| `--offset O` | 36 | Grain frame = video frame + O. Other values are a control |
| `--out DIR` | `follow_frameN_stripC` | Where to write. `_offsetO` is added to the name when the offset is not 36 |
| `--fps F` | 2 | Boxed frames a second in the videos |
| `--card-seconds S` | 10 | How long `both.mp4` shows the montage card at the end |

For example, strip 54 of frame 0 starts in the black bar and then steps one strip left every 32 frames across the
whole picture:

```bash
python3 strip_follow.py ../../videos/drone.mp4 --frame 0 --strip 54
```

### What it writes

| File | What it is |
|---|---|
| `frames/vNNNN.png` | Each video frame on the path, with the red box, a strip ruler and a caption |
| `residual/vNNNN.png` | The same frames in the grain view, enlarged 2× |
| `strips.png` | The boxed strips side by side: row 1 and the two control rows, each with its mean |
| `card.png` | Row 1 again, drawn at the videos' size (1280 × 800) |
| `frames.mp4`, `residual.mp4` | The two folders of PNGs as videos |
| `both.mp4` | `frames.mp4`, then `residual.mp4`, then `card.png` for `--card-seconds` |
| `grid_overlay.png` | A see-through 1280 × 720 image of the 60 numbered strips, to lay over any frame |
| `follow.csv` | One line per frame on the path |

## How the numbers are made

- **Frames.** FFmpeg decodes frames 0 to 1488 to YUV 4:2:0. The script reads the Cb plane (640 × 360) as it comes from
  the decoder, with no colour conversion. Frames 0–1488 are the range of Mick West's stated strip test. After frame
  1488 the video has replays and black frames.
- **Residual.** Each frame minus the mean of the 8 frames before it and the 8 after it. Within 8 frames of either end,
  the 16 nearest frames on the side that exists are used instead. In the default run that happens twice: path frame 0
  (frames 1–16 are used; `follow.csv` marks it in its `one_sided` column), and frame 1488, row 3's control frame for
  frame 1472 (frames 1472–1487 are used).
- **Strips.** The Cb residual is stretched 3× along x by linear interpolation (640 to 1920 columns), so that a strip
  is exactly 32 columns, as in the strip test. A strip is a crop of 32 × 360.
- **Match.** The Pearson correlation of two crops. "Two strips match at" is the mean over all pairs in a row. "Against
  the mean of row 1's other strips" correlates each crop with the mean of row 1's other crops (each crop first scaled
  to its own spread), then averages over the row. Row 2 leaves out frame 0, where its strip 41 is the same crop as
  row 1's.
- **Controls.**
  - Row 2 keeps the box on the strip where the path starts in the picture (strip 41).
  - Row 3 uses row 1's boxes in the frame 16 later (16 earlier near the end of the range). Sixteen frames is the
    control distance of Mick West's strip test, and neither frame is inside the other's 17-frame window.
  - An earlier version of this tool used the very next frame as a control. That was dropped: the next frame's
    window contains the frame itself, which pushes the control below 0.
- **Pictures.**
  - **Grain-view frames:** grey at ±3 times a robust spread (1.4826 × the median absolute deviation over the
    picture's columns), so that a bright moving object does not wash out the grain, then enlarged 2× without
    smoothing.
  - **`strips.png`:** each crop is drawn at ±2.5 times its own standard deviation and enlarged 3× in height, so the
    strip keeps its shape. The mean columns use one fixed scale (±1.5).
  - **`card.png`:** the same, resized to 18 × 607 pixels per strip.
- **Videos.** H.264 (libx264, CRF 12, YUV 4:2:0), 24 frames a second, each PNG held for 1/fps seconds. They are
  compressed copies, made for viewing only. Measure with the PNGs or the original video.

## What this test shows, and what it does not

**It shows** that in the drone video the fine detail of the Cb plane repeats every 32 frames from frame 0 to frame
1488. The strips are moved to the places Add Grain's rule gives. No generator and no fitted filter are involved.

**It does not show, on its own:**

- **That the grain came from Adobe's code.** The rule is Mick West's description of Add Grain. The separate audit
  [MW-AE-Noise-Grain-Audit](https://github.com/i11umin8ed/MW-AE-Noise-Grain-Audit) runs Adobe's own Add Grain plug-in
  code and finds that Mick West's model gives the same noise.
- **Where the offset of 36 comes from.** It is taken from Mick West's search over 2,048 offsets
  (`docs/EXPECTED.md`). The wrong-offset checks above show that this test depends on it.
- **That the strips are identical copies.** A match of +0.35 means the strips share a pattern. The rest is
  compression and what is left of the picture.
- **That strip 41 is a neutral choice.** It was chosen because it is inside the picture at frame 0. The check over all
  32 start frames is there for that reason.

## Sources

- Mick West's MH370-Noise-Generator repository: the rule (`docs/ALGORITHM.md`), the strip test
  (`docs/STRIP_TEST.md`), the offset search (`docs/EXPECTED.md`), and the video and its hash (`videos/drone.mp4`,
  `docs/SOURCES.md`).
- [`strip_follow.py`](strip_follow.py): the script that makes everything in this folder.
