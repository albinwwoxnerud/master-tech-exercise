"""Validate Surefire reports against the archived suite before reporting results."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGETS = ["Barcode128", "BarcodeEAN", "ByteBuffer", "PRTokeniser"]


def read_results(seed, classes=TARGETS):
    results = {}
    for cls in classes:
        source = ROOT / f"eval/results/seed-{seed}/tests/{cls}_ESTest.java"
        expected = len(re.findall(r"@Test\b", source.read_text(encoding="utf-8")))
        report = ROOT / f"openpdf-1.3.43/openpdf/target/surefire-reports/TEST-com.lowagie.text.pdf.{cls}_ESTest.xml"
        suite = ET.parse(report).getroot()
        counts = {key: int(suite.attrib[key]) for key in ["tests", "failures", "errors", "skipped"]}
        if expected == 0 or counts["tests"] != expected or counts["skipped"]:
            raise RuntimeError(f"Incomplete suite for {cls} seed {seed}: expected {expected}, got {counts}")
        results[cls] = counts
    return results


if __name__ == "__main__":
    seed = sys.argv[1]
    results = read_results(seed)
    output = ROOT / f"eval/results/refactored-seed-{seed}.json"
    output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))
    sys.exit(int(any(row["failures"] or row["errors"] for row in results.values())))
