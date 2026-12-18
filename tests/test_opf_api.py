# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import platform

import pandas as pd
import pyoptinterface as poi
import pytest
from pyoptinterface import ExprBuilder

import pypowsybl as pp
from pypowsybl.network import ElementType
from pypowsybl.opf import (CostFunction, Fixed, NetworkModel, OptimalPowerFlowMode, OptimalPowerFlowParameters,
                           Penalized, Quantity, Settings, Target, Variable, WriteBack, catalog)
from pypowsybl.opf.impl.acdc_network_validator import DEFAULT_CHECKS
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_context import VariableContext

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

INFEASIBLE_VOLTAGE_BOUNDS = (1.5, 1.5)


@pytest.fixture(autouse=True)
def reset_global_settings():
    """Restore the global settings after each test, so that a test changing them does not leak into others."""
    yield
    pp.opf.set_settings(Settings())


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


@pytest.mark.parametrize('factory', [catalog.loadflow, catalog.redispatching, catalog.dc_loss_minimization])
def test_predefined_problem_is_a_new_instance(factory):
    """Each call to the factory of a predefined problem returns an independent instance: mutating one problem does not
    alter the next one built, nor the default checks.
    """
    default_titles = list(DEFAULT_CHECKS)
    reference = factory()
    problem = factory()
    assert problem is not reference
    problem.controls[GEN_V] = Penalized(quadratic=5)
    problem.controls[BAT_P] = Penalized(linear=5)
    problem.limits.enforced.add(Target(ElementType.LINE, Quantity.VOLTAGE))
    problem.limits.reactive_bounds_reduction = 0.3
    problem.model.twt_split_shunt_admittance = True
    del problem.checks[next(iter(problem.checks))]
    problem.checks['Client check'] = lambda network, opf_problem: None
    other = factory()
    assert other.controls == reference.controls
    assert other.limits == reference.limits
    assert other.model == reference.model
    assert other.checks == reference.checks
    assert list(DEFAULT_CHECKS) == default_titles


def test_loadflow_problem_converges():
    """Running the loadflow problem on the IEEE 14 network converges."""
    result = pp.opf.run(pp.network.create_ieee14(), catalog.loadflow())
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
    result = pp.opf.run(pp.network.create_ieee14(), problem)
    assert result.converged


class RecordingCostFunction(MinimizeTotalGeneration):
    def __init__(self) -> None:
        super().__init__()
        self.created = False

    def create(self, network_cache: NetworkCache, variable_context: VariableContext) -> ExprBuilder:
        self.created = True
        return super().create(network_cache, variable_context)


def test_run_uses_a_copy_of_the_cost_function():
    """The run builds the objective from a copy of the cost function, returned with the result: the instance passed
    is left untouched."""
    cost_function = RecordingCostFunction()
    problem = catalog.loadflow()
    problem.cost_function = cost_function

    result = pp.opf.run(pp.network.create_ieee14(), problem)

    copied = result.problem.cost_function
    assert not cost_function.created
    assert isinstance(copied, RecordingCostFunction) and copied is not cost_function and copied.created


def test_infeasible_problem_does_not_converge_and_reports_the_solver_status():
    problem = catalog.loadflow()
    problem.limits.default_voltage_bounds = INFEASIBLE_VOLTAGE_BOUNDS

    result = pp.opf.run(pp.network.create_ieee14(), problem)

    assert not result.converged
    assert result.status == 'LOCALLY_INFEASIBLE'


def test_voltage_bounds_fall_back_on_the_settings_passed_to_run():
    result = pp.opf.run(pp.network.create_ieee14(), catalog.loadflow(),
                        settings=Settings(default_voltage_bounds=INFEASIBLE_VOLTAGE_BOUNDS))

    assert not result.converged


def test_voltage_bounds_of_the_problem_prevail_over_the_settings():
    problem = catalog.loadflow()
    problem.limits.default_voltage_bounds = (0.8, 1.1)

    result = pp.opf.run(pp.network.create_ieee14(), problem,
                        settings=Settings(default_voltage_bounds=INFEASIBLE_VOLTAGE_BOUNDS))

    assert result.converged


def test_global_settings_are_used_when_none_are_passed():
    pp.opf.set_settings(Settings(default_voltage_bounds=INFEASIBLE_VOLTAGE_BOUNDS))

    result = pp.opf.run(pp.network.create_ieee14(), catalog.loadflow())

    assert not result.converged


def test_global_settings_can_be_read_back():
    settings = Settings(write_back=WriteBack.NEVER)

    pp.opf.set_settings(settings)

    assert pp.opf.get_settings() == settings


def test_setting_global_settings_of_another_type_is_rejected():
    with pytest.raises(TypeError, match='Settings'):
        pp.opf.set_settings(WriteBack.NEVER)


def test_keywords_change_only_the_global_settings_they_name():
    pp.opf.set_settings(Settings(default_voltage_bounds=INFEASIBLE_VOLTAGE_BOUNDS))

    pp.opf.set_settings(write_back=WriteBack.NEVER)

    assert pp.opf.get_settings() == Settings(write_back=WriteBack.NEVER,
                                             default_voltage_bounds=INFEASIBLE_VOLTAGE_BOUNDS)


def test_unknown_keyword_is_rejected():
    with pytest.raises(TypeError, match='write_bakc'):
        pp.opf.set_settings(write_bakc=WriteBack.NEVER)


def test_settings_and_keywords_together_are_rejected():
    with pytest.raises(TypeError):
        pp.opf.set_settings(Settings(), write_back=WriteBack.NEVER)


def test_set_settings_without_arguments_is_rejected():
    with pytest.raises(TypeError):
        pp.opf.set_settings()


def test_run_does_not_change_the_problem_passed():
    problem = catalog.loadflow()

    pp.opf.run(pp.network.create_ieee14(), problem)

    assert problem.limits.default_voltage_bounds is None


def test_changing_the_problem_after_the_run_does_not_change_the_result():
    problem = catalog.loadflow()
    result = pp.opf.run(pp.network.create_ieee14(), problem)

    problem.limits.reactive_bounds_reduction = 0.5

    assert result.problem.limits.reactive_bounds_reduction == 0.1


def test_enforcing_a_limit_other_than_line_current_is_rejected():
    problem = catalog.loadflow()
    problem.limits.enforced.add(Target(ElementType.LINE, Quantity.VOLTAGE))

    with pytest.raises(ValueError, match='LINE'):
        pp.opf.run(pp.network.create_ieee14(), problem)


def test_control_of_an_unsupported_family_is_rejected():
    problem = catalog.loadflow()
    problem.controls[Target(ElementType.LOAD, Quantity.ACTIVE_POWER)] = Penalized(quadratic=1.0)

    with pytest.raises(ValueError, match='LOAD'):
        pp.opf.run(pp.network.create_ieee14(), problem)


@pytest.mark.parametrize('treatment', [Penalized, 1.0, None], ids=['class', 'float', 'none'])
def test_control_with_an_invalid_treatment_is_rejected(treatment):
    """A control whose treatment is neither a Penalized nor a Variable instance is rejected, instead of being
    silently left free."""
    problem = catalog.loadflow()
    problem.controls[GEN_P] = treatment

    with pytest.raises(ValueError, match='GENERATOR ACTIVE_POWER'):
        pp.opf.run(pp.network.create_ieee14(), problem)


@pytest.mark.parametrize('family, quantity, treatment', [
    (ElementType.GENERATOR, Quantity.REACTIVE_POWER, Variable()),
    (ElementType.BATTERY, Quantity.DC_VOLTAGE, Variable()),
    (ElementType.GENERATOR, Quantity.ACTIVE_POWER, Fixed()),
    (ElementType.VSC_CONVERTER_STATION, Quantity.VOLTAGE, Fixed()),
])
def test_control_unsupported_for_its_family_is_rejected(family, quantity, treatment):
    problem = catalog.loadflow()
    problem.controls[Target(family, quantity)] = treatment
    with pytest.raises(ValueError, match=family.name):
        pp.opf.run(pp.network.create_ieee14(), problem)


@pytest.mark.parametrize('treatment', [Fixed, 1.0], ids=['class', 'float'])
def test_converter_control_with_an_invalid_treatment_is_rejected(treatment):
    problem = catalog.loadflow()
    problem.controls[Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.DC_VOLTAGE)] = treatment
    with pytest.raises(ValueError, match='The treatment of the control VOLTAGE_SOURCE_CONVERTER DC_VOLTAGE must be'):
        pp.opf.run(pp.network.create_ieee14(), problem)


def test_network_model_without_its_equations_cannot_be_instantiated():
    class Incomplete(NetworkModel):
        pass

    with pytest.raises(TypeError):
        Incomplete()


def test_network_model_other_than_acdc_is_rejected():
    class OtherModel(NetworkModel):
        def physics_equations(self):
            return []

        def structural_bounds(self):
            return []

    problem = catalog.loadflow()
    problem.model = OtherModel()
    with pytest.raises(ValueError, match='OtherModel'):
        pp.opf.run(pp.network.create_ieee14(), problem)


# Network tables written back by the OPF.
WRITTEN_BACK_TABLES = ['buses', 'generators', 'lines', '2_windings_transformers', 'vsc_converter_stations',
                       'voltage_source_converters', 'dc_nodes', 'dc_lines']


@pytest.mark.parametrize('create_network, problem', [
    (pp.network.create_ieee14, catalog.loadflow),
    (pp.network.create_ac_dc_bipolar_network, catalog.dc_loss_minimization),
])
def test_never_write_back_leaves_the_network_unchanged(create_network, problem):
    """With write-back disabled, the run converges and the tables written by the OPF stay unchanged."""
    network = create_network()
    before = {table: getattr(network, f'get_{table}')() for table in WRITTEN_BACK_TABLES}

    result = pp.opf.run(network, problem(), settings=Settings(write_back=WriteBack.NEVER))

    assert result.converged
    for table, df in before.items():
        pd.testing.assert_frame_equal(getattr(network, f'get_{table}')(), df)


def test_global_settings_do_not_change_the_legacy_entry_point():
    pp.opf.set_settings(Settings(write_back=WriteBack.NEVER))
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
    assert pp.opf.run(create_ieee14_with_battery(), catalog.loadflow()).converged
