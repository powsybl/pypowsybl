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

The profile is written to default.iprof in the current directory when the native image shutdown hooks
run, which pypowsybl only does (on exit) when the PYPOWSYBL_RUN_SHUTDOWN_HOOKS environment variable is set.
The grids and exported files are written to the current directory too.

The scenarios run one after the other in a single process. One profile rather than one per scenario:
native-image does not merge several profiles evenly (the order of --pgo=a,b changes the result), while
the counts of a single process add up.
"""
import os
import sys
import time
from pathlib import Path

import pypowsybl as pp
import scenarios


def main() -> None:
    if not os.environ.get('PYPOWSYBL_RUN_SHUTDOWN_HOOKS'):
        print('warning: PYPOWSYBL_RUN_SHUTDOWN_HOOKS is not set, an instrumented build will not write its profile',
              file=sys.stderr)

    print(f'pypowsybl {pp.__version__} loaded from {pp.__file__}', flush=True)
    work_dir = Path.cwd()
    context = scenarios.Context(grids_dir=work_dir / 'grids', work_dir=work_dir)
    for name, run in {'prepare': scenarios.prepare, **scenarios.SCENARIOS}.items():
        start = time.perf_counter()
        run(context)
        print(f'{name} done in {time.perf_counter() - start:.1f}s', flush=True)


if __name__ == '__main__':
    main()
