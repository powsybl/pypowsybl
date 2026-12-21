# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Example of a custom OPF problem on a multi-terminal DC network.

The example starts from a predefined problem and replaces what differs: it sets a cost function of its own, frees
the active power of the converters within their band, removes a check of the network that does not apply and adds
one that does, then reads the solution in the network.
"""
import math
import platform

import pyoptinterface as poi
import pytest
from pyoptinterface import ExprBuilder

import pypowsybl as pp
from pypowsybl.network import ElementType, Network
from pypowsybl.opf import CostFunction, Fixed, OpfProblem, Quantity, Target, Variable, catalog
from pypowsybl.opf.checks import V_DC_CONVERTER_PER_DC_COMPONENT, Check, NetworkCheckError
from pypowsybl.opf.impl.acdc_network_validator import get_dc_nodes_with_component
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_context import VariableContext

from opf_networks import create_multi_terminal_p_pcc_network

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

CONV_P = Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER)


class DcLossesAndDcVoltageDeviation(CostFunction):
    """Losses of the DC system, plus a quadratic penalty on the deviation of the DC voltage of every converter from
    its target_v_dc. A converter without a target_v_dc is skipped, so that it does not poison the objective.

    The ``Penalized`` treatment of ``DC_VOLTAGE`` only applies to converters in V_DC mode, hence this cost function.

    Args:
        weight: Weight of the DC voltage deviation, in per unit.
    """

    def __init__(self, weight: float) -> None:
        super().__init__('DC losses and DC voltage deviation')
        self._weight = weight

    def create(self, network_cache: NetworkCache, variable_context: VariableContext) -> ExprBuilder:
        cost = poi.ExprBuilder()
        # The AC power drawn by all the converters is what the DC system dissipates.
        for conv_p_var in variable_context.conv_p_vars:
            cost += conv_p_var
        dc_nodes = network_cache.dc_nodes.index
        for row in network_cache.voltage_source_converters.itertuples():
            if math.isnan(row.target_v_dc):
                continue
            deviation = poi.ExprBuilder()
            deviation += variable_context.v_dc_vars[dc_nodes.get_loc(row.dc_node1_id)]
            deviation -= variable_context.v_dc_vars[dc_nodes.get_loc(row.dc_node2_id)]
            deviation -= row.target_v_dc
            cost += self._weight * deviation * deviation
        return cost


def dc_components_have_an_open_power_band(network: Network, problem: OpfProblem) -> None:
    """The active power of the converters is a control, and every DC component that has a converter has one whose
    band is open (min_p < max_p), to balance the losses of the component.

    Raises:
        NetworkCheckError: If the active power of the converters is ``Fixed``, or a DC component has converters whose
            bands are all closed.
    """
    if isinstance(problem.controls.get(CONV_P), Fixed):
        raise NetworkCheckError('the active power of the converters is Fixed')
    dc_nodes_with_component = get_dc_nodes_with_component(network.get_dc_nodes(), network.get_dc_buses())
    node_to_component = dc_nodes_with_component['dc_component'].dropna().to_dict()
    components_with_a_converter = set()
    components_with_an_open_band = set()
    for converter in network.get_voltage_source_converters(attributes=['dc_node1_id', 'min_p', 'max_p']).itertuples():
        component = node_to_component.get(converter.dc_node1_id)
        if component is None:
            continue
        components_with_a_converter.add(component)
        if converter.min_p < converter.max_p:
            components_with_an_open_band.add(component)
    closed_components = components_with_a_converter - components_with_an_open_band
    if closed_components:
        raise NetworkCheckError(f'DC components have converters whose power bands are all closed: {sorted(closed_components)}')


OPEN_POWER_BAND = Check('A converter with an open power band per DC component', dc_components_have_an_open_power_band)


def custom_problem() -> OpfProblem:
    """DC loss minimization in which the converters share the losses within their power band, with the DC voltages
    kept close to their targets."""
    problem = catalog.dc_loss_minimization()
    problem.cost_function = DcLossesAndDcVoltageDeviation(weight=10.0)
    problem.controls[CONV_P] = Variable()  # within the band [min_p, max_p]
    problem.checks.remove(V_DC_CONVERTER_PER_DC_COMPONENT)
    problem.checks.append(OPEN_POWER_BAND)
    return problem


# Power balances hold to about 1e-10 MW. The split between convA and convC is exactly symmetric in theory and
# differs by about 1e-5 MW in the solution: one converter taking all the power would differ by 25 MW.
BALANCE_TOLERANCE_MW = 1e-6
SYMMETRY_TOLERANCE_MW = 1e-3
# The penalty keeps the DC voltages within 0.05 kV of their target; without it, they rise to the 800 kV bound.
V_DC_TOLERANCE_KV = 1.0


def test_custom_problem_shares_the_dc_losses_between_converters_with_an_open_band():
    """convB holds its closed band. Its power flows to convA and convC through identical lines, so they share it
    equally, and the converters, without losses, draw from the AC side exactly the losses of the DC lines."""
    network = create_multi_terminal_p_pcc_network()

    result = pp.opf.run(network, custom_problem())

    assert result.converged
    converters = network.get_voltage_source_converters()
    dc_lines = network.get_dc_lines()
    dc_line_losses_mw = (dc_lines['r'] * dc_lines['i1'] ** 2).sum() / 1e6  # ohm * A^2 = W
    assert converters.loc['convB', 'p_ac'] == pytest.approx(50.0, abs=BALANCE_TOLERANCE_MW)
    assert converters.loc['convA', 'p_ac'] == pytest.approx(converters.loc['convC', 'p_ac'],
                                                            abs=SYMMETRY_TOLERANCE_MW)
    assert converters['p_ac'].sum() == pytest.approx(dc_line_losses_mw, abs=BALANCE_TOLERANCE_MW)
    # The OPF writes the solved DC voltage of each converter back to target_v_dc.
    assert converters['target_v_dc'].tolist() == pytest.approx([400.0] * 3, abs=V_DC_TOLERANCE_KV)


def test_custom_check_rejects_a_dc_component_whose_bands_are_all_closed():
    network = create_multi_terminal_p_pcc_network()
    network.update_voltage_source_converters(id=['convA', 'convC'], min_p=[0.0, 0.0], max_p=[0.0, 0.0],
                                             target_p=[0.0, 0.0])

    with pytest.raises(NetworkCheckError, match=OPEN_POWER_BAND.title) as error:
        pp.opf.run(network, custom_problem())

    assert error.value.check == OPEN_POWER_BAND


def test_the_predefined_problem_rejects_this_network():
    with pytest.raises(NetworkCheckError, match=V_DC_CONVERTER_PER_DC_COMPONENT.title) as error:
        pp.opf.run(create_multi_terminal_p_pcc_network(), catalog.dc_loss_minimization())

    assert error.value.check == V_DC_CONVERTER_PER_DC_COMPONENT
