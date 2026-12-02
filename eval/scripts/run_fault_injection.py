#!/usr/bin/env python3
"""Evaluate five isolated faults, restoring source and bytecode after each run."""
import json
import os
import shutil
import subprocess
from pathlib import Path
from read_results import read_results

ROOT = str(Path(__file__).resolve().parents[2])
JAVA_HOME = os.environ.get("JAVA_HOME", "")
if not JAVA_HOME and (Path.home() / ".local/jdks/jdk-11").is_dir():
    JAVA_HOME = str(Path.home() / ".local/jdks/jdk-11")
JAVAC = os.path.join(JAVA_HOME, "bin/javac") if JAVA_HOME else "javac"
LOCAL_MVN = Path.home() / ".local/maven/apache-maven-3.9.9/bin/mvn"
MVN = os.environ.get("MVN", str(LOCAL_MVN) if LOCAL_MVN.is_file() else "mvn")
TEST_DIR = os.path.join(ROOT, "openpdf-1.3.43/openpdf/src/test/java/com/lowagie/text/pdf")
CLASSES_DIR = os.path.join(ROOT, "openpdf-1.3.43/openpdf/target/classes")
TEST_CLASSES_DIR = os.path.join(ROOT, "openpdf-1.3.43/openpdf/target/test-classes")
POM_FILE = os.path.join(ROOT, "openpdf-1.3.43/pom.xml")

FAULTS = [
    (
        "F1",
        "Barcode128",
        "openpdf-1.3.43/openpdf/src/main/java/com/lowagie/text/pdf/Barcode128.java",
        "if (c >= 32 && c <= 126)",
        "if (c >= 32 && c < 126)",
        "Fault F1 (Barcode128): off-by-one upper bound in removeFNC1 drops '~' (ASCII 126)",
    ),
    (
        "F2",
        "BarcodeEAN",
        "openpdf-1.3.43/openpdf/src/main/java/com/lowagie/text/pdf/BarcodeEAN.java",
        "int mul = 3;",
        "int mul = 1;",
        "Fault F2 (BarcodeEAN): wrong initial parity weight in calculateEANParity (3 -> 1)",
    ),
    (
        "F3",
        "ByteBuffer",
        "openpdf-1.3.43/openpdf/src/main/java/com/lowagie/text/pdf/ByteBuffer.java",
        "if (Math.abs(d) < 0.000015)",
        "if (Math.abs(d) < 0.0015)",
        "Fault F3 (ByteBuffer): shifted near-zero threshold in formatDouble (0.000015 -> 0.0015)",
    ),
    (
        "F4",
        "PRTokeniser",
        "openpdf-1.3.43/openpdf/src/main/java/com/lowagie/text/pdf/PRTokeniser.java",
        "if (v >= 'a' && v <= 'f')",
        "if (v >= 'a' && v < 'f')",
        "Fault F4 (PRTokeniser): off-by-one hex bound in getHex rejects lowercase 'f'",
    ),
    (
        "F5",
        "BarcodeEAN",
        "openpdf-1.3.43/openpdf/src/main/java/com/lowagie/text/pdf/BarcodeEAN.java",
        "else if (text.charAt(10) >= '5')",
        "else if (text.charAt(10) > '5')",
        "Fault F5 (BarcodeEAN): off-by-one boundary in convertUPCAtoUPCE (>= '5' -> > '5')",
    ),
]


def run(cmd, env=None, check=True):
    e = os.environ.copy()
    if JAVA_HOME:
        e["JAVA_HOME"] = JAVA_HOME
    if env:
        e.update(env)
    return subprocess.run(cmd, cwd=ROOT, env=e, text=True, capture_output=True, check=check)


def build_test_cp():
    run([MVN, "-B", "-f", POM_FILE, "-pl", "openpdf", "test-compile", "-DskipTests"])
    run([MVN, "-B", "-f", POM_FILE, "-pl", "openpdf", "dependency:build-classpath", "-Dmdep.outputFile=cp-test.txt"])
    with open(os.path.join(ROOT, "openpdf-1.3.43/openpdf/cp-test.txt"), encoding="utf-8") as f:
        deps = f.read().strip()
    return os.pathsep.join([CLASSES_DIR, TEST_CLASSES_DIR, deps])


def compile_single_main(rel_path: str, cp: str):
    abs_path = os.path.join(ROOT, rel_path)
    p = run([JAVAC, "--release", "8", "-cp", cp, "-d", CLASSES_DIR, abs_path], check=False)
    if p.returncode != 0:
        raise RuntimeError(f"javac failed on {rel_path}:\n{p.stderr}")


def eval_isolated(cls: str, rel_path: str, old: str, new: str, cp: str):
    abs_path = Path(ROOT) / rel_path
    original = abs_path.read_bytes()
    try:
        return eval_mutated(cls, rel_path, old, new, cp)
    finally:
        abs_path.write_bytes(original)
        for path in Path(TEST_DIR).glob("*_ESTest*.java"):
            path.unlink()
        compile_single_main(rel_path, cp)


def eval_mutated(cls: str, rel_path: str, old: str, new: str, cp: str):
    abs_path = os.path.join(ROOT, rel_path)
    with open(abs_path, encoding="utf-8") as f:
        src = f.read()
    assert src.count(old) == 1, f"Expected 1 occurrence of {old!r} in {rel_path}, found {src.count(old)}"
    with open(abs_path, "w", encoding="utf-8") as f:
        f.write(src.replace(old, new, 1))

    compile_single_main(rel_path, cp)

    results = {}
    for seed in ("42", "1337"):
        # Clean previous test sources and compiled classes for this test
        for fn in os.listdir(TEST_DIR):
            if "_ESTest" in fn:
                os.remove(os.path.join(TEST_DIR, fn))
        test_class_pkg = os.path.join(TEST_CLASSES_DIR, "com/lowagie/text/pdf")
        if os.path.isdir(test_class_pkg):
            for fn in os.listdir(test_class_pkg):
                if fn.startswith(f"{cls}_ESTest"):
                    os.remove(os.path.join(test_class_pkg, fn))

        test_files = []
        for suffix in ("_ESTest.java", "_ESTest_scaffolding.java"):
            dst = os.path.join(TEST_DIR, f"{cls}{suffix}")
            shutil.copyfile(os.path.join(ROOT, f"eval/results/seed-{seed}/tests/{cls}{suffix}"), dst)
            test_files.append(dst)

        p_jc = run([JAVAC, "--release", "8", "-cp", cp, "-d", TEST_CLASSES_DIR] + test_files, check=False)
        if p_jc.returncode != 0:
            raise RuntimeError(f"javac failed on {cls} seed {seed}:\n{p_jc.stderr}")

        report = Path(ROOT) / f"openpdf-1.3.43/openpdf/target/surefire-reports/TEST-com.lowagie.text.pdf.{cls}_ESTest.xml"
        report.unlink(missing_ok=True)
        p = run(
            [MVN, "-B", "-f", POM_FILE, "-pl", "openpdf", "surefire:test", f"-Dtest={cls}_ESTest", "-Dmaven.test.failure.ignore=true"],
            check=False,
        )
        if p.returncode:
            raise RuntimeError(f"Maven failed on {cls} seed {seed}:\n{p.stdout}\n{p.stderr}")
        counts = read_results(seed, [cls])[cls]
        tr, fl, er = counts["tests"], counts["failures"], counts["errors"]
        results[seed] = (tr, fl, er)

    return results


def main():
    from restore_results import restore_results
    restore_results()
    eval_results = {}
    print("Preparing compiled classes and the test classpath", flush=True)
    cp = build_test_cp()

    for fid, cls, rel_path, old, new, msg in FAULTS:
        print(f"=== Evaluating {fid} ({cls}) in isolation ===", flush=True)
        res = eval_isolated(cls, rel_path, old, new, cp)
        eval_results[fid] = res
        for seed in ("42", "1337"):
            tr, fl, er = res[seed]
            detected = (fl + er) > 0
            print(f"  seed-{seed}: run={tr}, fail={fl}, err={er} -> {'DETECTED' if detected else 'MISSED'}", flush=True)

    # Clean temporary cp-test.txt
    cp_file = os.path.join(ROOT, "openpdf-1.3.43/openpdf/cp-test.txt")
    if os.path.exists(cp_file):
        os.remove(cp_file)

    print("\n=== SUMMARY TABLE ===", flush=True)
    for fid, cls, rel_path, old, new, msg in FAULTS:
        r42 = eval_results[fid]["42"]
        r1337 = eval_results[fid]["1337"]
        d42 = f"Yes ({r42[1]}F/{r42[2]}E of {r42[0]})" if (r42[1] + r42[2]) > 0 else f"No (0/{r42[0]})"
        d1337 = f"Yes ({r1337[1]}F/{r1337[2]}E of {r1337[0]})" if (r1337[1] + r1337[2]) > 0 else f"No (0/{r1337[0]})"
        print(f"| {fid} | `{cls}` | {msg} | {d42} | {d1337} |", flush=True)

    output = Path(ROOT) / "eval/results/fault-verification.json"
    output.write_text(json.dumps(eval_results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
