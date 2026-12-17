# Profile-guided optimization (PGO) of the native image

The Java part of pypowsybl is compiled ahead of time by GraalVM `native-image`. Without profiling
information the compiler has to guess which code is hot, how call sites are typed, etc. With
profile-guided optimization these decisions are driven by a profile collected from a real run,
which brings a significant speedup on branch-heavy workloads such as CGMES import.

PGO requires **Oracle GraalVM**, it is not available in GraalVM Community Edition.

## How it works

A PGO build is a three-pass build:

1. **Instrumented build**: `native-image --pgo-instrument` produces a library that records branch and type profiles while it runs, and writes them to `default.iprof` in the working directory when the native image shutdown hooks run.
2. **Instrumented run**: Running a training workload (workload.py) fills a profile. Getting the profile out of the shared library needs `-H:+ProfilingEnableProfileDumpHooks` and a shutdown hook that fully ends the jvm (enabled with PYPOWSYBL_RUN_SHUTDOWN_HOOKS env variable) in CommonCFunctions.
3. **Optimized build**: `native-image --pgo=<profile.iprof>` uses the collected profile.

Both build passes are exposed as CMake options of the `native-image` target (`PYPOWSYBL_PGO_INSTRUMENT`, `PYPOWSYBL_PGO_PROFILES`), and as environment variables read by `setup.py` (same names).


## Building a PGO optimized wheel

```bash
export JAVA_HOME=<path to Oracle GraalVM>
pip install -r requirements.txt
tools/pgo/build_pgo.sh
```

The script builds and installs an instrumented wheel, runs the training workload (`tools/pgo/workload.py`), then builds the optimized wheel into `dist/`. Intermediate files, including the collected profile `pypowsybl.iprof`, are kept in `build/pgo/`.

Options:

- `PYTHON=<interpreter>` to select the Python used for the build (default: `python3`).
- `PGO_PROFILE=<file.iprof>` to skip the first two steps and build directly with an existing profile.
- `BDIST_WHEEL_ARGS="..."` to forward extra arguments to `setup.py bdist_wheel`.

## The training workload

Code that the training workload does not run gets no profile, and the compiler optimizes it less:
the workload has to cover what users run, in proportion to how much they run it. It is made of one
scenario per typical use (`scenarios.py`):

| Scenario | What it runs | Share of the work |
|---|---|---|
| `parsing` | CGMES import of a CGM and of single models, CGMES export, XIIDM / binary IIDM / JIIDM, in-memory buffers, UCTE import and export, MATPOWER and PSS/E round trips | ~30% |
| `inspection` | network dataframes, topologies, extensions, variants, updates and what-if load flows, single line diagrams | ~10% |
| `security` | AC and DC load flows with several parameter sets, AC security analyses (branch, generator and busbar contingencies, operator strategies, all branches and voltage levels monitored), DC security analysis; reading limit violations and the dense branch and bus results | ~30% |
| `sensitivity` | DC sensitivities (generators, PSTs, country zones, with contingencies), AC sensitivity, flow decomposition | ~13% |
| `rao` | search tree and fast RAO on a CRAC made for the training grid, the bundled UCTE cases (loop flows, curative, costly) | ~17% |

Most of the work is done on the **RELICAP** common grid model, published by powsybl-core with its CGMES
test data (`ReliCapGridCatalog.nineRealms()`): eight **node/breaker** CGMES models of synthetic TSOs,
merged on a common boundary, with HVDC links, phase shifters and current limits (255 buses, 2,800
switches). Node/breaker is the format of production grids. The `prepare` step reads the RELICAP files
from the `powsybl-cgmes-conformity` jar, a dependency of the Java build, in the Maven local repository
(`$MAVEN_REPO_LOCAL`, then `~/.m2/repository`). It gives a country to each TSO, widens
the reactive limits that the solved state does not respect (with them, the load flow does not converge),
and writes a CRAC for the grid. Bus/breaker data (UCTE, MATPOWER, PSS/E) only gets a small share. Only realistic,
successful calls belong in a scenario: error paths and exotic options would teach the compiler that rare
code is hot, and so would unit tests.

The scenarios run one after the other in a single process, which writes a single profile: native-image
does not merge several profiles evenly (the order of the files in `--pgo=a.iprof,b.iprof` changes the
result), while the counts of one process add up. The workload takes about 40 s with an instrumented
build. `SCALE` in `scenarios.py` grows all the scenarios together: a profile needs each code path to run,
not to run often, and a larger `SCALE` measured no faster.

## Continuous integration

The Full CI, Dev CI and fork workflows build the native libraries through
`.github/workflows/scripts/build_wheel.sh`, which runs `build_pgo.sh` whenever the native libraries
are actually rebuilt (the CI caches them, keyed on the Java, C++ and `tools/pgo` sources). A PGO build
roughly doubles the native image build time. This is why no PGO build is performed for snapshot builds, dev ci and fork ci. Dev/Fork CI set `PGO_BUILD` to false explicitely to avoid this.

## Running the steps by hand

```bash
# 1. instrumented build
PYPOWSYBL_PGO_INSTRUMENT=ON pip install .

# 2. collect a profile (run from outside the sources so that the installed package is used; the workload
#    writes its files in the current directory)
mkdir /tmp/pgo-workload && cd /tmp/pgo-workload
PYPOWSYBL_RUN_SHUTDOWN_HOOKS=1 python <path to pypowsybl>/tools/pgo/workload.py
# -> /tmp/pgo-workload/default.iprof

# 3. optimized build
cd <path to pypowsybl>
PYPOWSYBL_PGO_PROFILES=/tmp/pgo-workload/default.iprof pip install .
```

## Notes

- The instrumented library is noticeably slower than a regular build, this is expected. Do not use anywhere other than during training.
- `PYPOWSYBL_RUN_SHUTDOWN_HOOKS` is harmless on a regular build (the hooks run, nothing is written).
