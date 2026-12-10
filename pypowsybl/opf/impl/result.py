# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from dataclasses import dataclass

from pypowsybl.opf.impl.problem import OpfProblem
from pypowsybl.opf.impl.settings import Settings
from pypowsybl.opf.impl.solve_parameters import SolveParameters


@dataclass
class OpfResult:
    """Result of an optimal power flow run.

    Attributes:
        converged: True if the solver ended with an optimal or locally solved status.
        status: Name of the solver termination status.
        objective: Value of the objective at the end of the solve.
        problem: Copy of the problem used for the run.
        parameters: Copy of the solve parameters used for the run.
        settings: Copy of the settings used for the run.
    """
    converged: bool
    status: str
    objective: float
    problem: OpfProblem
    parameters: SolveParameters
    settings: Settings
