# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Translator: turns a problem into what the backend needs to build the optimization model."""
from dataclasses import dataclass
from typing import Any, Optional, cast

import pyoptinterface as poi
from pyoptinterface import ExprBuilder

from pypowsybl._pypowsybl import ElementType
from pypowsybl.opf.impl.bounds.battery_power_bounds import BatteryPowerBounds
from pypowsybl.opf.impl.bounds.boundary_line_voltage_bounds import BoundaryLineVoltageBounds
from pypowsybl.opf.impl.bounds.bus_voltage_bounds import BusVoltageBounds
from pypowsybl.opf.impl.bounds.dc_line_current_bounds import DcLineCurrentBounds
from pypowsybl.opf.impl.bounds.dc_node_voltage_bounds import DcNodeVoltageBounds
from pypowsybl.opf.impl.bounds.generator_power_bounds import GeneratorPowerBounds
from pypowsybl.opf.impl.bounds.slack_bus_angle_bounds import SlackBusAngleBounds
from pypowsybl.opf.impl.bounds.transformer_3w_middle_voltage_bounds import Transformer3wMiddleVoltageBounds
from pypowsybl.opf.impl.bounds.voltage_source_converter_power_bounds import VoltageSourceConverterPowerBounds
from pypowsybl.opf.impl.bounds.vsc_cs_power_bounds import VscCsPowerBounds
from pypowsybl.opf.impl.constraints.boundary_line_flow_constraints import BoundaryLineFlowConstraints
from pypowsybl.opf.impl.constraints.branch_flow_constraints import BranchFlowConstraints
from pypowsybl.opf.impl.constraints.current_limit_constraints import CurrentLimitConstraints
from pypowsybl.opf.impl.constraints.converter_setpoint_constraints import ConverterSetpointConstraints
from pypowsybl.opf.impl.constraints.dc_current_balance_constraints import DcCurrentBalanceConstraints
from pypowsybl.opf.impl.constraints.dc_ground_constraints import DcGroundConstraints
from pypowsybl.opf.impl.constraints.dc_line_constraints import DcLineConstraints
from pypowsybl.opf.impl.constraints.dc_switch_constraints import DcSwitchConstraints
from pypowsybl.opf.impl.constraints.hvdc_line_constraints import HvdcLineConstraints
from pypowsybl.opf.impl.constraints.power_balance_constraints import PowerBalanceConstraints
from pypowsybl.opf.impl.constraints.shunt_flow_constraints import ShuntFlowConstraints
from pypowsybl.opf.impl.constraints.static_var_compensator_reactive_limits_constraints import \
    StaticVarCompensatorReactiveLimitsConstraints
from pypowsybl.opf.impl.constraints.transformer_3w_flow_constraints import Transformer3wFlowConstraints
from pypowsybl.opf.impl.constraints.voltage_source_converter_constraints import VoltageSourceConverterConstraints
from pypowsybl.opf.impl.model.bounds import Bounds
from pypowsybl.opf.impl.model.constraints import Constraints
from pypowsybl.opf.impl.model.cost_function import CostFunction
from pypowsybl.opf.impl.model.model_parameters import ModelParameters
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_bounds import VariableBounds
from pypowsybl.opf.impl.model.variable_context import VariableContext
from pypowsybl.opf.impl.problem import AcDcModel, ControlTreatment, Fixed, OpfProblem, Penalized, Variable
from pypowsybl.opf.impl.solve_parameters import SolveParameters
from pypowsybl.opf.impl.target import Quantity, Target
from pypowsybl.opf.impl.util import ConverterStationRow

LINE_CURRENT = Target(ElementType.LINE, Quantity.CURRENT)

# Limits that can be added to those always enforced.
_OPTIONAL_LIMITS = {LINE_CURRENT}

# Quantities and treatments accepted for the controls of each family.
_ACCEPTED_CONTROLS: dict[ElementType, tuple[frozenset[Quantity], tuple[type, ...]]] = {
    ElementType.GENERATOR: (frozenset({Quantity.ACTIVE_POWER, Quantity.VOLTAGE}), (Penalized, Variable)),
    ElementType.BATTERY: (frozenset({Quantity.ACTIVE_POWER, Quantity.VOLTAGE}), (Penalized, Variable)),
    ElementType.VSC_CONVERTER_STATION: (frozenset({Quantity.ACTIVE_POWER, Quantity.VOLTAGE}), (Penalized, Variable)),
    ElementType.VOLTAGE_SOURCE_CONVERTER: (frozenset({Quantity.ACTIVE_POWER, Quantity.DC_VOLTAGE, Quantity.VOLTAGE,
                                                      Quantity.REACTIVE_POWER}),
                                           (Penalized, Variable, Fixed)),
}


@dataclass
class Translation:
    """What the backend needs to build the optimization model of a problem."""
    model_parameters: ModelParameters
    variable_bounds: list[VariableBounds]
    constraints: list[Constraints]
    cost_function: CostFunction


def translate(problem: OpfProblem, parameters: SolveParameters) -> Translation:
    """Translate a problem whose fallbacks are resolved (``limits.default_voltage_bounds`` is set).

    Raises:
        ValueError: if the problem uses a limit, a control or a network model that cannot be translated.
    """
    for target, treatment in problem.controls.items():
        _check_control(target, treatment)
    if not isinstance(problem.model, AcDcModel):
        raise ValueError(f"Unsupported network model: {type(problem.model).__name__}")
    unsupported_limits = problem.limits.enforced - _OPTIONAL_LIMITS
    if unsupported_limits:
        raise ValueError(f"Only {_describe(LINE_CURRENT)} can be added to the enforced limits, got "
                         f"{', '.join(sorted(_describe(target) for target in unsupported_limits))}")
    if problem.limits.default_voltage_bounds is None:
        raise ValueError("Default voltage bounds must be resolved before the translation")

    min_v, max_v = problem.limits.default_voltage_bounds
    model_parameters = ModelParameters(problem.limits.reactive_bounds_reduction,
                                       problem.model.twt_split_shunt_admittance,
                                       Bounds(min_v, max_v),
                                       parameters.engine,
                                       parameters.engine_options)
    variable_bounds: list[VariableBounds] = [BusVoltageBounds(),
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
    if LINE_CURRENT in problem.limits.enforced:
        constraints.append(CurrentLimitConstraints())
    fixed = frozenset(target.quantity for target, treatment in problem.controls.items()
                      if target.family == ElementType.VOLTAGE_SOURCE_CONVERTER and isinstance(treatment, Fixed))
    if fixed:
        constraints.append(ConverterSetpointConstraints(fixed))
    return Translation(model_parameters, variable_bounds, constraints,
                       ProblemCostFunction(problem.controls, problem.cost_function))


def _describe(target: Target) -> str:
    return f"{target.family.name} {target.quantity.name}"


def _check_control(target: Target, treatment: Any) -> None:
    # treatment is Any: a problem built by hand may hold anything, which is what this check is for.
    if target.family not in _ACCEPTED_CONTROLS:
        raise ValueError(f"Unsupported control: {_describe(target)}")
    quantities, treatment_types = _ACCEPTED_CONTROLS[target.family]
    if target.quantity not in quantities:
        raise ValueError(f"Unsupported control: {_describe(target)}")
    if not isinstance(treatment, treatment_types):
        names = [treatment_type.__name__ for treatment_type in treatment_types]
        raise ValueError(f"The treatment of the control {_describe(target)} must be an instance of "
                         f"{', '.join(names[:-1])} or {names[-1]}, got {treatment!r}")


def _add_penalty(cost: ExprBuilder, penalty: Penalized, delta: ExprBuilder) -> None:
    if penalty.quadratic:
        cost += penalty.quadratic * delta * delta
    if penalty.linear:
        cost += penalty.linear * delta


def _voltage_delta(network_cache: NetworkCache, variable_context: VariableContext, bus_id: Any,
                   target_v: Any) -> ExprBuilder:
    # bus_id and target_v come from untyped dataframe rows.
    delta = poi.ExprBuilder()
    delta += variable_context.v_vars[network_cache.buses.index.get_loc(bus_id)]
    delta -= target_v
    return delta


class ProblemCostFunction(CostFunction):
    """Objective of a problem: the penalties of its controls, plus its cost function if any.

    A ``Penalized(linear, quadratic)`` control adds ``linear * delta + quadratic * delta**2`` for each element that
    carries the control (see ``Penalized`` for ``delta``):

    - active power: connected generators and batteries, rectifier VSC converter stations, voltage source converters
      in ``P_PCC`` control mode;
    - voltage: connected generators, batteries and VSC converter stations with ``voltage_regulator_on``, and voltage
      source converters with ``voltage_regulator_on``, on the bus of their AC side;
    - DC voltage: voltage source converters in ``V_DC`` control mode, connected on their AC side;
    - reactive power: voltage source converters without ``voltage_regulator_on``, connected on their AC side.

    A ``Variable`` or ``Fixed`` control, or a control missing from the problem, adds nothing.
    """

    def __init__(self, controls: dict[Target, ControlTreatment], cost_function: Optional[CostFunction]) -> None:
        name = 'Control penalties' if cost_function is None else f'Control penalties and {cost_function.name}'
        super().__init__(name)
        self._controls = controls
        self._cost_function = cost_function

    def create(self, network_cache: NetworkCache, variable_context: VariableContext) -> ExprBuilder:
        cost = poi.ExprBuilder()
        self._add_generator_penalties(cost, network_cache, variable_context)
        self._add_battery_penalties(cost, network_cache, variable_context)
        self._add_vsc_converter_station_penalties(cost, network_cache, variable_context)
        self._add_voltage_source_converter_penalties(cost, network_cache, variable_context)
        if self._cost_function is not None:
            cost += self._cost_function.create(network_cache, variable_context)
        return cost

    def _penalty(self, family: ElementType, quantity: Quantity) -> Optional[Penalized]:
        target = Target(family, quantity)
        if target not in self._controls:
            return None
        treatment = self._controls[target]
        return treatment if isinstance(treatment, Penalized) else None

    def _add_generator_penalties(self, cost: ExprBuilder, network_cache: NetworkCache,
                                 variable_context: VariableContext) -> None:
        p_penalty = self._penalty(ElementType.GENERATOR, Quantity.ACTIVE_POWER)
        v_penalty = self._penalty(ElementType.GENERATOR, Quantity.VOLTAGE)
        for gen_num, row in enumerate(network_cache.generators.itertuples(index=False)):
            if not row.bus_id:
                continue
            if p_penalty is not None:
                delta = poi.ExprBuilder()
                delta += variable_context.gen_p_vars[gen_num]  # load sign convention
                delta += row.target_p
                _add_penalty(cost, p_penalty, delta)
            if v_penalty is not None and row.voltage_regulator_on:
                _add_penalty(cost, v_penalty, _voltage_delta(network_cache, variable_context, row.bus_id, row.target_v))

    def _add_battery_penalties(self, cost: ExprBuilder, network_cache: NetworkCache,
                               variable_context: VariableContext) -> None:
        p_penalty = self._penalty(ElementType.BATTERY, Quantity.ACTIVE_POWER)
        v_penalty = self._penalty(ElementType.BATTERY, Quantity.VOLTAGE)
        for bat_num, row in enumerate(network_cache.batteries.itertuples(index=False)):
            if not row.bus_id:
                continue
            if p_penalty is not None:
                delta = poi.ExprBuilder()
                delta += variable_context.bat_p_vars[bat_num]  # load sign convention
                delta += row.target_p
                _add_penalty(cost, p_penalty, delta)
            if v_penalty is not None and row.voltage_regulator_on:
                _add_penalty(cost, v_penalty, _voltage_delta(network_cache, variable_context, row.bus_id, row.target_v))

    def _add_vsc_converter_station_penalties(self, cost: ExprBuilder, network_cache: NetworkCache,
                                             variable_context: VariableContext) -> None:
        # VSC converter stations at either end of an HVDC line (classic HVDC model).
        # vsc_cs_p_vars is in load sign convention: positive when the station absorbs active power from the AC
        # network. target_p is the HVDC line set point, so it only applies to the rectifier station.
        p_penalty = self._penalty(ElementType.VSC_CONVERTER_STATION, Quantity.ACTIVE_POWER)
        v_penalty = self._penalty(ElementType.VSC_CONVERTER_STATION, Quantity.VOLTAGE)
        for vsc_cs_num, row in enumerate(cast(list[ConverterStationRow],
                                              network_cache.vsc_converter_stations.itertuples())):
            if not row.bus_id:
                continue
            if p_penalty is not None and NetworkCache.is_rectifier(row.Index, row):
                delta = poi.ExprBuilder()
                delta += variable_context.vsc_cs_p_vars[vsc_cs_num]
                delta -= row.target_p
                _add_penalty(cost, p_penalty, delta)
            if v_penalty is not None and row.voltage_regulator_on:
                _add_penalty(cost, v_penalty, _voltage_delta(network_cache, variable_context, row.bus_id, row.target_v))

    def _add_voltage_source_converter_penalties(self, cost: ExprBuilder, network_cache: NetworkCache,
                                                variable_context: VariableContext) -> None:
        # AC/DC voltage source converters of the detailed DC model (DC nodes and DC lines).
        # conv_p_vars and target_p are both in load sign convention at the AC terminal (point of common coupling):
        # positive when the converter absorbs active power from the AC network.
        p_penalty = self._penalty(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER)
        v_dc_penalty = self._penalty(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.DC_VOLTAGE)
        v_penalty = self._penalty(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.VOLTAGE)
        q_penalty = self._penalty(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.REACTIVE_POWER)
        for conv_num, row in enumerate(network_cache.voltage_source_converters.itertuples()):
            if not row.bus1_id:
                continue
            if p_penalty is not None and row.control_mode == 'P_PCC':
                delta = poi.ExprBuilder()
                delta += variable_context.conv_p_vars[conv_num]
                delta -= row.target_p
                _add_penalty(cost, p_penalty, delta)
            if v_dc_penalty is not None and row.control_mode == 'V_DC':
                # DC voltage across the converter, from dc_node1 to dc_node2.
                delta = poi.ExprBuilder()
                delta += variable_context.v_dc_vars[network_cache.dc_nodes.index.get_loc(row.dc_node1_id)]
                delta -= variable_context.v_dc_vars[network_cache.dc_nodes.index.get_loc(row.dc_node2_id)]
                delta -= row.target_v_dc
                _add_penalty(cost, v_dc_penalty, delta)
            if v_penalty is not None and row.voltage_regulator_on:
                _add_penalty(cost, v_penalty,
                             _voltage_delta(network_cache, variable_context, row.bus1_id, row.target_v_ac))
            if q_penalty is not None and not row.voltage_regulator_on:
                delta = poi.ExprBuilder()
                delta += variable_context.conv_q_vars[conv_num]
                delta -= row.target_q
                _add_penalty(cost, q_penalty, delta)
