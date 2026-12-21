# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import copy
from typing import Optional

from pypowsybl.network import Network
from pypowsybl.opf.impl.check import NetworkCheckError
from pypowsybl.opf.impl.problem import OpfProblem
from pypowsybl.opf.impl.result import OpfResult
from pypowsybl.opf.impl.settings import Settings, get_settings
from pypowsybl.opf.impl.solve import is_converged, solve
from pypowsybl.opf.impl.solve_parameters import SolveParameters
from pypowsybl.opf.impl.translator import translate


def run(network: Network,
        problem: OpfProblem,
        parameters: Optional[SolveParameters] = None,
        settings: Optional[Settings] = None) -> OpfResult:
    """Run an optimal power flow on the provided network.

    The run works on copies of the problem and the parameters, taken when it starts. The copy of the problem shares
    its checks with the problem passed. Settings are immutable.
    The checks of the problem run before the solve, on the network and the copy of the problem. The first one that
    fails stops the run and leaves the network unchanged.

    Args:
        network: The network on which to solve the optimal power flow.
        problem: What is solved, for instance ``catalog.loadflow()``.
        parameters: How it is solved numerically. Defaults to a fresh SolveParameters().
        settings: Settings for this run only. Defaults to the global settings.

    Returns:
        The result of the run.

    Raises:
        ValueError: if the problem has a control, a limit or a network model that is not supported, if the solver
            rejects one of the engine options, or if the network has neither an AC bus nor a DC node.
        NetworkCheckError: if a check fails, with the check attached. Any other exception raised by a check goes
            through unchanged.
    """
    # The checks are shared, not copied: a check is behavior, and the error of a failing check must carry the
    # very object the caller put in the problem.
    problem = copy.deepcopy(problem, {id(check): check for check in problem.checks})
    parameters = copy.deepcopy(parameters) if parameters is not None else SolveParameters()
    settings = settings if settings is not None else get_settings()
    if problem.limits.default_voltage_bounds is None:
        problem.limits.default_voltage_bounds = settings.default_voltage_bounds

    translation = translate(problem, parameters, settings.verbosity)
    _run_checks(network, problem)
    outcome = solve(network, translation, settings)

    return OpfResult(converged=is_converged(outcome.status),
                     status=outcome.status.name,
                     objective=outcome.objective,
                     problem=problem,
                     parameters=parameters,
                     settings=settings)


def _run_checks(network: Network, problem: OpfProblem) -> None:
    for check in problem.checks:
        try:
            check.function(network, problem)
        except NetworkCheckError as error:
            error.check = check
            raise
