# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Checks of the network carried by a problem and run before the solve."""
import platform

import pandas as pd
import pytest

import pypowsybl as pp
from pypowsybl.network import ElementType, Network
from pypowsybl.opf import OpfProblem, Quantity, Target, Variable, catalog
from pypowsybl.opf.checks import (CONVERTERS_CONNECTED_ON_AC_SIDE, V_DC_CONVERTER_PER_DC_COMPONENT, Check,
                                  NetworkCheckError)

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

CONV_P = Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER)


class CheckFailed(Exception):
    """Raised by the checks of the client in these tests."""


def loadflow_with_free_converter_active_power() -> OpfProblem:
    problem = catalog.loadflow()
    problem.controls[CONV_P] = Variable()
    return problem


def create_monopolar_network_without_v_dc_converter() -> Network:
    """AC DC monopolar network where conv45 holds 30 MW instead of the DC voltage."""
    network = pp.network.create_ac_dc_monopolar_network()
    # The target comes first: the network rejects a P_PCC converter without a valid target_p.
    network.update_voltage_source_converters(id='conv45', target_p=30.0)
    network.update_voltage_source_converters(id='conv45', control_mode='P_PCC')
    return network


def test_predefined_problem_rejects_a_dc_component_without_v_dc_converter():
    network = create_monopolar_network_without_v_dc_converter()
    problem = loadflow_with_free_converter_active_power()

    with pytest.raises(NetworkCheckError, match=V_DC_CONVERTER_PER_DC_COMPONENT.title) as error:
        pp.opf.run(network, problem)

    assert error.value.check == V_DC_CONVERTER_PER_DC_COMPONENT


def test_without_the_balancing_check_run_solves_a_dc_component_without_v_dc_converter():
    network = create_monopolar_network_without_v_dc_converter()
    problem = loadflow_with_free_converter_active_power()
    problem.checks.remove(V_DC_CONVERTER_PER_DC_COMPONENT)

    assert pp.opf.run(network, problem).converged


def test_a_check_sees_the_problem_run_works_on():
    seen = []

    def spy(network: Network, problem: OpfProblem) -> None:
        seen.append(problem)

    problem = catalog.loadflow()
    problem.checks.append(Check('Spy', spy))

    result = pp.opf.run(pp.network.create_ieee14(), problem)

    assert len(seen) == 1
    assert seen[0] is result.problem
    assert seen[0].controls == problem.controls


def failing_check(network: Network, problem: OpfProblem) -> None:
    raise CheckFailed('The client check failed')


def test_a_failing_check_stops_the_run_before_the_solve():
    network = pp.network.create_ieee14()
    buses_before = network.get_buses()
    problem = catalog.loadflow()
    problem.checks.append(Check('Failing', failing_check))

    with pytest.raises(CheckFailed):
        pp.opf.run(network, problem)

    pd.testing.assert_frame_equal(network.get_buses(), buses_before)


def test_predefined_problem_rejects_a_converter_disconnected_on_its_ac_side():
    network = pp.network.create_ac_dc_bipolar_network()
    network.update_voltage_source_converters(id='conv23', connected1=False)
    problem = catalog.loadflow()

    with pytest.raises(NetworkCheckError, match=f"{CONVERTERS_CONNECTED_ON_AC_SIDE.title}: .*conv23") as error:
        pp.opf.run(network, problem)

    assert error.value.check == CONVERTERS_CONNECTED_ON_AC_SIDE
