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

Each scenario runs in its own process and working directory, in parallel, and writes its own profile
(default.iprof, when the native image shutdown hooks run, which pypowsybl only does on exit when the
PYPOWSYBL_RUN_SHUTDOWN_HOOKS environment variable is set). The profiles are collected in --profiles-dir
as <scenario>.iprof, native-image accepts them all at once (--pgo=a.iprof,b.iprof).
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional, Tuple

PREPARE = 'prepare'


def _run_in_process(name: str, work_dir: Path) -> None:
    import pypowsybl as pp  # pylint: disable=import-outside-toplevel
    import scenarios  # pylint: disable=import-outside-toplevel
    ctx = scenarios.Context(grids_dir=work_dir / 'grids', work_dir=work_dir / name)
    print(f'{name}: pypowsybl {pp.__version__} loaded from {pp.__file__}', flush=True)
    start = time.perf_counter()
    if name == PREPARE:
        scenarios.prepare(ctx)
    else:
        scenarios.SCENARIOS[name](ctx)
    print(f'{name}: done in {time.perf_counter() - start:.1f}s', flush=True)


def _run_subprocess(name: str, work_dir: Path, profiles_dir: Optional[Path]) -> Tuple[str, float, int, Optional[Path]]:
    """Runs one scenario in its own process and directory, returns (name, duration, exit code, profile)."""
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
    status = 'ok' if code == 0 else f'FAILED (exit code {code})'
    print(f'  {name:<12} {duration:6.1f}s  {status}' + (f'  -> {profile}' if profile else ''), flush=True)
    if code != 0:
        log = (work_dir / name / 'output.log').read_text(encoding='utf-8', errors='replace')
        print('\n'.join('    | ' + line for line in log.splitlines()[-40:]), file=sys.stderr)
    return code == 0


def main() -> None:
    import scenarios  # pylint: disable=import-outside-toplevel
    names = list(scenarios.SCENARIOS)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--work-dir', type=Path, default=Path('pgo-workload'),
                        help='Working directory, one subdirectory per scenario (default: ./pgo-workload)')
    parser.add_argument('--profiles-dir', type=Path,
                        help='Where to collect the profiles, as <scenario>.iprof (default: not collected)')
    # internal: how the workload runs each scenario in its own process
    parser.add_argument('--scenario', choices=[PREPARE, *names], help=argparse.SUPPRESS)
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
    ok = _report(_run_subprocess(PREPARE, work_dir, profiles_dir), work_dir)
    if ok:
        # all the scenarios at once: there are few of them, and the slowest one sets the duration
        with ThreadPoolExecutor(max_workers=len(names)) as pool:
            results = list(pool.map(lambda name: _run_subprocess(name, work_dir, profiles_dir), names))
        reported = [_report(r, work_dir) for r in results]  # report all the scenarios, not up to the first failure
        ok = all(reported)
    print(f'Training workload done in {time.perf_counter() - start:.1f}s')
    if not ok:
        sys.exit(1)


if __name__ == '__main__':
    main()
