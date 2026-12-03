# EvoSuite + OpenRewrite Technical Exercise

I tried a small version of the proposed pipeline on four classes from [LibrePDF/OpenPDF](https://github.com/LibrePDF/OpenPDF/tree/1.3.43), an open-source Java PDF library. No NFData code was used. The exercise covers two EvoSuite seeds, JaCoCo branch coverage, PIT mutation testing, OpenRewrite recipes and five manual behavior changes. The scaling section is a proposal only.

Both saved test suites pass after refactoring. Each detects three of the five manual faults. Similar coverage across the two seeds hides a substantial difference in mutation detection.

## Setup

The recorded runs used WSL2 Ubuntu on Windows 11 with Temurin JDK 11 and Maven 3.9.9. OpenPDF 1.3.43 provides Java 8 bytecode compatible with EvoSuite 1.2.0. Other Java versions have not been tested for this exercise.

| Tool | Configuration |
| --- | --- |
| EvoSuite | 1.2.0, seeds 42 and 1337, 60 seconds per class |
| JUnit | JUnit 4.13.2 with Vintage 5.10.2 to run generated tests alongside OpenPDF's JUnit 5 tests |
| JaCoCo | 0.8.12 with offline instrumentation of the four target classes |
| PIT | 1.15.8, four threads, 2000 ms timeout constant, 2 GB heap per worker |
| OpenRewrite | Maven plugin 5.46.2 with rewrite-static-analysis 1.21.0 |

The first commit imports the complete, unchanged OpenPDF 1.3.43 tree into `openpdf-1.3.43/`. The second adds scripts and build configuration. The third applies the Java refactorings. The fourth adds this report.

The generated suites and original CSVs are committed in `eval/results.zip`. Scripts unpack them into ignored `eval/results/` without overwriting existing files. Use a fresh checkout to inspect the original measurements. The ZIP also contains verification summaries from rerunning both suites and all five faults. New local runs do not update the committed ZIP automatically.

## Class selection

All four classes are in `com.lowagie.text.pdf` in the core `openpdf` module.

| Class | Reason for selection |
| --- | --- |
| `Barcode128` | Character set switching, checksum logic and application identifier parsing with useful string-only entry points |
| `BarcodeEAN` | EAN parity calculations and UPC conversion with nested string constraints |
| `ByteBuffer` | Numeric formatting, byte conversion and caching with many branches and little external I/O |
| `PRTokeniser` | Hexadecimal, whitespace and delimiter parsing with non-trivial token recognition |

I initially considered `PdfDate`, but a dry run produced no recipe changes. I replaced it with `ByteBuffer`. This favors classes that exercise the refactoring pipeline, so it is a feasibility sample rather than a representative industrial sample.

## Baseline measurements

Tests were generated before OpenRewrite and kept fixed for later comparisons. Overall coverage aggregates covered lines or branches over their respective totals across the four classes.

The mutation score below counts only the CSV status `KILLED` divided by all mutants, including uncovered mutants. Timeouts and runtime errors are reported separately. Including those statuses in the numerator gives 47.5% and 34.5%. Those figures should not be read as confirmed test-failure kills. PIT explains that [timeouts can represent infinite loops or timing noise](https://pitest.org/faq/#im-seeing-a-lot-of-timeouts-whats-going-on), so I use the stricter score here.

### Seed 42

| Class | Tests | Line coverage | Branch coverage | Mutation score | Killed / total |
| --- | ---: | ---: | ---: | ---: | ---: |
| `Barcode128` | 35 | 55.1% | 46.8% | 36.9% | 89 / 241 |
| `BarcodeEAN` | 27 | 39.6% | 25.2% | 9.8% | 30 / 306 |
| `ByteBuffer` | 87 | 92.3% | 86.8% | 80.4% | 234 / 291 |
| `PRTokeniser` | 98 | 57.8% | 56.5% | 37.4% | 83 / 222 |
| **Total** | **247** | **58.8%** | **54.2%** | **41.1%** | **436 / 1060** |

### Seed 1337

| Class | Tests | Line coverage | Branch coverage | Mutation score | Killed / total |
| --- | ---: | ---: | ---: | ---: | ---: |
| `Barcode128` | 36 | 55.1% | 47.3% | 36.1% | 87 / 241 |
| `BarcodeEAN` | 30 | 44.6% | 32.9% | 13.7% | 42 / 306 |
| `ByteBuffer` | 59 | 85.8% | 78.4% | 41.9% | 122 / 291 |
| `PRTokeniser` | 77 | 52.8% | 48.7% | 35.1% | 78 / 222 |
| **Total** | **202** | **57.8%** | **51.7%** | **31.0%** | **329 / 1060** |

Seed 42 has 65 timed-out mutants and two memory errors. Seed 1337 has 36 timed-out mutants and one run error. The original CSVs retain every status. These outcomes need separate investigation before interpreting them as detected defects.

The largest gap is in `ByteBuffer`: seed 1337 covers 85.8% of lines but kills only 41.9% of mutants, compared with 80.4% for seed 42. Coverage alone gives an incomplete picture of suite strength. Two seeds show this sensitivity but are too few to estimate its distribution.

## OpenRewrite results

An initial module-wide `CommonStaticAnalysis` run failed in the `RenameVariable` visitor on the unrelated `CFFFontSubset` class. I restricted the recipe to the four target files with a `FindSourceFiles` precondition in `openpdf/rewrite.yml`.

| Class | Diff | Recipes reflected in the diff | Seed 42 failures | Seed 1337 failures |
| --- | --- | --- | ---: | ---: |
| `Barcode128` | +2 / -4 | `InlineVariable`, `UnnecessaryParentheses` | 0 / 35 | 0 / 36 |
| `BarcodeEAN` | +11 / -13 | `EqualsAvoidsNull`, `InlineVariable`, `ModifierOrder`, `UnnecessaryParentheses` | 0 / 27 | 0 / 30 |
| `ByteBuffer` | +7 / -10 | `ExplicitInitialization`, `MinimumSwitchCases`, `UnnecessaryParentheses` | 0 / 87 | 0 / 59 |
| `PRTokeniser` | +4 / -4 | `EqualsAvoidsNull`, `UnnecessaryParentheses` | 0 / 98 | 0 / 77 |
| **Total** | **+24 / -31** | | **0 / 247** | **0 / 202** |

There were no failing tests to classify as behavioral regressions or fragile assertions. This supports equivalence for the exercised inputs, not for every possible input. The actual `EqualsAvoidsNull` changes compare `substring` results in `BarcodeEAN` and token text initialized during parsing in `PRTokeniser`. The diff does not establish a reachable null-related behavioral change.

## Manual behavior changes

The fault script applies each one-line change independently to the refactored code. It restores the original source and compiled class after each fault, including on failure. Counts below are failed tests out of executed tests.

| Fault | Change | Seed 42 | Seed 1337 |
| --- | --- | --- | --- |
| F1 | `Barcode128.removeFNC1`: change `c <= 126` to `c < 126`, dropping `~` | 1 / 35 | 1 / 36 |
| F2 | `BarcodeEAN.calculateEANParity`: change the initial multiplier from 3 to 1 | 1 / 27 | 2 / 30 |
| F3 | `ByteBuffer.formatDouble`: change the near-zero threshold from 0.000015 to 0.0015 | 3 / 87 | 1 / 59 |
| F4 | `PRTokeniser.getHex`: change `v <= 'f'` to `v < 'f'` | 0 / 98 | 0 / 77 |
| F5 | `BarcodeEAN.convertUPCAtoUPCE`: change `charAt(10) >= '5'` to `> '5'` | 0 / 27 | 0 / 30 |

Each seed detects 3 / 5 faults, or 60%. Their union still detects only three. F4 shows that exercising a character range does not guarantee testing its exact boundary. F5 needs a 12-character input starting with `0` or `1`, four zeros at indices 6 through 9 and `5` at index 10, while avoiding earlier conversion cases. These explain how the faults can be missed. They do not measure EvoSuite's internal search decisions.

## Reproducing the checks

Use Linux or WSL with JDK 11, Maven and Python 3.8 or later on the path. Set `JAVA_HOME` if needed. Download `evosuite-1.2.0.jar` and `evosuite-standalone-runtime-1.2.0.jar` from the [EvoSuite 1.2.0 release](https://github.com/EvoSuite/evosuite/releases/tag/v1.2.0) into `tools/`. Install the runtime with a generated POM:

```bash
mvn install:install-file -Dfile=tools/evosuite-standalone-runtime-1.2.0.jar \
  -DgroupId=org.evosuite -DartifactId=evosuite-standalone-runtime \
  -Dversion=1.2.0 -Dpackaging=jar -DgeneratePom=true
python3 eval/scripts/restore_results.py
python3 eval/scripts/summarize_seed.py eval/results/seed-42 eval/results/seed-1337
bash eval/scripts/eval_seeds.sh
python3 eval/scripts/run_fault_injection.py
```

Run from the repository root with no generated test sources you need to keep in OpenPDF's test directory. Scripts use that directory temporarily. Regression checks fail on build errors or incomplete suites. The fault script checks Surefire XML counts so missing reports cannot silently become successful zero-test runs. JSON verification results are written under `eval/results/`.

To regenerate the baseline, use a separate checkout at the second commit, before the Java refactorings, and run `bash eval/scripts/run_seed.sh 42` followed by `bash eval/scripts/run_seed.sh 1337`. Keep those suites fixed when testing the third commit. Regenerating on refactored code would create a different experiment. To reapply the recipes from the baseline, run `mvn -f openpdf-1.3.43/pom.xml -pl openpdf rewrite:run`.

## Scaling to 30 to 40 classes

I would rank a broader candidate pool by branch count, recent changes and dependency complexity. A recipe dry run would identify classes with actual refactoring changes. The final sample should include logic-heavy classes and some difficult integration classes, with selection criteria recorded to make the bias visible.

Generation would run on a fixed baseline with multiple seeds, pinned tools and a time budget per class. I would cache suites and classpaths, shard classes across CI workers and run PIT separately from coverage collection. Mutation testing would focus on changed methods where cost is high, with timeouts and infrastructure errors reported separately.

For failure classification, I would first run the same suite on both versions. A test that also fails on the baseline is not evidence against the refactoring. Repeated runs would identify flakes. Stable failures would be grouped by changed method, assertion type and stack trace. Message-only differences or `toString` mismatches would be candidates for review, not automatically dismissed: those outputs can be part of a contract. Changes to return values, state or exception types would be behavioral-change candidates. Per-test coverage would help prioritize failures that execute changed code, while uncertain cases would still need human review.

For classes EvoSuite struggles with, I would try realistic input seeds from existing tests, dependency mocking and larger budgets where coverage is still improving. Deep input constraints may justify hand-written examples or a property-based generator. Blocked classes would be reported with the reason and coverage gap. This scaling approach has not been implemented here.

## Challenges and trade-offs

EvoSuite's standalone runtime needed local installation with a generated POM. Running EvoSuite with `-jar` caused RMI serialization classpath errors for the barcode classes. Launching its main class with project compile dependencies resolved that issue.

Online JaCoCo initially reported zero coverage with EvoSuite's separate class loader. Offline instrumentation scoped to the target classes produced the saved measurements. PIT runs separately on restored bytecode to avoid interference from coverage instrumentation. The original runs took about 40 minutes per seed and still contain timeout and runtime-error outcomes.

These four classes make the pipeline practical to try, but their results do not establish readiness for an arbitrary industrial project. The saved CSVs and suites support the baseline measurements. The manual faults expose gaps that coverage alone misses.
