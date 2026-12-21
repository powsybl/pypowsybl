#
# Copyright (c) 2026, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import warnings
from typing import Callable, Optional

from pypowsybl.network import Network
from pypowsybl.opf.impl.parameters import OptimalPowerFlowMode, OptimalPowerFlowParameters
from pypowsybl.opf.impl.problem import AcDcModel, OpfProblem, predefined_problems
from pypowsybl.opf.impl.run import run
from pypowsybl.opf.impl.settings import Settings, WriteBack
from pypowsybl.opf.impl.solve_parameters import SolveParameters

_DEPRECATION_MESSAGE = ('run_ac and OptimalPowerFlow are deprecated, use pypowsybl.opf.run with a problem of '
                        'pypowsybl.opf.catalog instead: see "Migrating from run_ac" in the OPF user guide')

# Settings of the legacy entry points, independent of the global settings.
_LEGACY_SETTINGS = Settings(write_back=WriteBack.ON_SUCCESS)

_PREDEFINED_PROBLEMS: dict[OptimalPowerFlowMode, Callable[[], OpfProblem]] = {
    OptimalPowerFlowMode.LOADFLOW: predefined_problems.loadflow,
    OptimalPowerFlowMode.REDISPATCHING: predefined_problems.redispatching,
    OptimalPowerFlowMode.ACDC: predefined_problems.dc_loss_minimization,
}


# pip install pyoptinterface llvmlite tccbox
#
# git clone https://github.com/coin-or-tools/ThirdParty-Mumps.git
# cd ThirdParty-Mumps
# ./get.Mumps
# ./configure --prefix $HOME/mumps
# make -j 8
# make install
#
# git clone https://github.com/coin-or/Ipopt
# cd Ipopt/
# ./configure --prefix $HOME/ipopt --with-mumps-cflags="-I$HOME/mumps/include/coin-or/mumps/" --with-mumps-lflags="-L$HOME/mumps/lib -lcoinmumps"
# make -j 8
# make install
#
# export LD_LIBRARY_PATH=$LD_LIBRARY_PATH:$HOME/mumps/lib:$HOME/ipopt/lib
#
class OptimalPowerFlow:
    """Deprecated: use :func:`pypowsybl.opf.run` instead."""

    def __init__(self, network: Network) -> None:
        self._network = network

    def run(self, parameters: OptimalPowerFlowParameters) -> bool:
        warnings.warn(_DEPRECATION_MESSAGE, DeprecationWarning, stacklevel=2)
        return _run_legacy(self._network, parameters)


def _run_legacy(network: Network, parameters: OptimalPowerFlowParameters) -> bool:
    solve_parameters = SolveParameters(engine=parameters.solver_type,
                                       engine_options=dict(parameters.solver_options))
    return run(network, _to_problem(parameters), solve_parameters, _LEGACY_SETTINGS).converged


def _to_problem(parameters: OptimalPowerFlowParameters) -> OpfProblem:
    """Predefined problem of the mode, completed by the legacy parameters."""
    create_problem = _PREDEFINED_PROBLEMS.get(parameters.mode)
    if create_problem is None:
        raise ValueError(f"Expected a valid OPF mode and got {parameters.mode}")
    problem = create_problem()
    problem.limits.reactive_bounds_reduction = parameters.reactive_bounds_reduction
    problem.limits.default_voltage_bounds = parameters.default_voltage_bounds
    problem.model = AcDcModel(twt_split_shunt_admittance=parameters.twt_split_shunt_admittance)
    return problem


# run_ac, OptimalPowerFlowParameters and OptimalPowerFlowMode are the deprecated legacy entry point. They are left out
# of the reference documentation; the user guide only explains how to migrate from them.
def run_ac(network: Network, parameters: Optional[OptimalPowerFlowParameters] = None) -> bool:
    """Run AC optimal power flow on the provided network.

    Deprecated: use :func:`pypowsybl.opf.run` with a problem of ``pypowsybl.opf.catalog`` instead.

    Args:
        network (Network): The network on which to solve the optimal power flow.
        parameters (OptimalPowerFlowParameters, optional): Optimization parameters and solver settings.
            Defaults to a fresh OptimalPowerFlowParameters().

    Returns:
        bool: True if the optimization terminated with an optimal or locally solved status, False otherwise.
    """
    warnings.warn(_DEPRECATION_MESSAGE, DeprecationWarning, stacklevel=2)
    if parameters is None:
        parameters = OptimalPowerFlowParameters()
    return _run_legacy(network, parameters)
