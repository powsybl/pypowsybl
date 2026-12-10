# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from typing import Optional

from pypowsybl.network import Network
from pypowsybl.opf.impl.problem import OpfProblem
from pypowsybl.opf.impl.result import OpfResult
from pypowsybl.opf.impl.settings import Settings
from pypowsybl.opf.impl.solve_parameters import SolveParameters


def run(network: Network,
        problem: OpfProblem,
        parameters: Optional[SolveParameters] = None,
        settings: Optional[Settings] = None) -> OpfResult:
    """Run an optimal power flow on the provided network.

    Args:
        network: The network on which to solve the optimal power flow.
        problem: What is solved, for instance ``catalog.loadflow()``.
        parameters: How it is solved numerically. Defaults to a fresh SolveParameters().
        settings: Settings for this run only. Defaults to the global settings.

    Returns:
        The result of the run.
    """
    raise NotImplementedError("pypowsybl.opf.run is not implemented yet")
