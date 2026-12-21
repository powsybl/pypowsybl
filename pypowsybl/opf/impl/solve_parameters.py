# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from dataclasses import dataclass, field

from pypowsybl.opf.impl.model.model_parameters import SolverType


@dataclass
class SolveParameters:
    """How a problem is solved numerically.

    Attributes:
        engine: Solver used.
        engine_options: Options passed to the solver as they are.
    """
    engine: SolverType = SolverType.IPOPT
    engine_options: dict[str, object] = field(default_factory=dict)
