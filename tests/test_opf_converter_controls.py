# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Setpoints of voltage source converters held or freed by the controls of a problem.

The tests read the network written after the run: the write-back replaces target_p, target_v_dc and target_v_ac by
the values of the solution, and p_ac follows the same sign convention as target_p. In the AC DC bipolar network,
conv23 is in P_PCC mode (target_p = -50 MW) and conv45 in V_DC mode.
"""
import platform

import pyoptinterface as poi
import pytest
from pyoptinterface import ExprBuilder

import pypowsybl as pp
from pypowsybl.network import ElementType, Network
from pypowsybl.opf import CostFunction, Fixed, OpfProblem, Quantity, Target, Variable
from pypowsybl.opf.impl.costs.minimize_dc_losses import MinimizeDcLossesFunction
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_context import VariableContext

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

CONV_P = Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER)
CONV_V = Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.VOLTAGE)


class MinimizeConverterActivePower(CostFunction):
    """Minimizes the active power drawn from the AC network by one converter."""

    def __init__(self, converter_id: str) -> None:
        super().__init__(f'Minimal active power of {converter_id}')
        self._converter_id = converter_id

    def create(self, network_cache: NetworkCache, variable_context: VariableContext) -> ExprBuilder:
        cost = poi.ExprBuilder()
        cost += variable_context.conv_p_vars[network_cache.voltage_source_converters.index.get_loc(self._converter_id)]
        return cost


def run_and_read_converters(network: Network, problem: OpfProblem):
    result = pp.opf.run(network, problem)
    assert result.converged
    return network.get_voltage_source_converters()


def test_fixed_active_power_holds_a_p_pcc_converter_at_its_setpoint():
    network = pp.network.create_ac_dc_bipolar_network()
    problem = OpfProblem(cost_function=MinimizeConverterActivePower('conv23'), controls={CONV_P: Fixed()})

    converters = run_and_read_converters(network, problem)

    assert converters.loc['conv23', 'p_ac'] == pytest.approx(-50.0, abs=1e-3)


@pytest.mark.parametrize('controls', [{CONV_P: Variable()}, {}], ids=['variable', 'absent'])
def test_free_active_power_moves_a_p_pcc_converter_to_its_limit(controls):
    network = pp.network.create_ac_dc_bipolar_network()
    network.update_voltage_source_converters(id='conv23', min_p=-60.0, max_p=60.0)
    problem = OpfProblem(cost_function=MinimizeConverterActivePower('conv23'), controls=controls)

    converters = run_and_read_converters(network, problem)

    assert converters.loc['conv23', 'p_ac'] == pytest.approx(-60.0, abs=1e-3)


def test_fixed_active_power_leaves_a_v_dc_converter_free():
    network = pp.network.create_ac_dc_bipolar_network()
    target_v_dc_before = network.get_voltage_source_converters().loc['conv45', 'target_v_dc']
    problem = OpfProblem(cost_function=MinimizeDcLossesFunction(), controls={CONV_P: Fixed()})

    converters = run_and_read_converters(network, problem)

    assert converters.loc['conv23', 'p_ac'] == pytest.approx(-50.0, abs=1e-3)
    assert abs(converters.loc['conv45', 'target_v_dc'] - target_v_dc_before) > 1.0  # kV


def test_fixed_ac_voltage_does_not_hold_the_dc_voltage():
    """conv45 regulates its AC voltage and is in V_DC mode: the AC voltage and the DC voltage are distinct
    setpoints, and holding the first leaves the second free.

    conv23 is held at its active power: with no power to carry, the DC current of the optimum is zero, where the
    converter losses (in abs(i)) are not differentiable, and the solver does not converge."""
    network = pp.network.create_ac_dc_bipolar_network()
    network.update_voltage_source_converters(id='conv45', target_v_ac=400.0)
    network.update_voltage_source_converters(id='conv45', voltage_regulator_on=True)
    target_v_dc_before = network.get_voltage_source_converters().loc['conv45', 'target_v_dc']
    problem = OpfProblem(cost_function=MinimizeDcLossesFunction(), controls={CONV_P: Fixed(), CONV_V: Fixed()})

    converters = run_and_read_converters(network, problem)

    assert converters.loc['conv45', 'target_v_ac'] == pytest.approx(400.0, abs=1e-3)
    assert abs(converters.loc['conv45', 'target_v_dc'] - target_v_dc_before) > 1.0  # kV
