# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import dataclasses
import platform

import pandas as pd
import pyoptinterface as poi
import pytest
from pyoptinterface import ExprBuilder

import pypowsybl as pp
from pypowsybl.network import ElementType
from pypowsybl.opf import OptimalPowerFlowMode, OptimalPowerFlowParameters
from pypowsybl.opf.impl.model.cost_function import CostFunction
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_context import VariableContext
from pypowsybl.opf.impl.problem import Penalized, Variable, catalog
from pypowsybl.opf.impl.run import run
from pypowsybl.opf.impl import settings as settings_module
from pypowsybl.opf.impl.settings import Settings, WriteBack
from pypowsybl.opf.impl.target import Quantity, Target

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

INFEASIBLE_VOLTAGE_BOUNDS = (1.5, 1.5)


@pytest.fixture(autouse=True)
def reset_global_settings():
    """Restore the global settings after each test, so that a test changing them does not leak into others."""
    yield
    default = Settings()
    for settings_field in dataclasses.fields(Settings):
        setattr(settings_module.settings, settings_field.name, getattr(default, settings_field.name))

GEN_P = Target(ElementType.GENERATOR, Quantity.ACTIVE_POWER)
GEN_V = Target(ElementType.GENERATOR, Quantity.VOLTAGE)
BAT_P = Target(ElementType.BATTERY, Quantity.ACTIVE_POWER)


class MinimizeTotalGeneration(CostFunction):
    def create(self, network_cache: NetworkCache, variable_context: VariableContext) -> ExprBuilder:
        cost = poi.ExprBuilder()
        for gen_num, row in enumerate(network_cache.generators.itertuples(index=False)):
            if row.bus_id:
                cost -= variable_context.gen_p_vars[gen_num]
        return cost

    def priced(self) -> set[Target]:
        return {GEN_P}


@pytest.mark.parametrize('factory', [catalog.loadflow, catalog.redispatching, catalog.acdc])
def test_ready_made_problem_is_a_new_instance(factory):
    """Each call to a ready-made factory returns an independent instance: mutating one problem does not
    alter the next one built.
    """
    reference = factory()
    problem = factory()
    assert problem is not reference
    problem.controls[GEN_V] = Penalized(quadratic=5)
    problem.controls[BAT_P] = Penalized(linear=5)
    problem.limits.enforced.add(Target(ElementType.LINE, Quantity.VOLTAGE))
    problem.limits.reactive_bounds_reduction = 0.3
    problem.model.twt_split_shunt_admittance = True
    other = factory()
    assert other.controls == reference.controls
    assert other.limits == reference.limits
    assert other.model == reference.model


def test_loadflow_problem_converges():
    """Running the loadflow problem on the IEEE 14 network converges."""
    result = run(pp.network.create_ieee14(), catalog.loadflow())
    assert result.converged


def test_legacy_run_ac_with_custom_parameters_converges():
    """The legacy pp.opf.run_ac entry point still converges with redispatching mode and custom
    parameters.
    """
    network = pp.network.create_ieee14()
    converged = pp.opf.run_ac(network, OptimalPowerFlowParameters(
        mode=OptimalPowerFlowMode.REDISPATCHING, reactive_bounds_reduction=0.2,
        twt_split_shunt_admittance=True, default_voltage_bounds=(0.9, 1.1)))
    assert converged


def test_problem_with_user_cost_function_converges():
    """Running a problem with a user-defined cost function converges."""
    problem = catalog.loadflow()
    problem.cost_function = MinimizeTotalGeneration()
    problem.controls[GEN_P] = Variable()
    result = run(pp.network.create_ieee14(), problem)
    assert result.converged


def test_infeasible_problem_does_not_converge_and_reports_the_solver_status():
    problem = catalog.loadflow()
    problem.limits.default_voltage_bounds = INFEASIBLE_VOLTAGE_BOUNDS

    result = run(pp.network.create_ieee14(), problem)

    assert not result.converged
    assert result.status == 'LOCALLY_INFEASIBLE'


def test_voltage_bounds_fall_back_on_the_settings_passed_to_run():
    result = run(pp.network.create_ieee14(), catalog.loadflow(),
                 settings=Settings(default_voltage_bounds=INFEASIBLE_VOLTAGE_BOUNDS))

    assert not result.converged


def test_voltage_bounds_of_the_problem_prevail_over_the_settings():
    problem = catalog.loadflow()
    problem.limits.default_voltage_bounds = (0.8, 1.1)

    result = run(pp.network.create_ieee14(), problem,
                 settings=Settings(default_voltage_bounds=INFEASIBLE_VOLTAGE_BOUNDS))

    assert result.converged


def test_global_settings_are_used_when_none_are_passed():
    settings_module.settings.default_voltage_bounds = INFEASIBLE_VOLTAGE_BOUNDS

    result = run(pp.network.create_ieee14(), catalog.loadflow())

    assert not result.converged


def test_run_does_not_change_the_problem_passed():
    problem = catalog.loadflow()

    run(pp.network.create_ieee14(), problem)

    assert problem.limits.default_voltage_bounds is None


def test_changing_the_problem_after_the_run_does_not_change_the_result():
    problem = catalog.loadflow()
    result = run(pp.network.create_ieee14(), problem)

    problem.limits.reactive_bounds_reduction = 0.5

    assert result.problem.limits.reactive_bounds_reduction == 0.1


def test_enforcing_a_limit_other_than_line_current_is_rejected():
    problem = catalog.loadflow()
    problem.limits.enforced.add(Target(ElementType.LINE, Quantity.VOLTAGE))

    with pytest.raises(ValueError, match='LINE'):
        run(pp.network.create_ieee14(), problem)


def test_control_of_an_unsupported_family_is_rejected():
    problem = catalog.loadflow()
    problem.controls[Target(ElementType.LOAD, Quantity.ACTIVE_POWER)] = Penalized(quadratic=1.0)

    with pytest.raises(ValueError, match='LOAD'):
        run(pp.network.create_ieee14(), problem)


# Network tables written back by the OPF.
WRITTEN_BACK_TABLES = ['buses', 'generators', 'lines', '2_windings_transformers', 'vsc_converter_stations',
                       'voltage_source_converters', 'dc_nodes', 'dc_lines']


@pytest.mark.parametrize('create_network, problem', [
    (pp.network.create_ieee14, catalog.loadflow),
    (pp.network.create_ac_dc_bipolar_network, catalog.acdc),
])
def test_never_write_back_leaves_the_network_unchanged(create_network, problem):
    """With write-back disabled, the run converges and the tables written by the OPF stay unchanged."""
    network = create_network()
    before = {table: getattr(network, f'get_{table}')() for table in WRITTEN_BACK_TABLES}

    result = run(network, problem(), settings=Settings(write_back=WriteBack.NEVER))

    assert result.converged
    for table, df in before.items():
        pd.testing.assert_frame_equal(getattr(network, f'get_{table}')(), df)


def test_global_settings_do_not_change_the_legacy_entry_point():
    settings_module.settings.write_back = WriteBack.NEVER
    network = pp.network.create_ieee14()
    buses_before = network.get_buses()

    assert pp.opf.run_ac(network)

    assert not network.get_buses().equals(buses_before)


def create_ieee14_with_battery() -> pp.network.Network:
    network = pp.network.create_ieee14()
    network.create_batteries(id='BAT', voltage_level_id='VL4', bus_id='B4', min_p=-50, max_p=50, target_p=10,
                             target_q=0)
    return network


# No other test covers batteries: the network cache reads the voltageRegulation extension, which is not available.
@pytest.mark.xfail(raises=pp.PyPowsyblError, strict=True,
                   reason='The network cache cannot be built for a network with batteries')
def test_a_network_with_batteries_can_be_solved():
    assert run(create_ieee14_with_battery(), catalog.loadflow()).converged
