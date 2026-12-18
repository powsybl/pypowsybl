# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""The translator builds exactly the objective of a problem.

For each predefined problem, the objective is that of the legacy mode it reproduces, except for loadflow(): its
objective is that of the legacy mode without the penalties of the voltage source converters, whose setpoints are now
held by equalities. The legacy cost functions serve as oracles, with weights other than 1 where they accept some.
Problems without a legacy equivalent are checked by linearity: the objective of a problem is the sum of the
objectives of its parts.

The objectives are compared as polynomials in canonical form (terms merged and sorted, zero terms dropped),
coefficient by coefficient, constant included. The comparison does not depend on the order of the terms nor on the
solver, and points at the term that differs.

These tests are tied to the internal model (variables, per-unit values, sign conventions) on purpose: they are a
safety net for the refactor, which promises to build exactly the legacy objectives. They can go with the legacy cost
functions. The behaviour seen by users is tested through run() in test_opf_api.py.
"""
import platform
from typing import Callable

import pyoptinterface as poi
import pytest

import pypowsybl as pp
from pypowsybl.network import Network
from pypowsybl.opf.impl.costs.minimize_against_reference_cost_function import MinimizeAgainstReferenceCostFunction
from pypowsybl.opf.impl.costs.minimize_dc_losses import MinimizeDcLossesFunction
from pypowsybl.opf.impl.costs.redispatching_cost_function import RedispatchingCostFunction
from pypowsybl.opf.impl.model.cost_function import CostFunction
from pypowsybl.opf.impl.model.model import create_model
from pypowsybl.opf.impl.model.model_parameters import SolverType
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_context import VariableContext
from pypowsybl.opf.impl.problem import Fixed, OpfProblem, Penalized, predefined_problems
from pypowsybl.opf.impl.solve_parameters import SolveParameters
from pypowsybl.opf.impl.target import Quantity, Target
from pypowsybl.opf.impl.translator import translate
from pypowsybl._pypowsybl import ElementType
from opf_networks import create_ac_dc_bipolar_with_voltage_regulator_on

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)


def create_metrix_six_buses_with_voltage_regulating_station() -> Network:
    """Metrix six buses, where one of the VSC converter stations, an inverter, regulates its voltage."""
    network = pp.network.create_metrix_tutorial_six_buses_network()
    network.update_vsc_converter_stations(id='SEI1_SEI1_HVDC1', voltage_regulator_on=True)
    return network


# Generators (ieee14); rectifier, inverter and voltage regulating VSC converter stations (metrix); voltage source
# converters in P_PCC and V_DC modes, one regulating its AC voltage (bipolar). No battery: networks with batteries
# cannot be cached yet.
NETWORKS = [pp.network.create_ieee14,
            create_metrix_six_buses_with_voltage_regulating_station,
            create_ac_dc_bipolar_with_voltage_regulator_on]

PREDEFINED_PROBLEMS_AND_LEGACY_COSTS: list[tuple[Callable[[], OpfProblem], Callable[[], CostFunction]]] = [
    (predefined_problems.redispatching, lambda: RedispatchingCostFunction(1.0, 1.0, 1.0)),
    (predefined_problems.dc_loss_minimization, MinimizeDcLossesFunction),
]


# Exact up to rounding: objectives come from a few float operations; a real bug gives an O(1) gap.
REL_TOL = 1e-12


def canonical_form(expr: poi.ExprBuilder) -> tuple[dict, dict, float]:
    """Quadratic terms, affine terms and constant of a polynomial, terms merged, zero terms dropped."""
    function = poi.ScalarQuadraticFunction(expr)
    function.canonicalize()
    quadratic_terms = {
        (x_i, x_j): c
        for x_i, x_j, c in zip(function.variable_1s, function.variable_2s, function.coefficients)
        if c != 0.0
    }
    affine = function.affine_part  # None for an empty polynomial
    if affine is None:
        return quadratic_terms, {}, 0.0
    affine_terms = {x: c for x, c in zip(affine.variables, affine.coefficients) if c != 0.0}
    return quadratic_terms, affine_terms, affine.constant or 0.0


def assert_same_polynomial(actual: poi.ExprBuilder, expected: poi.ExprBuilder) -> None:
    actual_quadratic, actual_affine, actual_constant = canonical_form(actual)
    expected_quadratic, expected_affine, expected_constant = canonical_form(expected)
    assert actual_quadratic == pytest.approx(expected_quadratic, rel=REL_TOL)
    assert actual_affine == pytest.approx(expected_affine, rel=REL_TOL)
    assert actual_constant == pytest.approx(expected_constant, rel=REL_TOL)


@pytest.mark.parametrize('create_network', NETWORKS, ids=lambda f: f.__name__)
@pytest.mark.parametrize('create_problem, create_legacy_cost', PREDEFINED_PROBLEMS_AND_LEGACY_COSTS,
                         ids=['redispatching', 'dc_loss_minimization'])
def test_objective_of_a_predefined_problem_is_the_legacy_objective(create_network, create_problem,
                                                                    create_legacy_cost):
    problem = create_problem()
    problem.limits.default_voltage_bounds = (0.8, 1.1)
    translation = translate(problem, SolveParameters())

    with NetworkCache(create_network()) as network_cache:
        variable_context = VariableContext.build(network_cache, create_model(SolverType.IPOPT, {}))

        assert_same_polynomial(translation.cost_function.create(network_cache, variable_context),
                               create_legacy_cost().create(network_cache, variable_context))


CONV_P = Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER)
CONV_DC_V = Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.DC_VOLTAGE)
CONV_V = Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.VOLTAGE)
CONV_Q = Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.REACTIVE_POWER)

CONTROL_TARGETS = [Target(family, quantity)
                   for family in (ElementType.GENERATOR, ElementType.BATTERY, ElementType.VSC_CONVERTER_STATION,
                                  ElementType.VOLTAGE_SOURCE_CONVERTER)
                   for quantity in (Quantity.ACTIVE_POWER, Quantity.VOLTAGE)] + [CONV_DC_V, CONV_Q]


def objective(problem: OpfProblem, network_cache: NetworkCache, variable_context: VariableContext) -> poi.ExprBuilder:
    problem.limits.default_voltage_bounds = (0.8, 1.1)
    return translate(problem, SolveParameters()).cost_function.create(network_cache, variable_context)


def sum_of(*expressions: poi.ExprBuilder) -> poi.ExprBuilder:
    total = poi.ExprBuilder()
    for expression in expressions:
        total += expression
    return total


@pytest.mark.parametrize('create_network', NETWORKS, ids=lambda f: f.__name__)
def test_objective_of_loadflow_is_the_legacy_objective_without_the_converter_penalties(create_network):
    with NetworkCache(create_network()) as cache:
        ctx = VariableContext.build(cache, create_model(SolverType.IPOPT, {}))
        converter_penalties = OpfProblem(controls={CONV_P: Penalized(quadratic=1.0),
                                                   CONV_V: Penalized(quadratic=1.0)})

        assert_same_polynomial(sum_of(objective(predefined_problems.loadflow(), cache, ctx),
                                      objective(converter_penalties, cache, ctx)),
                               MinimizeAgainstReferenceCostFunction().create(cache, ctx))


def penalized_redispatching(p_linear: float, p_quadratic: float, v_quadratic: float) -> OpfProblem:
    problem = predefined_problems.redispatching()
    for family in (ElementType.GENERATOR, ElementType.VSC_CONVERTER_STATION):
        problem.controls[Target(family, Quantity.ACTIVE_POWER)] = Penalized(linear=p_linear, quadratic=p_quadratic)
        problem.controls[Target(family, Quantity.VOLTAGE)] = Penalized(quadratic=v_quadratic)
    return problem


@pytest.mark.parametrize('create_network', NETWORKS, ids=lambda f: f.__name__)
@pytest.mark.parametrize('weights', [(2.0, 3.0, 5.0), (2.0, 0.0, 0.0), (0.0, 3.0, 0.0), (-2.0, 3.0, 5.0)],
                         ids=['distinct', 'linear_only', 'quadratic_only', 'negative_linear'])
def test_penalty_weights_are_those_of_the_problem(create_network, weights):
    """Each weight of a penalty multiplies its own term: weights are neither ignored nor swapped."""
    with NetworkCache(create_network()) as network_cache:
        variable_context = VariableContext.build(network_cache, create_model(SolverType.IPOPT, {}))

        assert_same_polynomial(objective(penalized_redispatching(*weights), network_cache, variable_context),
                               RedispatchingCostFunction(*weights).create(network_cache, variable_context))


@pytest.mark.parametrize('create_network', NETWORKS, ids=lambda f: f.__name__)
def test_objective_is_the_sum_of_the_penalties_of_each_control(create_network):
    """Penalizing all controls at once gives the sum of the objectives obtained by penalizing one control at a
    time: a penalty applies to its own target only."""
    with NetworkCache(create_network()) as network_cache:
        variable_context = VariableContext.build(network_cache, create_model(SolverType.IPOPT, {}))
        one_control_at_a_time = [
            objective(OpfProblem(controls={target: Penalized(linear=2.0, quadratic=3.0)}),
                      network_cache, variable_context)
            for target in CONTROL_TARGETS]
        all_controls = OpfProblem(controls={target: Penalized(linear=2.0, quadratic=3.0)
                                            for target in CONTROL_TARGETS})

        assert_same_polynomial(objective(all_controls, network_cache, variable_context),
                               sum_of(*one_control_at_a_time))


@pytest.mark.parametrize('create_network', NETWORKS, ids=lambda f: f.__name__)
def test_objective_adds_the_cost_function_to_the_penalties(create_network):
    """A problem with both penalized controls and a cost function minimizes their sum."""
    with NetworkCache(create_network()) as network_cache:
        variable_context = VariableContext.build(network_cache, create_model(SolverType.IPOPT, {}))
        problem = predefined_problems.loadflow()
        problem.controls[CONV_P] = Penalized(quadratic=1.0)
        problem.controls[CONV_V] = Penalized(quadratic=1.0)
        problem.cost_function = MinimizeDcLossesFunction()

        assert_same_polynomial(objective(problem, network_cache, variable_context),
                               sum_of(MinimizeAgainstReferenceCostFunction().create(network_cache, variable_context),
                                      MinimizeDcLossesFunction().create(network_cache, variable_context)))


# Voltage source converters in P_PCC and V_DC modes, none or one of them regulating its AC voltage.
CONVERTER_NETWORKS = [pp.network.create_ac_dc_bipolar_network, create_ac_dc_bipolar_with_voltage_regulator_on]

CONVERTER_PENALTY = Penalized(linear=2.0, quadratic=3.0)


def add_converter_penalty(expected: poi.ExprBuilder, delta: poi.ExprBuilder) -> None:
    expected += CONVERTER_PENALTY.quadratic * delta * delta
    expected += CONVERTER_PENALTY.linear * delta


@pytest.mark.parametrize('create_network', CONVERTER_NETWORKS, ids=lambda f: f.__name__)
def test_dc_voltage_penalty_is_the_deviation_of_v_dc_converters_from_target_v_dc(create_network):
    with NetworkCache(create_network()) as network_cache:
        variable_context = VariableContext.build(network_cache, create_model(SolverType.IPOPT, {}))
        expected = poi.ExprBuilder()
        penalized_converters = 0
        for row in network_cache.voltage_source_converters.itertuples(index=False):
            if row.bus1_id and row.control_mode == 'V_DC':
                delta = poi.ExprBuilder()
                delta += variable_context.v_dc_vars[network_cache.dc_nodes.index.get_loc(row.dc_node1_id)]
                delta -= variable_context.v_dc_vars[network_cache.dc_nodes.index.get_loc(row.dc_node2_id)]
                delta -= row.target_v_dc
                add_converter_penalty(expected, delta)
                penalized_converters += 1
        assert penalized_converters > 0

        assert_same_polynomial(objective(OpfProblem(controls={CONV_DC_V: CONVERTER_PENALTY}),
                                         network_cache, variable_context),
                               expected)


@pytest.mark.parametrize('create_network', CONVERTER_NETWORKS, ids=lambda f: f.__name__)
def test_reactive_power_penalty_is_the_deviation_of_converters_without_voltage_regulation_from_target_q(
        create_network):
    with NetworkCache(create_network()) as network_cache:
        variable_context = VariableContext.build(network_cache, create_model(SolverType.IPOPT, {}))
        expected = poi.ExprBuilder()
        penalized_converters = 0
        for conv_num, row in enumerate(network_cache.voltage_source_converters.itertuples(index=False)):
            if row.bus1_id and not row.voltage_regulator_on:
                delta = poi.ExprBuilder()
                delta += variable_context.conv_q_vars[conv_num]
                delta -= row.target_q
                add_converter_penalty(expected, delta)
                penalized_converters += 1
        assert penalized_converters > 0

        assert_same_polynomial(objective(OpfProblem(controls={CONV_Q: CONVERTER_PENALTY}),
                                         network_cache, variable_context),
                               expected)


@pytest.mark.parametrize('create_network', CONVERTER_NETWORKS, ids=lambda f: f.__name__)
def test_fixed_control_adds_no_penalty(create_network):
    with NetworkCache(create_network()) as network_cache:
        variable_context = VariableContext.build(network_cache, create_model(SolverType.IPOPT, {}))
        problem = OpfProblem(controls={Target(ElementType.VOLTAGE_SOURCE_CONVERTER, quantity): Fixed()
                                       for quantity in (Quantity.ACTIVE_POWER, Quantity.DC_VOLTAGE,
                                                        Quantity.VOLTAGE, Quantity.REACTIVE_POWER)})

        assert canonical_form(objective(problem, network_cache, variable_context)) == ({}, {}, 0.0)
