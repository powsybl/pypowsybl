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
from pypowsybl.opf.impl.acdc_network_validator import (DC_COMPONENTS_GROUNDED, NON_EMPTY_NETWORK,
                                                         V_DC_CONVERTER_PER_DC_COMPONENT)

from opf_networks import create_two_converter_dc_network

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

CONV_P = Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER)


class CheckFailed(Exception):
    """Raised by the checks of the client in these tests."""


def failing_check(network: Network, problem: OpfProblem) -> None:
    raise CheckFailed('The client check failed')


def loadflow_with_free_converter_active_power() -> OpfProblem:
    problem = catalog.loadflow()
    problem.controls[CONV_P] = Variable()
    return problem


def test_predefined_problem_rejects_a_dc_component_without_v_dc_converter():
    network = create_two_converter_dc_network('P_PCC', 'P_PCC')

    with pytest.raises(ValueError, match=V_DC_CONVERTER_PER_DC_COMPONENT):
        pp.opf.run(network, loadflow_with_free_converter_active_power())


def test_without_the_balancing_check_run_solves_a_dc_component_without_v_dc_converter():
    network = create_two_converter_dc_network('P_PCC', 'P_PCC')
    problem = loadflow_with_free_converter_active_power()
    del problem.checks[V_DC_CONVERTER_PER_DC_COMPONENT]

    assert pp.opf.run(network, problem).converged


def test_a_check_sees_the_problem_run_works_on():
    seen = []

    def spy(network: Network, problem: OpfProblem) -> None:
        seen.append(problem)

    problem = catalog.loadflow()
    problem.checks['Spy'] = spy

    result = pp.opf.run(pp.network.create_ieee14(), problem)

    assert len(seen) == 1
    assert seen[0] is result.problem
    assert seen[0].controls == problem.controls


def test_a_failing_check_stops_the_run_before_the_solve():
    network = pp.network.create_ieee14()
    buses_before = network.get_buses()
    problem = catalog.loadflow()
    problem.checks['Failing'] = failing_check

    with pytest.raises(CheckFailed):
        pp.opf.run(network, problem)

    pd.testing.assert_frame_equal(network.get_buses(), buses_before)


def test_built_in_checks_run_before_the_checks_added_by_the_client():
    network = create_two_converter_dc_network('V_DC', 'P_PCC')
    network.update_dc_grounds(id='dg', connected=False)
    problem = catalog.loadflow()
    problem.checks['Failing'] = failing_check

    with pytest.raises(ValueError, match=DC_COMPONENTS_GROUNDED):
        pp.opf.run(network, problem)


@pytest.mark.parametrize('run_opf', [lambda n: pp.opf.run(n, catalog.loadflow()), pp.opf.run_ac],
                         ids=['run', 'run_ac'])
def test_an_empty_network_is_rejected(run_opf):
    with pytest.raises(ValueError, match=NON_EMPTY_NETWORK):
        run_opf(pp.network.create_empty())
