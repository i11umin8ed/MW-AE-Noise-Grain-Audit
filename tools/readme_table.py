"""Print the side-by-side table in README.md from the saved runs, results/aex_check_2014.json and
results/aex_check_2027.json (their "samples" part, written by tools/aex_harness/aex_check.py).

  python3 tools/readme_table.py

Values are shown to 6 decimal places; the JSON files hold them at full precision. The "Same?" column says whether
all three columns show the same digits.
"""
import json
import os

RESULTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")


def load(build):
    with open(os.path.join(RESULTS, "aex_check_%s.json" % build)) as fh:
        return json.load(fh)["samples"]


def fmt(values):
    return ", ".join("%.6f" % v for v in values)


def main():
    old, new = load("2014"), load("2027")
    if old["seed"] != new["seed"]:
        raise SystemExit("the two runs used different seeds")
    rows = []
    for key, name in (("uniform", "Uniform random numbers (`ran2_many`)"),
                      ("gaussian", "Gaussian random numbers (`gauss_many`)")):
        if old[key]["model"] != new[key]["model"]:
            raise SystemExit("the model's values differ between the two runs")
        for i in range(len(old[key]["model"])):
            rows.append((name if i == 0 else "", "seed %d, value %d" % (old["seed"], i + 1),
                         fmt([old[key]["plugin"][i]]), fmt([new[key]["plugin"][i]]), fmt([old[key]["model"][i]])))
    for i, (o, n) in enumerate(zip(old["noise"], new["noise"])):
        if o["model"] != n["model"]:
            raise SystemExit("the model's values differ between the two runs")
        rows.append(("Noise picture, red, green, blue (`raw_noise`)" if i == 0 else "",
                     "frame %d, Random Seed %d, pixel (%d, %d)" % (o["frame_index"], o["random_seed"], o["x"], o["y"]),
                     fmt(o["plugin"]), fmt(n["plugin"]), fmt(o["model"])))

    print("| Function | Input | Adobe plug-in, 2014 | Adobe plug-in, 2027 | Mick West's code | Same? |")
    print("|---|---|---|---|---|---|")
    for func, inp, a, b, m in rows:
        print("| %s | %s | %s | %s | %s | %s |" % (func, inp, a, b, m, "yes" if a == b == m else "**no**"))


if __name__ == "__main__":
    main()
