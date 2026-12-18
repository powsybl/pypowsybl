# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Networks shared by several OPF test modules."""
import pypowsybl as pp
from pypowsybl.network import Network


def create_ac_dc_bipolar_with_voltage_regulator_on() -> Network:
    """AC DC bipolar network where the voltage source converter conv23 regulates its AC voltage."""
    network = pp.network.create_ac_dc_bipolar_network()
    network.update_voltage_source_converters(id='conv23', target_v_ac=400.0)
    network.update_voltage_source_converters(id='conv23', voltage_regulator_on=True)
    return network


def create_two_converter_dc_network(mode_a: str, mode_b: str) -> Network:
    """Two AC buses, each with a generator, linked by a bipolar DC system: two converters convA and convB, two DC
    lines dlP and dlN of 0.5 ohm, and a DC ground dg on the negative node of convA. A converter in V_DC mode holds
    400 kV; a converter in another mode holds 30 MW.

    Args:
        mode_a: Control mode of convA.
        mode_b: Control mode of convB.
    """
    n = pp.network.create_empty()
    n.create_substations(id='sA')
    n.create_substations(id='sB')
    n.create_voltage_levels(id='vlA', substation_id='sA', topology_kind='BUS_BREAKER', nominal_v=400.0)
    n.create_voltage_levels(id='vlB', substation_id='sB', topology_kind='BUS_BREAKER', nominal_v=400.0)
    n.create_buses(id='bA', voltage_level_id='vlA')
    n.create_buses(id='bB', voltage_level_id='vlB')
    n.create_generators(id='gA', voltage_level_id='vlA', bus_id='bA', target_p=0.0, min_p=-500, max_p=500,
                        target_v=400.0, voltage_regulator_on=True)
    n.create_generators(id='gB', voltage_level_id='vlB', bus_id='bB', target_p=0.0, min_p=-500, max_p=500,
                        target_v=400.0, voltage_regulator_on=True)
    for node in ['dnAp', 'dnAn', 'dnBp', 'dnBn']:
        n.create_dc_nodes(id=node, nominal_v=400.0)
    n.create_dc_lines(id='dlP', dc_node1_id='dnAp', dc_node2_id='dnBp', r=0.5)
    n.create_dc_lines(id='dlN', dc_node1_id='dnAn', dc_node2_id='dnBn', r=0.5)
    n.create_dc_grounds(id='dg', r=0.0, dc_node_id='dnAn')
    for suffix, mode in [('A', mode_a), ('B', mode_b)]:
        kwargs = dict(id=f'conv{suffix}', voltage_level_id=f'vl{suffix}', bus1_id=f'b{suffix}',
                      dc_node1_id=f'dn{suffix}p', dc_node2_id=f'dn{suffix}n', voltage_regulator_on=False,
                      control_mode=mode, target_q=0.0, idle_loss=0.0, switching_loss=0.0, resistive_loss=0.0,
                      dc_connected1=True, dc_connected2=True)
        if mode == 'V_DC':
            kwargs['target_v_dc'] = 400.0
        else:
            kwargs['target_p'] = 30.0
        n.create_voltage_source_converters(**kwargs)
    return n


def create_multi_terminal_p_pcc_network() -> Network:
    """Three AC islands A, B and C, each with a 400 kV bus and a generator regulating its voltage, linked by a meshed
    bipolar DC system. The positive nodes dnAp, dnBp, dnCp and the negative nodes dnAn, dnBn, dnCn are each linked
    in a triangle by DC lines of 0.5 ohm, and a DC ground sits on dnAn. A 100 MW load is on B and on C.

    The three converters are in P_PCC mode, without AC voltage regulation and without losses, with target_q = 0 and
    target_v_dc = 400 kV. convA and convC have an open power band [-200, 200] MW with target_p = 0; convB has a
    closed band at 50 MW. No converter is in V_DC mode.
    """
    n = pp.network.create_empty()
    for suffix in ['A', 'B', 'C']:
        n.create_substations(id=f's{suffix}')
        n.create_voltage_levels(id=f'vl{suffix}', substation_id=f's{suffix}', topology_kind='BUS_BREAKER',
                                nominal_v=400.0)
        n.create_buses(id=f'b{suffix}', voltage_level_id=f'vl{suffix}')
        n.create_generators(id=f'g{suffix}', voltage_level_id=f'vl{suffix}', bus_id=f'b{suffix}', target_p=0.0,
                            min_p=-500, max_p=500, target_v=400.0, voltage_regulator_on=True)
        for pole in ['p', 'n']:
            n.create_dc_nodes(id=f'dn{suffix}{pole}', nominal_v=400.0)
    for suffix in ['B', 'C']:
        n.create_loads(id=f'l{suffix}', voltage_level_id=f'vl{suffix}', bus_id=f'b{suffix}', p0=100.0, q0=0.0)
    for pole in ['p', 'n']:
        for side1, side2 in [('A', 'B'), ('B', 'C'), ('C', 'A')]:
            n.create_dc_lines(id=f'dl{side1}{side2}{pole}', dc_node1_id=f'dn{side1}{pole}',
                              dc_node2_id=f'dn{side2}{pole}', r=0.5)
    n.create_dc_grounds(id='dg', r=0.0, dc_node_id='dnAn')
    for suffix, min_p, max_p, target_p in [('A', -200.0, 200.0, 0.0), ('B', 50.0, 50.0, 50.0),
                                           ('C', -200.0, 200.0, 0.0)]:
        n.create_voltage_source_converters(id=f'conv{suffix}', voltage_level_id=f'vl{suffix}', bus1_id=f'b{suffix}',
                                           dc_node1_id=f'dn{suffix}p', dc_node2_id=f'dn{suffix}n',
                                           voltage_regulator_on=False, control_mode='P_PCC', target_p=target_p,
                                           min_p=min_p, max_p=max_p, target_q=0.0, target_v_dc=400.0,
                                           idle_loss=0.0, switching_loss=0.0, resistive_loss=0.0,
                                           dc_connected1=True, dc_connected2=True)
    return n
