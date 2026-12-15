#
# Copyright (c) 2026, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import logging
import time
from typing import NamedTuple

import pyoptinterface as poi
from pypowsybl._pypowsybl import ElementType

from pypowsybl.network import Network
from pypowsybl.opf.impl.bounds.battery_power_bounds import BatteryPowerBounds
from pypowsybl.opf.impl.bounds.bus_voltage_bounds import BusVoltageBounds
from pypowsybl.opf.impl.bounds.boundary_line_voltage_bounds import BoundaryLineVoltageBounds
from pypowsybl.opf.impl.bounds.generator_power_bounds import GeneratorPowerBounds
from pypowsybl.opf.impl.bounds.slack_bus_angle_bounds import SlackBusAngleBounds
from pypowsybl.opf.impl.bounds.transformer_3w_middle_voltage_bounds import Transformer3wMiddleVoltageBounds
from pypowsybl.opf.impl.bounds.vsc_cs_power_bounds import VscCsPowerBounds
from pypowsybl.opf.impl.bounds.dc_node_voltage_bounds import DcNodeVoltageBounds
from pypowsybl.opf.impl.bounds.dc_line_current_bounds import DcLineCurrentBounds
from pypowsybl.opf.impl.bounds.voltage_source_converter_power_bounds import VoltageSourceConverterPowerBounds
from pypowsybl.opf.impl.constraints.branch_flow_constraints import BranchFlowConstraints
from pypowsybl.opf.impl.constraints.current_limit_constraints import CurrentLimitConstraints
from pypowsybl.opf.impl.constraints.boundary_line_flow_constraints import BoundaryLineFlowConstraints
from pypowsybl.opf.impl.constraints.hvdc_line_constraints import HvdcLineConstraints
from pypowsybl.opf.impl.constraints.power_balance_constraints import PowerBalanceConstraints
from pypowsybl.opf.impl.constraints.shunt_flow_constraints import ShuntFlowConstraints
from pypowsybl.opf.impl.constraints.static_var_compensator_reactive_limits_constraints import \
    StaticVarCompensatorReactiveLimitsConstraints
from pypowsybl.opf.impl.constraints.transformer_3w_flow_constraints import Transformer3wFlowConstraints
from pypowsybl.opf.impl.constraints.dc_line_constraints import DcLineConstraints
from pypowsybl.opf.impl.constraints.dc_switch_constraints import DcSwitchConstraints
from pypowsybl.opf.impl.constraints.voltage_source_converter_constraints import VoltageSourceConverterConstraints
from pypowsybl.opf.impl.constraints.dc_current_balance_constraints import DcCurrentBalanceConstraints
from pypowsybl.opf.impl.constraints.dc_ground_constraints import DcGroundConstraints
from pypowsybl.opf.impl.costs.minimize_against_reference_cost_function import MinimizeAgainstReferenceCostFunction
from pypowsybl.opf.impl.costs.redispatching_cost_function import RedispatchingCostFunction
from pypowsybl.opf.impl.costs.minimize_dc_losses import MinimizeDcLossesFunction
from pypowsybl.opf.impl.model.bounds import Bounds
from pypowsybl.opf.impl.model.constraints import Constraints
from pypowsybl.opf.impl.model.cost_function import CostFunction
from pypowsybl.opf.impl.model.model_parameters import ModelParameters
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.opf_model import OpfModel
from pypowsybl.opf.impl.network_statistics import NetworkStatistics
from pypowsybl.opf.impl.parameters import OptimalPowerFlowParameters, OptimalPowerFlowMode
from pypowsybl.opf.impl.acdc_network_validator import validate_acdc_network
from pypowsybl.opf.impl.settings import WriteBack
logger = logging.getLogger(__name__)


class SolveOutcome(NamedTuple):
    """Outcome of a solve: the solver termination status and the objective value at the end of the solve."""
    status: poi.TerminationStatusCode
    objective: float


def is_converged(status: poi.TerminationStatusCode) -> bool:
    return status in (poi.TerminationStatusCode.OPTIMAL, poi.TerminationStatusCode.LOCALLY_SOLVED)


def solve(network: Network, parameters: OptimalPowerFlowParameters, write_back: WriteBack) -> SolveOutcome:
    """Build the optimization model of the given mode, solve it, and write the solution back to the network
    as the write back rule says."""
    validate_acdc_network(network)

    with NetworkCache(network) as network_cache:
        variable_bounds = [BusVoltageBounds(),
                           SlackBusAngleBounds(),
                           GeneratorPowerBounds(),
                           BatteryPowerBounds(),
                           VscCsPowerBounds(),
                           BoundaryLineVoltageBounds(),
                           Transformer3wMiddleVoltageBounds(),
                           VoltageSourceConverterPowerBounds(),
                           DcNodeVoltageBounds(),
                           DcLineCurrentBounds()]
        constraints: list[Constraints] = [BranchFlowConstraints(),
                                          ShuntFlowConstraints(),
                                          StaticVarCompensatorReactiveLimitsConstraints(),
                                          HvdcLineConstraints(),
                                          PowerBalanceConstraints(),
                                          BoundaryLineFlowConstraints(),
                                          Transformer3wFlowConstraints(),
                                          DcLineConstraints(),
                                          DcSwitchConstraints(),
                                          VoltageSourceConverterConstraints(),
                                          DcCurrentBalanceConstraints(),
                                          DcGroundConstraints()]
        if parameters.mode == OptimalPowerFlowMode.REDISPATCHING:
            constraints.append(CurrentLimitConstraints())
            cost_function: CostFunction = RedispatchingCostFunction(1.0, 1.0, 1.0)
        elif parameters.mode == OptimalPowerFlowMode.LOADFLOW:
            cost_function = MinimizeAgainstReferenceCostFunction()
        elif parameters.mode == OptimalPowerFlowMode.ACDC:
            cost_function = MinimizeDcLossesFunction()
        else:
            raise ValueError(f"Expected a valid OPF mode and got {parameters.mode}")
        model_parameters = ModelParameters(parameters.reactive_bounds_reduction,
                                           parameters.twt_split_shunt_admittance,
                                           Bounds(parameters.default_voltage_bounds[0], parameters.default_voltage_bounds[1]),
                                           parameters.solver_type,
                                           parameters.solver_options)
        opf_model = OpfModel.build(network_cache, model_parameters, variable_bounds, constraints, cost_function)

        network_stats = NetworkStatistics(network_cache)
        network_stats.add(ElementType.GENERATOR, 'target_v')
        network_stats.add(ElementType.BATTERY, 'target_v')
        network_stats.add(ElementType.VSC_CONVERTER_STATION, 'target_v')
        network_stats.add(ElementType.GENERATOR, 'target_p')
        network_stats.add(ElementType.BATTERY, 'target_p')
        network_stats.add(ElementType.VSC_CONVERTER_STATION, 'target_p')

        logger.info(f"Starting optimization with {parameters.solver_type.name}...")
        start = time.perf_counter()

        opf_model.model.set_model_attribute(poi.ModelAttribute.Silent, False)
        opf_model.model.optimize()
        status = opf_model.model.get_model_attribute(poi.ModelAttribute.TerminationStatus)

        logger.info(f"Optimization ends with status {status.name} in {time.perf_counter() - start:.3f} seconds.")

        # for debugging
        opf_model.analyze_violations(model_parameters)

        objective = opf_model.model.get_model_attribute(poi.ModelAttribute.ObjectiveValue)
        converged = is_converged(status)
        if converged and write_back == WriteBack.ON_SUCCESS:
            opf_model.update_network()

        network_stats.print()

        return SolveOutcome(status, objective)
