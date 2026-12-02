#!/usr/bin/env bash
set -euo pipefail

# Runs archived EvoSuite test suites (seed-42 and seed-1337) against the current working tree.
# Leaves openpdf/src/test/java clean afterward.

if [ -z "${JAVA_HOME:-}" ] && [ -d "${HOME}/.local/jdks/jdk-11" ]; then
  export JAVA_HOME="${HOME}/.local/jdks/jdk-11"
  export PATH="${JAVA_HOME}/bin:${PATH}"
fi
if [ -x "${HOME}/.local/maven/apache-maven-3.9.9/bin/mvn" ]; then
  export PATH="${HOME}/.local/maven/apache-maven-3.9.9/bin:${PATH}"
fi

python3 eval/scripts/restore_results.py

TEST_PKG_DIR="openpdf-1.3.43/openpdf/src/test/java/com/lowagie/text/pdf"
cleanup() {
  rm -f "${TEST_PKG_DIR}"/*_ESTest*.java
}
trap cleanup EXIT

for SEED in 42 1337; do
  echo "=========================================="
  echo "Evaluating seed-${SEED} against $(git rev-parse --short HEAD) ($(git rev-parse --abbrev-ref HEAD))"
  echo "=========================================="
  rm -f "${TEST_PKG_DIR}"/*_ESTest*.java
  cp "eval/results/seed-${SEED}/tests/"*_ESTest*.java "${TEST_PKG_DIR}/"
  mvn -B -f openpdf-1.3.43/pom.xml -pl openpdf clean test -Dtest="*_ESTest" \
    | tee "eval/results/refactored-seed-${SEED}.log"
  python3 eval/scripts/read_results.py "${SEED}"
done
