#
# Copyright (c) 2026, Elia Group (http://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
#
# SPDX-License-Identifier: MPL-2.0
#
"""
Training workload runner for the PGO functionality. This file only calls the scenarios in scenarios.py.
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
