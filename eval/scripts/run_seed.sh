#!/usr/bin/env bash
set -euo pipefail

SEED="${1:?Usage: ./eval/scripts/run_seed.sh <seed> [budget_seconds]}"
BUDGET="${2:-60}"
OUT_DIR="eval/results/seed-${SEED}"
OPENPDF_DIR="openpdf-1.3.43"

# Use local WSL2 JDK 11 and Maven 3.9.9 if available and not already configured
if [ -z "${JAVA_HOME:-}" ] && [ -d "${HOME}/.local/jdks/jdk-11" ]; then
  export JAVA_HOME="${HOME}/.local/jdks/jdk-11"
  export PATH="${JAVA_HOME}/bin:${PATH}"
fi
if [ -x "${HOME}/.local/maven/apache-maven-3.9.9/bin/mvn" ]; then
  export PATH="${HOME}/.local/maven/apache-maven-3.9.9/bin:${PATH}"
fi

CLASSES=(
  "com.lowagie.text.pdf.Barcode128"
  "com.lowagie.text.pdf.BarcodeEAN"
  "com.lowagie.text.pdf.ByteBuffer"
  "com.lowagie.text.pdf.PRTokeniser"
)

mkdir -p "${OUT_DIR}/tests" "${OUT_DIR}/jacoco" "${OUT_DIR}/pit"

# Clean previous generated EvoSuite tests
find "${OPENPDF_DIR}/openpdf/src/test/java" -name "*_ESTest*.java" -delete

# Ensure evosuite-standalone-runtime 1.2.0 is installed in local Maven repo
if [ ! -f "${HOME}/.m2/repository/org/evosuite/evosuite-standalone-runtime/1.2.0/evosuite-standalone-runtime-1.2.0.jar" ]; then
  if [ -f "tools/evosuite-standalone-runtime-1.2.0.jar" ]; then
    mvn -B install:install-file \
      -Dfile=tools/evosuite-standalone-runtime-1.2.0.jar \
      -DgroupId=org.evosuite \
      -DartifactId=evosuite-standalone-runtime \
      -Dversion=1.2.0 \
      -Dpackaging=jar \
      -DgeneratePom=true
  else
    echo "Missing tools/evosuite-standalone-runtime-1.2.0.jar" >&2
    exit 1
  fi
fi

mvn -f "${OPENPDF_DIR}/pom.xml" -pl openpdf clean test-compile
mvn -f "${OPENPDF_DIR}/pom.xml" -pl openpdf dependency:build-classpath -DincludeScope=compile -Dmdep.outputFile=cp.txt
CP="${OPENPDF_DIR}/openpdf/target/classes:$(cat "${OPENPDF_DIR}/openpdf/cp.txt")"

for CLASS in "${CLASSES[@]}"; do
  echo "=== Generating tests for ${CLASS} with seed ${SEED} ==="
  java -cp "tools/evosuite-1.2.0.jar:${CP}" org.evosuite.EvoSuite \
    -class "${CLASS}" \
    -projectCP "${CP}" \
    -seed "${SEED}" \
    -Dsearch_budget="${BUDGET}" \
    -Dtest_dir="${OPENPDF_DIR}/openpdf/src/test/java"
done

# Run generated tests with JaCoCo offline instrumentation (required for EvoSuite separateClassLoader),
# restore original bytecode, generate JaCoCo report, then run PIT cleanly.
restore_bytecode() {
  mvn -f "${OPENPDF_DIR}/pom.xml" -pl openpdf jacoco:restore-instrumented-classes
}
trap restore_bytecode EXIT
rm -f "${OPENPDF_DIR}/openpdf/jacoco.exec" "${OPENPDF_DIR}/openpdf/target/jacoco.exec"
rm -rf "${OPENPDF_DIR}/openpdf/target/site/jacoco"
mvn -f "${OPENPDF_DIR}/pom.xml" -pl openpdf jacoco:instrument test -Dtest="*_ESTest"
if [ -f "${OPENPDF_DIR}/openpdf/jacoco.exec" ]; then
  mv "${OPENPDF_DIR}/openpdf/jacoco.exec" "${OPENPDF_DIR}/openpdf/target/jacoco.exec"
fi
mvn -f "${OPENPDF_DIR}/pom.xml" -pl openpdf jacoco:restore-instrumented-classes jacoco:report
trap - EXIT
mvn -f "${OPENPDF_DIR}/pom.xml" -pl openpdf -Djacoco.skip=true org.pitest:pitest-maven:mutationCoverage

# Archive only essential artifacts for this seed (generated tests + CSV metrics)
cp "${OPENPDF_DIR}/openpdf/src/test/java/com/lowagie/text/pdf/"*_ESTest*.java "${OUT_DIR}/tests/"
cp "${OPENPDF_DIR}/openpdf/target/site/jacoco/jacoco.csv" "${OUT_DIR}/jacoco/jacoco.csv"
cp "${OPENPDF_DIR}/openpdf/target/pit-reports/mutations.csv" "${OUT_DIR}/pit/mutations.csv"

python3 eval/scripts/summarize_seed.py "${OUT_DIR}"
echo "Done. Saved seed ${SEED} results to ${OUT_DIR}"
