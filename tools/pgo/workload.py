#
# Copyright (c) 2026, Elia Group (http://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
#
# SPDX-License-Identifier: MPL-2.0
#
"""
Training workload for the profile-guided optimization (PGO) of the pypowsybl native image.

The workload covers the typical uses of pypowsybl, one scenario each (see scenarios.py): grid file
parsing, network inspection and modification, load flow and security analysis, sensitivity analysis
and remedial action optimisation. Code that no scenario runs gets no profile and is optimized less.
Most of the work is done on a node/breaker common grid model of powsybl-core's CGMES test data, read from
the powsybl-cgmes-conformity jar of the Maven local repository by a prepare step.

The scenarios run one after the other in a single process, which writes one profile (default.iprof, when
the native image shutdown hooks run, which pypowsybl only does on exit when the PYPOWSYBL_RUN_SHUTDOWN_HOOKS
environment variable is set), collected in --profiles-dir as workload.iprof. One profile rather than one per
scenario: native-image does not merge several profiles evenly (the order of --pgo=a,b changes the result),
while the counts of a single process add up.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional, Tuple

PREPARE = 'prepare'
WORKLOAD = 'workload'
# the step timings the workload process prints, echoed from its log
STEP_LINE = re.compile(r'^  \S+ +[0-9.]+s$')


def _run_in_process(name: str, work_dir: Path) -> None:
    import pypowsybl as pp  # pylint: disable=import-outside-toplevel
    import scenarios  # pylint: disable=import-outside-toplevel
    print(f'pypowsybl {pp.__version__} loaded from {pp.__file__}', flush=True)
    steps = {PREPARE: scenarios.prepare, **scenarios.SCENARIOS} if name == WORKLOAD else \
        {name: scenarios.prepare if name == PREPARE else scenarios.SCENARIOS[name]}
    for step, run in steps.items():
        start = time.perf_counter()
        run(scenarios.Context(grids_dir=work_dir / 'grids', work_dir=work_dir / step))
        print(f'  {step:<12} {time.perf_counter() - start:6.1f}s', flush=True)


def _run_subprocess(name: str, work_dir: Path, profiles_dir: Optional[Path]) -> Tuple[str, float, int, Optional[Path]]:
    """Runs the workload (or one step) in its own process and directory, returns (name, duration, exit code,
    profile): the profile is written when that process exits."""
    scenario_dir = work_dir / name
    shutil.rmtree(scenario_dir, ignore_errors=True)
    scenario_dir.mkdir(parents=True)
    start = time.perf_counter()
    with open(scenario_dir / 'output.log', 'w', encoding='utf-8') as log:
        code = subprocess.call([sys.executable, str(Path(__file__).resolve()), '--scenario', name,
                                '--work-dir', str(work_dir)], cwd=scenario_dir, stdout=log, stderr=subprocess.STDOUT)
    duration = time.perf_counter() - start
    profile = scenario_dir / 'default.iprof'
    if code == 0 and profile.is_file() and profile.stat().st_size > 0 and profiles_dir:
        target = profiles_dir / f'{name}.iprof'
        shutil.move(str(profile), target)
        return name, duration, code, target
    return name, duration, code, None


def _report(result: Tuple[str, float, int, Optional[Path]], work_dir: Path) -> bool:
    name, duration, code, profile = result
    log = (work_dir / name / 'output.log').read_text(encoding='utf-8', errors='replace').splitlines()
    if code != 0:
        print('\n'.join('    | ' + line for line in log[-40:]), file=sys.stderr)
    else:
        print('\n'.join(line for line in log if STEP_LINE.match(line)), flush=True)
    status = 'ok' if code == 0 else f'FAILED (exit code {code})'
    print(f'{name} {status} in {duration:.1f}s' + (f', profile: {profile}' if profile else ''), flush=True)
    return code == 0


def main() -> None:
    import scenarios  # pylint: disable=import-outside-toplevel
    names = list(scenarios.SCENARIOS)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--work-dir', type=Path, default=Path('pgo-workload'),
                        help='Working directory, one subdirectory per scenario (default: ./pgo-workload)')
    parser.add_argument('--profiles-dir', type=Path,
                        help='Where to collect the profile, as workload.iprof (default: not collected)')
    # internal: how the workload runs in its own process (or one step of it, when debugging a scenario)
    parser.add_argument('--scenario', choices=[WORKLOAD, PREPARE, *names], help=argparse.SUPPRESS)
    args = parser.parse_args()
    work_dir = args.work_dir.resolve()

    if args.scenario:
        _run_in_process(args.scenario, work_dir)
        return

    if not os.environ.get('PYPOWSYBL_RUN_SHUTDOWN_HOOKS'):
        print('warning: PYPOWSYBL_RUN_SHUTDOWN_HOOKS is not set, an instrumented build will not write its profile',
              file=sys.stderr)
    work_dir.mkdir(parents=True, exist_ok=True)
    profiles_dir = args.profiles_dir.resolve() if args.profiles_dir else None
    if profiles_dir:
        profiles_dir.mkdir(parents=True, exist_ok=True)

    start = time.perf_counter()
    print(f'Running PGO training workload in {work_dir}')
    ok = _report(_run_subprocess(WORKLOAD, work_dir, profiles_dir), work_dir)
    print(f'Training workload done in {time.perf_counter() - start:.1f}s')
    if not ok:
        sys.exit(1)


if __name__ == '__main__':
    main()
