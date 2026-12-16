"""Run Add Grain's own routines from the Windows plug-in file (AddGrain.aex) and compare them with
tools/addgrain_noise.py (Mick West's model, from the MH370-Noise-Generator repository).

  python3 tools/aex_harness/aex_check.py /path/to/AddGrain.aex [--json results/aex_check.json]

Needs: an x86-64 Linux machine, a C compiler (cc), numpy. aex_loader.c is compiled into a temporary folder, maps the
plug-in into this process and calls its routines by address with the Windows x64 calling convention. Nothing else
of the plug-in runs (no DllMain, no C runtime start-up, no After Effects host); see aex_loader.c.

The routines (After Effects 2027, 27.0.1.10, found by their constants and calls; addresses relative to the image
base 0x180000000):
  setSeed   0x1ae80  seed > 0 is negated; second state word = 123456789; seed 0 -> clock()
  uniform   0x1a760  ran2 (Numerical Recipes), min(integer x AM, RNMX) as a 32-bit float
  gaussian  0x1a9a0  polar method, logf, factor 0.5 x sqrt(-2 ln r / r), keeps the second value
  row       0x120e0  one row of the noise picture: restarts the generator at each 32-pixel strip with
                     seed = (((y + 256) << 16) + ((x + 256) & 0xFFE0) + 1) XOR node seed, then draw x gain + offset

Known builds (by SHA-256, see KNOWN): After Effects 2027 (27.0.1.10) and After Effects CC 12.2.1 (January 2014),
both Windows x64. In the 2014 build: setSeed 0x175d0, uniform 0x17610, Gaussian 0x17780 (image base 0x400000; seed
0 -> GetTickCount). Its noise comes from NoiseNode objects drawing into the plug-in's own float image buffers; test C
makes both with the plug-in's own code, as a real render does (factory 0x12610, NoiseNode::render 0x132f0,
ImageLib_ImageBuffer constructor 0x24890 and destructor 0x24bf0, memory-callback setter 0x285c0 and clearer 0x285e0;
see aex_loader.c).
Each run prints a SHA-256 fingerprint of the plug-in's values: two builds with the same fingerprint gave the same
values, bit for bit.

Tests:
  A  uniform values, plug-in against ran2_many: must be identical, bit for bit.
  B  Gaussian values, plug-in against gauss_many (64-bit arithmetic) and against a 32-bit model of the plug-in's
     arithmetic. logf is this machine's (the plug-in would call Windows' logf); B is run with two logf stand-ins.
  C  rectangles from the plug-in's own noise routine (2027: the row routine; 2014: a noise node drawing into an
     image buffer, both made by the plug-in's own code) against
     raw_noise (frame index, Random Seed, row, first pixel), with regions that start inside a strip, blocks of rows,
     and a control with the wrong frame index.
Not tested here: how After Effects turns layer time, Random Seed and Animation Speed into the node seed (step 1 of
the rule), and the later stages (blur, color, blend). tools/check_render.py in the MH370-Noise-Generator repository
tests those against renders.
"""
import argparse
import ctypes
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import addgrain_noise as gen  # noqa: E402

KNOWN = {
    "70559d55b4e593f1419297ba9e6e5b0caf914e0590ac0977cc55ace62e8d34e0": {
        "build": "After Effects 2027 (27.0.1.10), Windows x64",
        "routines": {"setSeed": 0x1ae80, "uniform": 0x1a760, "gaussian": 0x1a9a0, "row": 0x120e0},
        # first bytes of each routine, checked in memory before anything is called
        "bytes": {"setSeed": "40534883ec208911488bd948c7410415cd5b07",
                  "uniform": "48895c24084c8bc18b0985c90f8f5e010000f7d9",
                  "gaussian": "40534881eca000000080b98c00000000488bd9",
                  "row": "48895c241848896c242056574154415641574881ec"},
    },
    # From Adobe's update installer AfterEffects_CC_12_2_1_ftr.zip (download.adobe.com/pub/adobe/aftereffects/win/
    # 12.x/, SHA-256 a1e82de3159d4127cbf403af06026a47a2ebe80e6028ee2704efcef01e37adb5), entry 2404 of
    # payloads/AdobeAfterEffects12AllTrial-290114002808/Assets1_1.zip; image base 0x400000.
    "3cd53e33be74cb9d5e04ded41b3cdf986b2ccb6ccb4ccceefd3bb1c0754c55a5": {
        "build": "After Effects CC 12.2.1 (January 2014), Windows x64",
        # The 2014 noise routine is a whole render method, NoiseNode::render (0x132f0). Test C uses it as a real
        # render does: a node from NoiseNode's factory (0x12610, called by the grain builder at 0x51f2 with offset 0,
        # gain 2, Gaussian on) drawing into an ImageLib_ImageBuffer (constructor 0x24890, destructor 0x24bf0), with
        # the host's memory callbacks installed by the plug-in's setter (0x285c0) and removed by its clearer
        # (0x285e0). Its strip seed (0x1341a-0x1342a, 0x13476-0x13484) is (((x + 256) & 0xFFE0) XOR
        # ((y + 256) << 16)) + 1, XOR the node seed: the same value as the rule, because the two parts share no bits
        # and bit 0 is clear.
        "routines": {"setSeed": 0x175d0, "uniform": 0x17610, "gaussian": 0x17780, "row": None,
                     "make_noise": 0x12610, "render": 0x132f0, "buffer_ctor": 0x24890, "buffer_dtor": 0x24bf0,
                     "set_callbacks": 0x285c0, "clear_callbacks": 0x285e0},
        "bytes": {"setSeed": "40534883ec20488bd9891148c7410415cd5b07",
                  "uniform": "8b014c8bc185c07f7db901000000f7d841b92700",
                  "gaussian": "40534881ecb000000080b98c00000000488bd9",
                  "render": "4055565741544155415641574881ec40010000",
                  "make_noise": "40574883ec5048c7442420feffffff48895c246048897424680f29742440",
                  "buffer_ctor": "48894c2408534883ec3048c7442420feffffff4d8bc8488bd9488d0558e80000",
                  "buffer_dtor": "48894c2408534883ec3048c7442420feffffff488bd9488d050be900004889018079180075",
                  "set_callbacks": "488911c78108010000ffffffff488bc148890d213e0200c3",
                  "clear_callbacks": "48c7050d3e020000000000c3"},
    },
}

# The area saved with --picture: frame index 36, Random Seed 0, 256 x 256 pixels from (512, 232) of a 1280 x 720
# picture
PICTURE_AREA = {"frame_index": 36, "random_seed": 0, "x": 512, "y": 232, "width": 256, "height": 256}

F32 = np.ctypeslib.ndpointer(np.float32, flags="C_CONTIGUOUS")
I32 = np.ctypeslib.ndpointer(np.int32, flags="C_CONTIGUOUS")


def build(tmp):
    lib = os.path.join(tmp, "aex_loader.so")
    subprocess.run(["cc", "-O2", "-std=gnu11", "-Wall", "-shared", "-fPIC", os.path.join(HERE, "aex_loader.c"),
                    "-o", lib, "-lm"], check=True)
    c = ctypes.CDLL(lib)
    c.ag_load.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
    c.ag_error.restype = ctypes.c_char_p
    c.ag_base.restype = c.ag_preferred_base.restype = ctypes.c_uint64
    c.ag_peek.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_int]
    c.ag_set_routines.argtypes = [ctypes.c_uint32] * 4
    c.ag_set_logf_mode.argtypes = [ctypes.c_int]
    c.ag_logf_calls.restype = c.ag_clock_calls.restype = ctypes.c_long
    for f in (c.ag_uniform, c.ag_gaussian):
        f.argtypes = [I32, ctypes.c_int, ctypes.c_int, F32]
    c.ag_row.argtypes = [ctypes.c_int32, ctypes.c_int32, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int32,
                         ctypes.c_float, ctypes.c_float, F32]
    c.ag_set_2014.argtypes = [ctypes.c_uint32] * 6
    c.ag_noise_buffer.argtypes = [ctypes.c_int32, ctypes.c_int32, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int32, ctypes.c_float, ctypes.c_float, F32]
    c.ag_mem_counts.argtypes = [ctypes.POINTER(ctypes.c_long)]
    c.ag_new_calls.restype = c.ag_delete_calls.restype = ctypes.c_long
    return c


def tile_seeds(frame, seed, rows, width):
    s = seed ^ frame
    ys = np.asarray(rows)[:, None]
    xs = np.arange(0, width, 32)[None, :]
    return (s ^ (((ys + 256) << 16) | ((xs + 256) & 0xFFE0) | 1)).ravel()


def model32(seeds, n):
    """The plug-in's Gaussian arithmetic in 32-bit steps (as read from its machine code), with ln r taken as the
    64-bit log rounded to 32 bits. Uniform values from ran2_many."""
    out = np.empty((len(seeds), n), np.float32)
    u = gen.ran2_many(seeds, 4 * n + 200)
    for s in range(len(seeds)):
        k, i = 0, 0
        while i < n:
            v1 = np.float32(2.0 * np.float64(u[s, k]) - 1.0)
            v2 = np.float32(2.0 * np.float64(u[s, k + 1]) - 1.0)
            k += 2
            r = np.float32(v2 * v2 + v1 * v1)
            if not (r < np.float32(1.0)) or r == np.float32(0.0):
                continue
            ln = np.float32(np.log(np.float64(r)))
            h = np.float32(np.float32(np.sqrt(np.float64(ln) * -2.0 / np.float64(r))) * np.float32(0.5))
            out[s, i] = np.float32(h * v1)
            if i + 1 < n:
                out[s, i + 1] = np.float32(h * v2)
            i += 2
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("aex", help="AddGrain.aex (Windows x64)")
    ap.add_argument("--routines", help="for another build: setSeed,uniform,gaussian,row addresses (hex, relative "
                                       "to the image base); the byte check is then skipped")
    ap.add_argument("--json", help="also write the results to this file")
    ap.add_argument("--picture", help="also save the plug-in's noise picture for PICTURE_AREA (below) to this .npy "
                                      "file (32-bit floats, rows x columns x red, green, blue), for "
                                      "tools/make_figure.py")
    a = ap.parse_args()

    if platform.machine() not in ("x86_64", "AMD64") or not sys.platform.startswith("linux"):
        sys.exit("this harness runs on x86-64 Linux only")
    raw = open(a.aex, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    known = KNOWN.get(sha)
    print("plug-in: %s\n  SHA-256 %s\n  %s" % (os.path.basename(a.aex), sha, known["build"] if known else "not a known build"))
    if a.routines:
        r = [int(x, 16) if x not in ("", "-") else None for x in a.routines.split(",")]
        routines = dict(zip(("setSeed", "uniform", "gaussian", "row"), r + [None] * (4 - len(r))))
    elif known:
        routines = known["routines"]
    else:
        sys.exit("unknown build: give --routines (see the docstring for how they were found)")
    res = {"file": os.path.basename(a.aex), "sha256": sha, "build": known["build"] if known else None,
           "routines": {k: (hex(v) if v is not None else None) for k, v in routines.items()},
           "numpy": np.__version__,
           "machine": platform.platform()}

    with tempfile.TemporaryDirectory() as tmp:
        c = build(tmp)
        imports = ctypes.create_string_buffer(4096)
        if c.ag_load(a.aex.encode(), imports, len(imports)):
            sys.exit("load failed: " + c.ag_error().decode())
        print("  mapped at 0x%x (preferred 0x%x); imports provided: %s" % (
            c.ag_base(), c.ag_preferred_base(), ", ".join(imports.value.decode().split())))
        if known and not a.routines:
            for name, hexbytes in known["bytes"].items():
                want = bytes.fromhex(hexbytes)
                got = ctypes.create_string_buffer(len(want))
                c.ag_peek(routines[name], got, len(want))
                if got.raw != want:
                    sys.exit("the code at %s (0x%x) is not what was read; stopping" % (name, routines[name]))
            print("  code at the %d addresses checked against the bytes that were read" % len(known["bytes"]))
        c.ag_set_routines(routines["setSeed"], routines["uniform"], routines["gaussian"], routines["row"] or 0)
        if routines.get("render"):
            c.ag_set_2014(*(routines[k] for k in ("make_noise", "render", "buffer_ctor", "buffer_dtor",
                                                  "set_callbacks", "clear_callbacks")))

        # seeds: edge values and the tile seeds of real use (1280 x 720, frame indices 0, 36, 1030, Random Seed 0)
        seeds = np.concatenate([np.array([1, 2, 3, 7, 12345, 2 ** 31 - 1, -1, -5, 65536, 16777217], np.int64)] +
                               [tile_seeds(f, 0, [0, 1, 359, 719], 1280) for f in (0, 36, 1030)])
        seeds32 = np.ascontiguousarray(seeds.astype(np.int32))
        ok = True

        # A: uniform
        n = 200
        pu = np.empty(len(seeds) * n, np.float32)
        c.ag_uniform(seeds32, len(seeds32), n, pu)
        pu = pu.reshape(len(seeds), n)
        yu = gen.ran2_many(seeds, n)
        same = int((pu.view(np.uint32) == yu.view(np.uint32)).sum())
        passed = same == pu.size
        ok &= passed
        fp_u = hashlib.sha256(pu.tobytes()).hexdigest()
        print("\nA  uniform: %d seeds x %d values; identical bit for bit: %d of %d  %s" % (
            len(seeds), n, same, pu.size, "PASS" if passed else "FAIL"))
        print("   fingerprint of the plug-in's values (SHA-256): %s" % fp_u)
        res["A_uniform"] = {"seeds": len(seeds), "values": int(pu.size), "identical": same, "pass": passed,
                            "fingerprint": fp_u}

        # B: Gaussian
        n = 96
        py64 = gen.gauss_many(seeds, n)
        m32 = model32(seeds, n)
        res["B_gaussian"] = {}
        for mode, label in ((0, "this machine's logf"), (1, "64-bit log rounded to 32 bits")):
            c.ag_set_logf_mode(mode)
            pg = np.empty(len(seeds) * n, np.float32)
            c.ag_gaussian(seeds32, len(seeds32), n, pg)
            pg = pg.reshape(len(seeds), n)
            d = np.abs(pg.astype(np.float64) - py64)
            same32 = int((pg.view(np.uint32) == m32.view(np.uint32)).sum())
            close = bool(d.max() < 1e-6)
            ok &= close
            fp_g = hashlib.sha256(pg.tobytes()).hexdigest()
            print("B  Gaussian, logf = %s: %d values; largest difference from gauss_many %.2e (%s); identical "
                  "to the 32-bit model: %d of %d" % (label, pg.size, d.max(), "PASS" if close else "FAIL",
                                                     same32, pg.size))
            print("   fingerprint of the plug-in's values (SHA-256): %s" % fp_g)
            res["B_gaussian"][label] = {"values": int(pg.size), "max_abs_diff_vs_gauss_many": float(d.max()),
                                        "identical_to_32bit_model": same32, "pass": close, "fingerprint": fp_g}
        print("   logf calls so far: %d; clock calls: %d" % (c.ag_logf_calls(), c.ag_clock_calls()))

        # C: rows of the noise picture, from the plug-in's own noise routine
        if routines.get("row"):
            how = "row routine 0x%x, one row per call" % routines["row"]

            def plugin_rows(x0, y0, w, h, node_seed):
                out = np.empty((h, w, 3), np.float32)
                for k in range(h):
                    buf = np.empty(w * 3, np.float32)
                    c.ag_row(x0, y0 + k, w, 3, 1, node_seed, 2.0, 0.0, buf)
                    out[k] = buf.reshape(w, 3)
                return out
        elif routines.get("render"):
            how = ("a NoiseNode from factory 0x%x drawing with NoiseNode::render 0x%x into an ImageLib_ImageBuffer "
                   "from constructor 0x%x, a whole rectangle per call" % (routines["make_noise"], routines["render"],
                                                                         routines["buffer_ctor"]))

            def plugin_rows(x0, y0, w, h, node_seed):
                buf = np.empty(h * w * 3, np.float32)
                status = c.ag_noise_buffer(x0, y0, w, h, 1, node_seed, 2.0, 0.0, buf)
                if status:
                    sys.exit(["", "the noise node's function table does not hold NoiseNode::render; stopping",
                              "the image buffer is not the size expected for the rectangle; stopping"][status])
                return buf.reshape(h, w, 3)
        else:
            how = None
        if how is None:
            print("C  rows: not run (no noise routine known for this build)")
            res["C_rows"] = None
        else:
            c.ag_set_logf_mode(0)
            cases = []
            for frame in (0, 5, 36, 37, 1030):
                for seed in (0, 7):
                    for y in (0, 1, 359, 719, 1079):
                        for x0, w in ((0, 1280), (17, 200), (100, 64)):
                            cases.append((frame, seed, y, x0, w, 1))
            cases += [(36, 0, 352, 0, 1280, 16), (1030, 7, 700, 17, 300, 9)]     # blocks of rows
            worst, bad, total, ctl, ctl_close = 0.0, 0, 0, [], 0
            for frame, seed, y, x0, w, h in cases:
                out = plugin_rows(x0, y, w, h, seed ^ frame)
                xa = x0 // 32 * 32
                wa = -(-(x0 + w - xa) // 32) * 32
                ref = gen.raw_noise(frame, seed, xa, y, wa, h, 3)[:, x0 - xa:x0 - xa + w]
                d = np.abs(out.astype(np.float64) - ref)
                worst = max(worst, float(d.max()))
                bad += int((d > 1e-5).sum())
                total += d.size
                wrong = gen.raw_noise(frame + 1, seed, xa, y, wa, h, 3)[:, x0 - xa:x0 - xa + w]
                ctl_close += int((np.abs(out.astype(np.float64) - wrong) <= 1e-5).sum())
                if w == 1280:
                    ctl.append(float(np.corrcoef(out.ravel(), wrong.ravel())[0, 1]))
            passed = bad == 0 and worst < 1e-5
            ok &= passed
            print("C  rows (%s): %d rectangles (frame indices 0, 5, 36, 37, 1030; Random Seed 0 and 7; first pixel "
                  "0, 17, 100; two blocks of 16 and 9 rows); %d values; largest difference from raw_noise %.2e; "
                  "values off by more than 1e-5: %d  %s" % (how, len(cases), total, worst, bad,
                                                            "PASS" if passed else "FAIL"))
            print("   control, raw_noise of the next frame index: values within 1e-5 of the plug-in's: %d of %d; "
                  "correlation over the full 1280-pixel rows %.3f to %.3f" % (ctl_close, total, min(ctl), max(ctl)))
            stand_ins = None
            if routines.get("render") and not routines.get("row"):
                mem = (ctypes.c_long * 4)()
                c.ag_mem_counts(mem)
                stand_ins = {"operator_new": c.ag_new_calls(), "operator_delete": c.ag_delete_calls(),
                             "memory_allocate": mem[0], "memory_lock": mem[1], "memory_unlock": mem[2],
                             "memory_free": mem[3]}
                print("   host stand-ins called: " + ", ".join("%s %d" % (k.replace("_", " "), v)
                                                              for k, v in stand_ins.items()))
            res["C_rows"] = {"routine": how, "rectangles": len(cases), "values": total, "max_abs_diff": worst,
                             "off_by_more_than_1e-5": bad, "control_values_within_1e-5": ctl_close,
                             "control_corr_min_full_rows": min(ctl), "control_corr_max_full_rows": max(ctl),
                             "stand_ins_called": stand_ins, "pass": passed}

        # Samples, for showing side by side (tools/readme_table.py): the first values for a few real inputs, from
        # the plug-in and from the model, at full precision. Seed: frame index 0, Random Seed 0, the strip at the
        # top left of the picture. logf: this machine's.
        c.ag_set_logf_mode(0)
        s0 = int(tile_seeds(0, 0, [0], 32)[0])
        one = np.ascontiguousarray(np.array([s0], np.int32))
        su = np.empty(5, np.float32)
        c.ag_uniform(one, 1, 5, su)
        sg = np.empty(5, np.float32)
        c.ag_gaussian(one, 1, 5, sg)
        samples = {"seed": s0,
                   "uniform": {"plugin": [float(v) for v in su],
                               "model": [float(v) for v in gen.ran2_many(np.array([s0]), 5)[0]]},
                   "gaussian": {"plugin": [float(v) for v in sg],
                                "model": [float(v) for v in gen.gauss_many(np.array([s0]), 5)[0]]},
                   "noise": []}
        if how is not None:
            for frame, seed, x, y in ((0, 0, 0, 0), (0, 0, 1, 0), (0, 0, 2, 0), (36, 7, 640, 360)):
                xa = x // 32 * 32
                p = plugin_rows(xa, y, 32, 1, seed ^ frame)[0, x - xa]
                m = gen.raw_noise(frame, seed, xa, y, 32, 1, 3)[0, x - xa]
                samples["noise"].append({"frame_index": frame, "random_seed": seed, "x": x, "y": y,
                                         "plugin": [float(v) for v in p], "model": [float(v) for v in m]})
        res["samples"] = samples

        if a.picture:
            if how is None:
                sys.exit("--picture: no noise routine known for this build")
            pa = PICTURE_AREA
            pic = np.ascontiguousarray(plugin_rows(pa["x"], pa["y"], pa["width"], pa["height"],
                                                   pa["random_seed"] ^ pa["frame_index"]), np.float32)
            os.makedirs(os.path.dirname(os.path.abspath(a.picture)), exist_ok=True)
            np.save(a.picture, pic)
            res["picture"] = dict(pa, file=os.path.basename(a.picture),
                                  sha256_of_values=hashlib.sha256(pic.tobytes()).hexdigest())
            print("saved the plug-in's noise picture (%d x %d pixels, frame index %d, Random Seed %d) to %s" % (
                pa["width"], pa["height"], pa["frame_index"], pa["random_seed"], os.path.basename(a.picture)))

    res["pass"] = bool(ok)
    print("\n%s" % ("PASS: the plug-in's routines give the values of tools/addgrain_noise.py" if ok else "FAIL"))
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        with open(a.json, "w") as fh:
            json.dump(res, fh, indent=1)
        print("wrote", a.json)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
