# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from typing import TYPE_CHECKING

from pandas import DataFrame

from pypowsybl.network import Network

if TYPE_CHECKING:
    from pypowsybl.opf.impl.problem.problem import Check, OpfProblem

NON_EMPTY_NETWORK = 'Non-empty network'
DC_LINES_CONNECTED = 'DC lines connected on both sides'
ONE_DC_NOMINAL_VOLTAGE = 'One nominal voltage per DC component'
DC_COMPONENTS_GROUNDED = 'A connected ground per DC component'
V_DC_CONVERTER_PER_DC_COMPONENT = 'A V_DC converter per DC component'


def network_is_not_empty(network: Network, problem: 'OpfProblem') -> None:
    """The network has at least one AC bus or one DC node. The solver aborts the whole process on a network
    without variables.

    Raises:
        ValueError: If the network has neither an AC bus nor a DC node.
    """
    if network.get_buses().empty and network.get_dc_nodes().empty:
        raise ValueError(f'{NON_EMPTY_NETWORK}: the network has no AC bus and no DC node')


def dc_lines_are_connected(network: Network, problem: 'OpfProblem') -> None:
    """Every DC line is connected to a DC node on both sides.

    Raises:
        ValueError: If a DC line misses a DC node on one side.
    """
    if network.get_dc_nodes().empty:
        return
    try:
        check_no_dangling_dc_lines(network.get_dc_lines())
    except ValueError as error:
        raise ValueError(f'{DC_LINES_CONNECTED}: {error}') from error


def dc_components_have_one_nominal_voltage(network: Network, problem: 'OpfProblem') -> None:
    """Every DC node has a nominal voltage, and all the DC nodes of a DC component have the same one.

    Raises:
        ValueError: If a DC node has no nominal voltage, or a DC component has several.
    """
    dc_nodes = network.get_dc_nodes()
    if dc_nodes.empty:
        return
    try:
        check_dc_nodes_have_same_nominal_voltage_per_dc_component(
            get_dc_nodes_with_component(dc_nodes, network.get_dc_buses()))
    except ValueError as error:
        raise ValueError(f'{ONE_DC_NOMINAL_VOLTAGE}: {error}') from error


def dc_components_are_grounded(network: Network, problem: 'OpfProblem') -> None:
    """Every DC component has a connected DC ground, which sets the reference of its DC voltages.

    Raises:
        ValueError: If a DC component has no connected DC ground.
    """
    dc_nodes = network.get_dc_nodes()
    if dc_nodes.empty:
        return
    try:
        check_dc_components_have_a_connected_ground(
            network.get_dc_grounds(), get_dc_nodes_with_component(dc_nodes, network.get_dc_buses()))
    except ValueError as error:
        raise ValueError(f'{DC_COMPONENTS_GROUNDED}: {error}') from error


def dc_components_have_a_v_dc_converter(network: Network, problem: 'OpfProblem') -> None:
    """Every DC component that has a converter has one in V_DC mode, whose power is left free to balance the
    resistive losses of the component.

    Raises:
        ValueError: If a DC component has converters, none of them in V_DC mode.
    """
    dc_nodes = network.get_dc_nodes()
    if dc_nodes.empty:
        return
    try:
        check_dc_components_have_a_power_balancing_v_dc_converter(
            network.get_voltage_source_converters(), get_dc_nodes_with_component(dc_nodes, network.get_dc_buses()))
    except ValueError as error:
        raise ValueError(f'{V_DC_CONVERTER_PER_DC_COMPONENT}: {error}') from error


DEFAULT_CHECKS: 'dict[str, Check]' = {
    NON_EMPTY_NETWORK: network_is_not_empty,
    DC_LINES_CONNECTED: dc_lines_are_connected,
    ONE_DC_NOMINAL_VOLTAGE: dc_components_have_one_nominal_voltage,
    DC_COMPONENTS_GROUNDED: dc_components_are_grounded,
    V_DC_CONVERTER_PER_DC_COMPONENT: dc_components_have_a_v_dc_converter,
}
"""Checks of the predefined problems, keyed by their title, in the order they run. Each predefined problem gets a
copy."""


def validate_acdc_network(network: Network) -> None:
    """
    Validate the ACDC network for ACDC OPF solver.

    Performs pre-solver validation checks on the ACDC network to ensure consistency
    and proper configuration before optimization.

    Args:
        network: The network to validate.

    Raises:
        ValueError: If any of the following conditions are violated:
            - A DC component uses multiple nominal voltages.
            - A DC component has no connected DcGround.
            - A DC component has a converter but none in V_DC mode.
    """
    dc_nodes = network.get_dc_nodes()
    if dc_nodes.empty:
        return

    dc_buses = network.get_dc_buses()
    dc_lines = network.get_dc_lines()
    dc_grounds = network.get_dc_grounds()
    voltage_source_converters = network.get_voltage_source_converters()
    dc_nodes_with_component = get_dc_nodes_with_component(dc_nodes, dc_buses)

    check_no_dangling_dc_lines(dc_lines)

    check_dc_nodes_have_same_nominal_voltage_per_dc_component(dc_nodes_with_component)

    check_dc_components_have_a_connected_ground(dc_grounds, dc_nodes_with_component)

    check_dc_components_have_a_power_balancing_v_dc_converter(voltage_source_converters, dc_nodes_with_component)


def get_dc_nodes_with_component(dc_nodes: DataFrame, dc_buses: DataFrame) -> DataFrame:
    # DC nodes reference their DC bus. The DC component is carried by the DC bus,
    # so map each DC node to its component before running component-level checks.

    return dc_nodes.merge(
        dc_buses[["dc_component"]],
        left_on="dc_bus_id",
        right_index=True,
        how="left",
        validate="m:1",
    )


def check_dc_nodes_have_same_nominal_voltage_per_dc_component(dc_nodes_with_component: DataFrame) -> None:
    if dc_nodes_with_component["nominal_v"].isna().any():
        nodes_without_nominal_v = sorted(
            dc_nodes_with_component[dc_nodes_with_component["nominal_v"].isna()].index
        )

        raise ValueError(
            "Invalid detailed-DC network for ACDC OPF: "
            f"some DC nodes have no nominal voltage: {nodes_without_nominal_v}"
        )

    for dc_component, component_nodes in dc_nodes_with_component.groupby("dc_component"):
        nominal_voltages = sorted(component_nodes["nominal_v"].unique())

        if len(nominal_voltages) != 1:
            component_node_ids = sorted(component_nodes.index)

            raise ValueError(
                "Invalid detailed-DC network for ACDC OPF: "
                f"DC component {dc_component} has several nominal voltages: {nominal_voltages}. "
                f"DC nodes: {component_node_ids}"
            )

def check_dc_components_have_a_connected_ground(
    dc_grounds: DataFrame,
    dc_nodes_with_component: DataFrame,
) -> None:
    node_to_component = (
        dc_nodes_with_component["dc_component"]
        .dropna()
        .to_dict()
    )

    grounded_components = {
        node_to_component[ground.dc_node_id]
        for ground in dc_grounds.itertuples()
        if ground.connected and ground.dc_node_id in node_to_component
    }

    all_dc_components = set(node_to_component.values())
    ungrounded_components = all_dc_components - grounded_components

    if ungrounded_components:
        raise ValueError(
            "Invalid detailed-DC network for ACDC OPF: "
            "DC components have no connected ground: "
            f"{sorted(ungrounded_components)}"
        )

def check_dc_components_have_a_power_balancing_v_dc_converter(
    voltage_source_converters: DataFrame,
    dc_nodes_with_component: DataFrame,
) -> None:
    # Only V_DC leaves a converter's power free; P_PCC pins it.
    node_to_component = (
        dc_nodes_with_component["dc_component"]
        .dropna()
        .to_dict()
    )

    components_with_a_converter: set = set()
    components_with_a_v_dc_converter: set = set()
    for converter in voltage_source_converters.itertuples():
        # TODO: dc_connected1/2 is ignored, so a DC-disconnected V_DC converter still counts here and in the model.
        component = node_to_component.get(converter.dc_node1_id)
        if component is None:
            continue
        components_with_a_converter.add(component)
        if converter.control_mode == "V_DC":
            components_with_a_v_dc_converter.add(component)

    components_missing_one = components_with_a_converter - components_with_a_v_dc_converter

    if components_missing_one:
        raise ValueError(
            "Invalid detailed-DC network for ACDC OPF: "
            "DC components have a converter but none in V_DC mode to absorb resistive losses: "
            f"{sorted(components_missing_one)}"
        )

def check_no_dangling_dc_lines(dc_lines: DataFrame) -> None:
    invalid_lines: list[str] = []

    for row in dc_lines.itertuples():
        if not (row.dc_node1_id and row.dc_node2_id):
            invalid_lines.append(str(row.Index))

    if invalid_lines:
        raise ValueError(
            "Invalid detailed-DC network for ACDC OPF: "
            f"DC lines must be connected on both sides. Invalid lines: {sorted(invalid_lines)}"
        )
