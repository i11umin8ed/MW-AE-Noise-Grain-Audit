# MW-AE-Noise-Grain-Audit

We extracted Adobe's Add Grain plug-in (`AddGrain.aex`) from two versions of After Effects, 2014 and 2027, and ran
it directly from code. We then compared its output with the main functions of Mick West's
[`addgrain_noise.py`](https://github.com/MickWest/MH370-Noise-Generator/blob/main/tools/addgrain_noise.py).

The 2014 plug-in comes from Adobe's own update installer for After Effects CC 12.2.1. The 2027 plug-in comes from an
After Effects 2027 installation. In the table below, the two plug-in columns come from Adobe's own code, and the last
column comes from Mick West's Python.

## Side by side

| Function | Input | Adobe plug-in, 2014 | Adobe plug-in, 2027 | Mick West's code | Same? |
|---|---|---|---|---|---|
| Uniform random numbers (`ran2_many`) | seed 16777473, value 1 | 0.422771 | 0.422771 | 0.422771 | yes |
|  | seed 16777473, value 2 | 0.702999 | 0.702999 | 0.702999 | yes |
|  | seed 16777473, value 3 | 0.113349 | 0.113349 | 0.113349 | yes |
|  | seed 16777473, value 4 | 0.202356 | 0.202356 | 0.202356 | yes |
|  | seed 16777473, value 5 | 0.393311 | 0.393311 | 0.393311 | yes |
| Gaussian random numbers (`gauss_many`) | seed 16777473, value 1 | -0.324691 | -0.324691 | -0.324691 | yes |
|  | seed 16777473, value 2 | 0.853460 | 0.853460 | 0.853460 | yes |
|  | seed 16777473, value 3 | -0.123788 | -0.123788 | -0.123788 | yes |
|  | seed 16777473, value 4 | -0.095292 | -0.095292 | -0.095292 | yes |
|  | seed 16777473, value 5 | -0.032072 | -0.032072 | -0.032072 | yes |
| Noise picture, red, green, blue (`raw_noise`) | frame 0, Random Seed 0, pixel (0, 0) | -0.649383, 1.706920, -0.247576 | -0.649383, 1.706920, -0.247576 | -0.649383, 1.706920, -0.247576 | yes |
|  | frame 0, Random Seed 0, pixel (1, 0) | -0.190584, -0.064145, 0.287105 | -0.190584, -0.064145, 0.287105 | -0.190584, -0.064145, 0.287105 | yes |
|  | frame 0, Random Seed 0, pixel (2, 0) | -0.778963, 0.145255, 0.279638 | -0.778963, 0.145255, 0.279638 | -0.778963, 0.145255, 0.279638 | yes |
|  | frame 36, Random Seed 7, pixel (640, 360) | 0.998387, 0.193905, 1.981672 | 0.998387, 0.193905, 1.981672 | 0.998387, 0.193905, 1.981672 | yes |

**All three columns agree to the 6 decimal places shown.**
- At full precision, saved in [`results/`](results/), the uniform random numbers are identical to the last digit.
- The Gaussian and noise values differ by less than 0.0000004 anywhere in the tests. That is a matter of
  precision: the plug-in calculates with 32-bit numbers (about 7 significant digits), and Mick West's Python
  finishes the calculation with 64-bit numbers (about 16).

What the rows are:
- **Uniform random numbers:** the random-number generator at the heart of Add Grain (`ran2`, from the book
  *Numerical Recipes*). It starts from a seed. Seed 16777473 is the one Add Grain uses for the top-left corner of
  frame 0 when Random Seed is 0.
- **Gaussian random numbers:** the uniform numbers turned into bell-curve values, which are what the grain is made
  of.
- **Noise picture:** the grain value for the red, green and blue of a pixel. This is before Add Grain blurs the
  grain, colours it and blends it into the image. The values are the Gaussian numbers doubled: pixel (0, 0) is
  Gaussian values 1 to 3 times 2.

These are a few samples. The tests below compare hundreds of thousands of values. `tools/readme_table.py` makes this
table from the saved results.

## Seeing it

The same 256 × 256 pixel area of the noise picture from each source, frame 36 with Random Seed 0:

![Add Grain noise from the 2014 and 2027 plug-ins and from Mick West's code, side by side, with a wrong-frame control](results/noise_side_by_side.png)

**How to read it:**
- **Top row:** the noise picture from each source.
- **Middle row:** the top-left 16 × 16 pixels, enlarged. Every pixel of the 2014 plug-in, the 2027 plug-in and Mick
  West's code is the same.
- **Bottom row:** each picture minus the 2014 plug-in's. Flat grey means no difference.

Random noise always looks alike at a glance, so the right-hand column is a control: Mick West's code given the wrong
frame (37) on purpose. In the top row it looks just as similar. The enlarged pixels and the difference show that it
is not the same.

The 2014 and 2027 plug-ins gave the same picture, bit for bit: the saved values have the same SHA-256. Mick West's
code differs from them by at most 0.0000004, the 32-bit against 64-bit precision explained above.

## Full test results

| Test | After Effects CC 12.2.1 (January 2014) | After Effects 2027 (27.0.1.10) |
|---|---|---|
| A: uniform random numbers (`ran2`), 98,000 values | identical, bit for bit | identical, bit for bit |
| B: Gaussian random numbers, 47,040 values | all within 1.45 × 10⁻⁷ | all within 1.45 × 10⁻⁷ |
| C: the noise picture, 301,140 values in 152 rectangles | all within 3.8 × 10⁻⁷ | all within 3.8 × 10⁻⁷ |
| C control: the model given the wrong frame on purpose (the next frame index), so it should match nowhere | 0 of 301,140 values match, as expected | 0 of 301,140 values match, as expected |

- **The two builds agree with each other.** Each run prints a SHA-256 fingerprint of the plug-in's uniform and
  Gaussian values, and the 2014 and 2027 fingerprints are identical.
- **The control row checks the test itself.** If the comparison were too loose, any grain-like numbers would pass,
  including the wrong frame's. None do, so the match in test C depends on the exact frame and seed.
- **Test C** covers frame indices 0, 5, 36, 37 and 1030 and Random Seed 0 and 7. Its rectangles start at the edge
  of a 32-pixel strip or inside one, and include blocks of 16 and 9 rows.
- **The small differences in B and C** come from precision, not from a different method. The plug-in calculates
  in 32-bit floating point, and `gauss_many` finishes in 64-bit.
  - A 32-bit copy of the plug-in's arithmetic (`model32` in `aex_check.py`) matches the plug-in exactly. All 47,040
    Gaussian values match when the logarithm is the 64-bit log rounded to 32 bits, and 46,887 when it is Linux's
    `logf`.
  - The plug-in calls Windows' `logf`, which this harness replaces with a stand-in. The choice of stand-in changes
    the last bit of a few values. It makes no difference to the comparison with Mick West's code: the largest
    difference is 1.45 × 10⁻⁷ either way.

The full output of each run is in [`results/`](results/): the printed run (`run_2014.txt`, `run_2027.txt`) and the
numbers as JSON (`aex_check_2014.json`, `aex_check_2027.json`). The JSON files also hold the sample values of the
side-by-side table at full precision.

## What runs and what is only read

**Adobe's code that runs:**
- **Both builds:** the generator's setSeed, uniform and Gaussian routines.
- **2027:** the routine that fills one row of the noise picture.
- **2014:** the noise is made the way a real render makes it:
  - a `NoiseNode` comes from the plug-in's own factory, called with the values the plug-in's grain builder uses
    (offset 0, gain 2, Gaussian noise);
  - the node draws with its own render method into an `ImageLib_ImageBuffer`, the plug-in's own float image buffer,
    made and destroyed by the buffer's own constructor and destructor;
  - the plug-in's own setter installs the memory callbacks and its own clearer removes them.

**What the harness supplies in place of Windows and After Effects:**
- logf, sqrt, sqrtf, expf, clock, GetTickCount, and C++ `new` and `delete`, from the Linux C library.
- For 2014: the memory callbacks (plain memory), the buffer's format (12 bytes per pixel, 3 float values, no alpha),
  and the rectangle to fill.

Any other function the plug-in tried to call would stop the program. The run prints how many times each stand-in was
called.

**Only read from the machine code, not run:**
- The addresses of the routines. Each one's opening bytes are checked in memory before anything is called.
- The fields listed in the comments of [`aex_loader.c`](tools/aex_harness/aex_loader.c).
- Which buffer a real render hands the noise node: the plug-in's chain of nodes was read, not run.

**Not tested here:**
- How After Effects turns layer time, Random Seed and Animation Speed into the node seed.
- The later stages: blur, colour and blend. `tools/check_render.py` in the MH370-Noise-Generator repository tests
  those against renders.

None of the plug-in's start-up code runs: no DllMain, no C runtime start-up, no After Effects host. Nothing in
Adobe's code is changed.

## Running it

You need an x86-64 Linux machine, a C compiler (`cc`), Python 3 and numpy. On Debian or Ubuntu:

```bash
sudo apt install build-essential python3-numpy
```

You also need your own copy of the plug-in. None is included here.

- **2027:** `AddGrain.aex` from the plug-ins folder of an After Effects 2027 installation on Windows.
- **2014:** Adobe's update installer `AfterEffects_CC_12_2_1_ftr.zip`, from
  `https://download.adobe.com/pub/adobe/aftereffects/win/12.x/`
  (SHA-256 `a1e82de3159d4127cbf403af06026a47a2ebe80e6028ee2704efcef01e37adb5`). The plug-in is the entry named `2404`
  inside `payloads/AdobeAfterEffects12AllTrial-290114002808/Assets1_1.zip`. Extract it as a file; don't run the
  installer.

  ```bash
  unzip -p AfterEffects_CC_12_2_1_ftr.zip payloads/AdobeAfterEffects12AllTrial-290114002808/Assets1_1.zip > Assets1_1.zip
  ```

  ```bash
  unzip -p Assets1_1.zip 2404 > AddGrain.aex
  ```

Then run the check on either file:

```bash
python3 tools/aex_harness/aex_check.py /path/to/AddGrain.aex --json results/aex_check.json
```

To remake the README's table and figure from your own runs, save each build's results and noise picture under the
names in `results/`, then run the two scripts. The figure needs Pillow (`sudo apt install python3-pil`).

```bash
python3 tools/aex_harness/aex_check.py /path/to/2014/AddGrain.aex --json results/aex_check_2014.json --picture results/noise_2014.npy
```

```bash
python3 tools/aex_harness/aex_check.py /path/to/2027/AddGrain.aex --json results/aex_check_2027.json --picture results/noise_2027.npy
```

```bash
python3 tools/readme_table.py
```

```bash
python3 tools/make_figure.py
```

The harness recognises the two builds above by their SHA-256:

| Build | SHA-256 of `AddGrain.aex` |
|---|---|
| 2014 | `3cd53e33be74cb9d5e04ded41b3cdf986b2ccb6ccb4ccceefd3bb1c0754c55a5` |
| 2027 | `70559d55b4e593f1419297ba9e6e5b0caf914e0590ac0977cc55ace62e8d34e0` |

For another build, pass the routine addresses with `--routines`. The byte check is then skipped.

## Files

| Path | What it is |
|---|---|
| [`tools/aex_harness/aex_loader.c`](tools/aex_harness/aex_loader.c) | Loads the plug-in into memory the way Windows would, provides the stand-ins, and calls the plug-in's routines with the Windows x64 calling convention. |
| [`tools/aex_harness/aex_check.py`](tools/aex_harness/aex_check.py) | Compiles the loader, runs tests A, B and C, and prints and saves the results. |
| [`tools/addgrain_noise.py`](tools/addgrain_noise.py) | The model under test: Mick West's file, copied unchanged from the MH370-Noise-Generator repository (SHA-256 `9894d4812fbc02b7989039e0e3db5930e259d6495578895e13b4b35c40635304`). |
| [`LICENSE-MH370-Noise-Generator`](LICENSE-MH370-Noise-Generator) | The licence of that repository, which covers `tools/addgrain_noise.py` (MIT, copyright Mick West). |
| [`tools/readme_table.py`](tools/readme_table.py) | Makes the side-by-side table from the saved results. |
| [`tools/make_figure.py`](tools/make_figure.py) | Makes the side-by-side figure, `results/noise_side_by_side.png`. |
| [`results/`](results/) | The runs on the 2014 and 2027 builds, including each build's noise picture (`noise_2014.npy`, `noise_2027.npy`) and the figure. |

## Adobe's software

This repository contains no Adobe code, no copy of the plug-in, and no disassembly. The harness reads the plug-in
from a path you give it when it runs. Adobe's licence terms restrict reverse engineering, so check them before you run
or publish anything based on the plug-in.

Adobe, After Effects and Grain Surgery are trademarks of their owners. This repository is not affiliated with or
endorsed by Adobe or by Mick West.
