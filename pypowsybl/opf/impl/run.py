# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import copy
from typing import Callable, Optional

from pypowsybl.network import Network
from pypowsybl.opf.impl import settings as settings_module
from pypowsybl.opf.impl.parameters import OptimalPowerFlowMode, OptimalPowerFlowParameters
from pypowsybl.opf.impl.problem import AcDcModel, OpfProblem, catalog
from pypowsybl.opf.impl.result import OpfResult
from pypowsybl.opf.impl.settings import Settings, WriteBack
from pypowsybl.opf.impl.solve import is_converged, solve
from pypowsybl.opf.impl.solve_parameters import SolveParameters

_READY_MADE_PROBLEMS: list[tuple[OptimalPowerFlowMode, Callable[[], OpfProblem]]] = [
    (OptimalPowerFlowMode.LOADFLOW, catalog.loadflow),
    (OptimalPowerFlowMode.REDISPATCHING, catalog.redispatching),
    (OptimalPowerFlowMode.ACDC, catalog.acdc),
]


def run(network: Network,
        problem: OpfProblem,
        parameters: Optional[SolveParameters] = None,
        settings: Optional[Settings] = None) -> OpfResult:
    """Run an optimal power flow on the provided network.

    The run works on copies of the problem, the parameters and the settings, taken when it starts.

    Args:
        network: The network on which to solve the optimal power flow.
        problem: What is solved, for instance ``catalog.loadflow()``.
        parameters: How it is solved numerically. Defaults to a fresh SolveParameters().
        settings: Settings for this run only. Defaults to the global settings.

    Returns:
        The result of the run.
    """
    problem = copy.deepcopy(problem)
    parameters = copy.deepcopy(parameters) if parameters is not None else SolveParameters()
    settings = copy.deepcopy(settings if settings is not None else settings_module.settings)
    if problem.limits.default_voltage_bounds is None:
        problem.limits.default_voltage_bounds = settings.default_voltage_bounds
    if settings.write_back != WriteBack.ON_SUCCESS:
        raise NotImplementedError(f"Write back {settings.write_back.name} is not implemented yet")

    outcome = solve(network, _to_legacy_parameters(problem, parameters))

    return OpfResult(converged=is_converged(outcome.status),
                     status=outcome.status.name,
                     objective=outcome.objective,
                     problem=problem,
                     parameters=parameters,
                     settings=settings)


def _legacy_mode(problem: OpfProblem) -> OptimalPowerFlowMode:
    """Mode whose ready-made problem has the same cost function, controls and enforced limits.

    Provisional: the translator will build the model from the problem itself.
    """
    for mode, create_ready_made_problem in _READY_MADE_PROBLEMS:
        ready_made = create_ready_made_problem()
        if (type(problem.cost_function) is type(ready_made.cost_function)  # pylint: disable=unidiomatic-typecheck
                and problem.controls == ready_made.controls
                and problem.limits.enforced == ready_made.limits.enforced):
            return mode
    raise NotImplementedError("Only the ready-made problems of the catalog can be run for now")


def _to_legacy_parameters(problem: OpfProblem, parameters: SolveParameters) -> OptimalPowerFlowParameters:
    if type(problem.model) is not AcDcModel:  # pylint: disable=unidiomatic-typecheck
        raise NotImplementedError("Only the AcDcModel network model can be run for now")
    assert problem.limits.default_voltage_bounds is not None
    return OptimalPowerFlowParameters(
        reactive_bounds_reduction=problem.limits.reactive_bounds_reduction,
        twt_split_shunt_admittance=problem.model.twt_split_shunt_admittance,
        mode=_legacy_mode(problem),
        default_voltage_bounds=problem.limits.default_voltage_bounds,
        solver_type=parameters.engine).with_solver_options(parameters.engine_options)
