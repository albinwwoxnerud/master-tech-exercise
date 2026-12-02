#!/usr/bin/env python3
"""Summarize JaCoCo, PIT, and EvoSuite test counts for a seed results directory."""
import collections
import csv
import glob
import os
import re
import sys

TARGETS = ["Barcode128", "BarcodeEAN", "ByteBuffer", "PRTokeniser"]


def summarize(seed_dir: str) -> None:
    print(f"=== Summary for {seed_dir} ===")

    # 1. Test counts
    test_counts = {}
    for cls in TARGETS:
        path = os.path.join(seed_dir, "tests", f"{cls}_ESTest.java")
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="ignore") as f:
                test_counts[cls] = len(re.findall(r"@Test\b", f.read()))
        else:
            raise FileNotFoundError(path)

    # 2. JaCoCo CSV
    jacoco = {}
    jacoco_csv = os.path.join(seed_dir, "jacoco", "jacoco.csv")
    if os.path.exists(jacoco_csv):
        with open(jacoco_csv, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["PACKAGE"] == "com.lowagie.text.pdf" and r["CLASS"] in TARGETS:
                    lm, lc = int(r["LINE_MISSED"]), int(r["LINE_COVERED"])
                    bm, bc = int(r["BRANCH_MISSED"]), int(r["BRANCH_COVERED"])
                    jacoco[r["CLASS"]] = (lc, lm + lc, bc, bm + bc)
    if set(jacoco) != set(TARGETS):
        raise ValueError(f"Missing target-class coverage in {jacoco_csv}")

    # 3. PIT CSV (pick latest if timestamped subdirs exist)
    pit_csvs = sorted(glob.glob(os.path.join(seed_dir, "pit", "**", "mutations.csv"), recursive=True))
    pit = collections.defaultdict(collections.Counter)
    if pit_csvs:
        with open(pit_csvs[-1], encoding="utf-8") as f:
            for row in csv.reader(f):
                if len(row) >= 6:
                    cls = row[1].split(".")[-1]
                    pit[cls][row[5]] += 1
    if any(not pit[cls] for cls in TARGETS):
        raise ValueError(f"Missing target-class mutation results in {seed_dir}")

    print(
        "| Class | Generated Tests | Line Coverage (%) | Branch Coverage (%) | Mutation Score (%) | Mutants Killed / Total |"
    )
    print("| --- | ---: | ---: | ---: | ---: | ---: |")

    tot_tests = tot_lc = tot_lt = tot_bc = tot_bt = tot_killed = tot_muts = 0
    for cls in TARGETS:
        tests = test_counts.get(cls, 0)
        lc, lt, bc, bt = jacoco.get(cls, (0, 0, 0, 0))
        c = pit[cls]
        muts = sum(c.values())
        killed = c["KILLED"]

        l_pct = (100.0 * lc / lt) if lt else 0.0
        b_pct = (100.0 * bc / bt) if bt else 0.0
        m_pct = (100.0 * killed / muts) if muts else 0.0

        tot_tests += tests
        tot_lc += lc
        tot_lt += lt
        tot_bc += bc
        tot_bt += bt
        tot_killed += killed
        tot_muts += muts

        print(
            f"| `{cls}` | {tests} | {l_pct:.1f}% ({lc}/{lt}) | {b_pct:.1f}% ({bc}/{bt}) | {m_pct:.1f}% | {killed} / {muts} |"
        )

    tot_l_pct = (100.0 * tot_lc / tot_lt) if tot_lt else 0.0
    tot_b_pct = (100.0 * tot_bc / tot_bt) if tot_bt else 0.0
    tot_m_pct = (100.0 * tot_killed / tot_muts) if tot_muts else 0.0
    print(
        f"| **Total / Avg** | **{tot_tests}** | **{tot_l_pct:.1f}% ({tot_lc}/{tot_lt})** | **{tot_b_pct:.1f}% ({tot_bc}/{tot_bt})** | **{tot_m_pct:.1f}%** | **{tot_killed} / {tot_muts}** |"
    )
    statuses = collections.Counter()
    for cls in TARGETS:
        statuses.update(pit[cls])
    print("\nPIT statuses: " + ", ".join(f"{key}={value}" for key, value in sorted(statuses.items())))
    print("Mutation score uses KILLED / all mutants. Timeouts and runtime errors are reported separately.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/summarize_seed.py results/seed-42")
        sys.exit(1)
    from restore_results import restore_results
    restore_results()
    for d in sys.argv[1:]:
        summarize(d)
