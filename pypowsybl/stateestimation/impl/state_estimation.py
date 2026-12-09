# Copyright (c) 2026, Elia Group (https://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from typing import Optional

from pypowsybl import _pypowsybl
from pypowsybl.network import Network
from pypowsybl.report import ReportNode
from .parameters import Parameters
from .state_estimation_result import StateEstimationResult
from .observability_result import ObservabilityResult


def estimate(network: Network, parameters: Optional[Parameters] = None, provider: str = '',
             report_node: Optional[ReportNode] = None) -> StateEstimationResult:
    """
    Run a state estimation on a network.

    The measurements are read from the ``measurements`` extension of the equipment of the network.

    Args:
        network:     a network
        parameters:  the state estimation parameters
        provider:    the state estimation implementation provider, default is the default state estimation provider
        report_node: the reporter to be used to create an execution report, default is None (no report)

    Returns:
        A state estimation result.

    Examples:
        .. code-block:: python

            parameters = pp.stateestimation.Parameters(write_results_to_network=True)
            result = pp.stateestimation.estimate(network, parameters)
            estimated_voltages = network.get_buses()[['v_mag', 'v_angle']]
    """
    p = parameters if parameters is not None else Parameters()
    return StateEstimationResult(
        _pypowsybl.run_state_estimation(network._handle, p._to_c_parameters(), provider,  # pylint: disable=protected-access
                                        None if report_node is None else report_node._report_node))  # pylint: disable=protected-access


def analyse_observability(network: Network, parameters: Optional[Parameters] = None, provider: str = '',
                          report_node: Optional[ReportNode] = None) -> ObservabilityResult:
    """
    Run an observability analysis on a network.

    The analysis finds the parts of the network whose state the measurements determine.
    It does not use the measured values and does not run an estimation.

    Args:
        network:     a network
        parameters:  the state estimation parameters
        provider:    the state estimation implementation provider, default is the default state estimation provider
        report_node: the reporter to be used to create an execution report, default is None (no report)

    Returns:
        An observability result.
    """
    p = parameters if parameters is not None else Parameters()
    return ObservabilityResult(
        _pypowsybl.run_observability_analysis(network._handle, p._to_c_parameters(), provider,  # pylint: disable=protected-access
                                              None if report_node is None else report_node._report_node))  # pylint: disable=protected-access
