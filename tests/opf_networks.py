# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Networks shared by several OPF test modules."""
import math

import pypowsybl as pp
from pypowsybl.network import Network

# Data of the one-bus and two-bus networks, whose solution is known analytically. Per unit values are on the 100 MVA
# base and the 100 kV nominal voltage of their voltage levels, so the impedance base is 100 ohm.
BASE_MVA = 100.0
SMALL_NETWORK_NOMINAL_V_KV = 100.0
SMALL_NETWORK_TARGET_V_PU = 1.06
SMALL_NETWORK_LOAD_P_PU = 0.5
SMALL_NETWORK_LOAD_Q_PU = 0.2
TWO_BUS_LINE_X_PU = 0.1


def create_one_bus_network() -> Network:
    """One bus 'B' carrying a generator 'G' and a load 'L'.

    The generator regulates the voltage at SMALL_NETWORK_TARGET_V_PU and its active power setpoint matches the load.
    Without a branch, the generator supplies exactly the load, and the voltage is free apart from its bounds: under a
    penalty on the deviation from the voltage setpoint, the solution is the setpoint clipped to the voltage bounds.
    The voltage level 'VL' declares no voltage limits.
    """
    network = pp.network.create_empty('one_bus')
    network.create_substations(id='S')
    network.create_voltage_levels(id='VL', substation_id='S', topology_kind='BUS_BREAKER',
                                  nominal_v=SMALL_NETWORK_NOMINAL_V_KV)
    network.create_buses(id='B', voltage_level_id='VL')
    _create_generator_and_load(network, 'VL', 'B', 'VL', 'B')
    return network


def create_two_bus_network() -> Network:
    """Bus 'B1' carrying a generator 'G', linked by a lossless line 'LINE' of reactance TWO_BUS_LINE_X_PU to bus 'B2'
    carrying a load 'L'.

    The generator regulates the voltage of B1 at SMALL_NETWORK_TARGET_V_PU and its active power setpoint matches the
    load. two_bus_sending_end_voltage_pu gives the voltage of B1 for a voltage of B2. Neither voltage level 'VL1' nor
    'VL2' declares voltage limits.
    """
    network = pp.network.create_empty('two_bus')
    network.create_substations(id=['S1', 'S2'])
    network.create_voltage_levels(id=['VL1', 'VL2'], substation_id=['S1', 'S2'], topology_kind=['BUS_BREAKER'] * 2,
                                  nominal_v=[SMALL_NETWORK_NOMINAL_V_KV] * 2)
    network.create_buses(id=['B1', 'B2'], voltage_level_id=['VL1', 'VL2'])
    _create_generator_and_load(network, 'VL1', 'B1', 'VL2', 'B2')
    impedance_base_ohm = SMALL_NETWORK_NOMINAL_V_KV ** 2 / BASE_MVA
    network.create_lines(id='LINE', voltage_level1_id='VL1', bus1_id='B1', voltage_level2_id='VL2', bus2_id='B2',
                         r=0.0, x=TWO_BUS_LINE_X_PU * impedance_base_ohm, g1=0.0, b1=0.0, g2=0.0, b2=0.0)
    return network


def two_bus_sending_end_voltage_pu(receiving_end_v_pu: float) -> float:
    """Voltage of B1 in the two-bus network, given the voltage of B2.

    With B2 as the angle reference, the line current is (P - jQ) / V2, so V1 = V2 + jX * I
    = (V2 + Q X / V2) + j (P X / V2).
    """
    p, q, x, v2 = SMALL_NETWORK_LOAD_P_PU, SMALL_NETWORK_LOAD_Q_PU, TWO_BUS_LINE_X_PU, receiving_end_v_pu
    return math.hypot(v2 + q * x / v2, p * x / v2)


def _create_generator_and_load(network: Network, generator_voltage_level_id: str, generator_bus_id: str,
                               load_voltage_level_id: str, load_bus_id: str) -> None:
    # Convert the per unit load to MW
    load_p_mw = BASE_MVA * SMALL_NETWORK_LOAD_P_PU
    network.create_generators(id='G', voltage_level_id=generator_voltage_level_id, bus_id=generator_bus_id,
                              min_p=0.0, max_p=2.0 * load_p_mw, target_p=load_p_mw,
                              target_v=SMALL_NETWORK_TARGET_V_PU * SMALL_NETWORK_NOMINAL_V_KV,
                              voltage_regulator_on=True)
    network.create_minmax_reactive_limits(id='G', min_q=-2.0 * load_p_mw, max_q=2.0 * load_p_mw)
    network.create_loads(id='L', voltage_level_id=load_voltage_level_id, bus_id=load_bus_id, p0=load_p_mw,
                         q0=BASE_MVA * SMALL_NETWORK_LOAD_Q_PU)


def create_ac_dc_bipolar_with_voltage_regulator_on() -> Network:
    """AC DC bipolar network where the voltage source converter conv23 regulates its AC voltage."""
    network = pp.network.create_ac_dc_bipolar_network()
    network.update_voltage_source_converters(id='conv23', target_v_ac=400.0)
    network.update_voltage_source_converters(id='conv23', voltage_regulator_on=True)
    return network


def create_multi_terminal_p_pcc_network() -> Network:
    """Three AC islands A, B and C, each with a 400 kV bus and a generator regulating its voltage, linked by a radial
    three-terminal DC system A - B - C: an asymmetric monopole with a metallic return. Each station has one converter
    between its pole node (dnAp, dnBp, dnCp) and its return node (dnAn, dnBn, dnCn). The pole lines dlABp, dlBCp and
    the return lines dlABn, dlBCn have a resistance of 0.5 ohm, and the only DC ground sits on dnAn. A 100 MW load is
    on B and on C.

    The three converters are in P_PCC mode, without AC voltage regulation and without losses, with target_q = 0 and
    target_v_dc = 400 kV. convA and convC have an open power band [-200, 200] MW with target_p = 0; convB has a
    closed band at 50 MW.
    """
    n = pp.network.create_empty()
    n.create_substations(id=['sA', 'sB', 'sC'])
    n.create_voltage_levels(id=['vlA', 'vlB', 'vlC'], substation_id=['sA', 'sB', 'sC'],
                            topology_kind=['BUS_BREAKER'] * 3, nominal_v=[400.0] * 3)
    n.create_buses(id=['bA', 'bB', 'bC'], voltage_level_id=['vlA', 'vlB', 'vlC'])
    n.create_generators(id=['gA', 'gB', 'gC'], voltage_level_id=['vlA', 'vlB', 'vlC'], bus_id=['bA', 'bB', 'bC'],
                        target_p=[0.0] * 3, min_p=[-500.0] * 3, max_p=[500.0] * 3, target_v=[400.0] * 3,
                        voltage_regulator_on=[True] * 3)
    n.create_loads(id=['lB', 'lC'], voltage_level_id=['vlB', 'vlC'], bus_id=['bB', 'bC'], p0=[100.0] * 2,
                   q0=[0.0] * 2)
    n.create_dc_nodes(id=['dnAp', 'dnAn', 'dnBp', 'dnBn', 'dnCp', 'dnCn'], nominal_v=[400.0] * 6)
    n.create_dc_lines(         id=['dlABp', 'dlBCp', 'dlABn', 'dlBCn'],
                      dc_node1_id=['dnAp', 'dnBp', 'dnAn', 'dnBn'],
                      dc_node2_id=['dnBp', 'dnCp', 'dnBn', 'dnCn'], r=[0.5] * 4)
    n.create_dc_grounds(id='dg', r=0.0, dc_node_id='dnAn')
    n.create_voltage_source_converters(id=['convA', 'convB', 'convC'],
                                       voltage_level_id=['vlA', 'vlB', 'vlC'],
                                       bus1_id=['bA', 'bB', 'bC'],
                                       dc_node1_id=['dnAp', 'dnBp', 'dnCp'],
                                       dc_node2_id=['dnAn', 'dnBn', 'dnCn'],
                                       control_mode=['P_PCC'] * 3,
                                       target_p=[0.0, 50.0, 0.0],
                                       min_p=[-200.0, 50.0, -200.0],
                                       max_p=[200.0, 50.0, 200.0],
                                       target_q=[0.0] * 3,
                                       target_v_dc=[400.0] * 3,
                                       voltage_regulator_on=[False] * 3,
                                       idle_loss=[0.0] * 3,
                                       switching_loss=[0.0] * 3,
                                       resistive_loss=[0.0] * 3,
                                       dc_connected1=[True] * 3,
                                       dc_connected2=[True] * 3)
    return n
