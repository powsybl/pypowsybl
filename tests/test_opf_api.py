# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import platform

import pandas as pd
import pytest

import pypowsybl as pp
from pypowsybl.network import ElementType
from pypowsybl.opf import (Fixed, NetworkModel, OpfProblem, Penalized, Quantity, Settings, SolveParameters, Target,
                           Variable, WriteBack, catalog)

from opf_networks import (SMALL_NETWORK_NOMINAL_V_KV, SMALL_NETWORK_TARGET_V_PU, create_multi_terminal_p_pcc_network,
                          create_one_bus_network, create_two_bus_network, two_bus_sending_end_voltage_pu)

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

INFEASIBLE_VOLTAGE_BOUNDS = (1.5, 1.5)


@pytest.fixture(autouse=True)
def reset_global_settings():
    """Restore the global settings after each test, so that a test changing them does not leak into others."""
    yield
    pp.opf.set_settings(Settings())


GEN_P = Target(ElementType.GENERATOR, Quantity.ACTIVE_POWER)


def test_infeasible_problem_does_not_converge_and_reports_the_solver_status():
    problem = catalog.loadflow()
    problem.limits.default_voltage_bounds = INFEASIBLE_VOLTAGE_BOUNDS

    result = pp.opf.run(pp.network.create_ieee14(), problem)

    assert not result.converged
    assert result.status == 'LOCALLY_INFEASIBLE'


def bus_voltages_pu(network: pp.network.Network) -> pd.Series:
    buses = network.get_buses().join(network.get_voltage_levels()['nominal_v'], on='voltage_level_id')
    return buses['v_mag'] / buses['nominal_v']


# Default voltage bounds that contain the voltage setpoint of the generator of the small networks, and bounds that
# exclude it: under the latter, the voltage saturates at their maximum.
WIDE_BOUNDS = (0.9, 1.1)
TIGHT_BOUNDS = (0.94, 1.04)
TIGHT_MAX_V_PU = TIGHT_BOUNDS[1]

# Voltages solved for in the tests below are within about 1e-7 of their exact value (Ipopt relaxes bounds by
# about 1e-8).
V_TOLERANCE_PU = 1e-6


@pytest.mark.parametrize('problem_bounds, settings_bounds, expected_v_pu', [
    (None, TIGHT_BOUNDS, TIGHT_MAX_V_PU),
    (None, WIDE_BOUNDS, SMALL_NETWORK_TARGET_V_PU),
    (TIGHT_BOUNDS, WIDE_BOUNDS, TIGHT_MAX_V_PU),
    (WIDE_BOUNDS, TIGHT_BOUNDS, SMALL_NETWORK_TARGET_V_PU),
], ids=['settings-tight', 'settings-wide', 'problem-tight-over-settings-wide', 'problem-wide-over-settings-tight'])
def test_voltage_is_held_in_the_default_bounds_of_the_problem_else_of_the_settings(problem_bounds, settings_bounds,
                                                                                   expected_v_pu):
    """The voltage setpoint lies inside the wide bounds and above the tight ones, so the solved voltage shows which
    default bounds the run used."""
    network = create_one_bus_network()
    problem = catalog.loadflow()
    problem.limits.default_voltage_bounds = problem_bounds

    pp.opf.run(network, problem, settings=Settings(default_voltage_bounds=settings_bounds))

    assert bus_voltages_pu(network)['VL_0'] == pytest.approx(expected_v_pu, abs=V_TOLERANCE_PU)


def test_global_settings_are_used_when_none_are_passed():
    pp.opf.set_settings(default_voltage_bounds=TIGHT_BOUNDS)
    network = create_one_bus_network()

    pp.opf.run(network, catalog.loadflow())

    assert bus_voltages_pu(network)['VL_0'] == pytest.approx(TIGHT_MAX_V_PU, abs=V_TOLERANCE_PU)


def test_voltage_limits_of_a_voltage_level_prevail_over_the_default_bounds():
    """VL1 declares wide limits and VL2 none, under default bounds with a maximum of 1.02. At the setpoint of B1,
    B2 would be at 1.0397, so B2 is held at 1.02, and B1 at the voltage the line then sets, 1.0408: had the default
    bounds applied to B1, it could not exceed 1.02."""
    max_v_pu = 1.02
    network = create_two_bus_network()
    network.update_voltage_levels(id='VL1', low_voltage_limit=WIDE_BOUNDS[0] * SMALL_NETWORK_NOMINAL_V_KV,
                                  high_voltage_limit=WIDE_BOUNDS[1] * SMALL_NETWORK_NOMINAL_V_KV)

    pp.opf.run(network, catalog.loadflow(), settings=Settings(default_voltage_bounds=(0.94, max_v_pu)))

    voltages = bus_voltages_pu(network)
    assert voltages['VL2_0'] == pytest.approx(max_v_pu, abs=V_TOLERANCE_PU)
    assert voltages['VL1_0'] == pytest.approx(two_bus_sending_end_voltage_pu(max_v_pu), abs=V_TOLERANCE_PU)
    assert voltages['VL1_0'] > max_v_pu + 0.02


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
    """A control whose treatment is neither a Penalized nor a Variable instance is rejected."""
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


def test_voltage_penalty_settles_where_its_linear_and_quadratic_terms_balance():
    """On the one-bus network, the voltage is free within its bounds. The penalty
    linear * (v - target_v) + quadratic * (v - target_v)**2 is minimal at v = target_v - linear / (2 * quadratic).
    Ignoring the linear term would give target_v; ignoring the quadratic term or swapping the weights, the minimum
    bound."""
    linear, quadratic = 0.02, 1.0
    network = create_one_bus_network()
    problem = OpfProblem(controls={Target(ElementType.GENERATOR, Quantity.VOLTAGE): Penalized(linear=linear,
                                                                                            quadratic=quadratic)})
    problem.limits.default_voltage_bounds = WIDE_BOUNDS

    assert pp.opf.run(network, problem).converged

    assert bus_voltages_pu(network)['VL_0'] == pytest.approx(SMALL_NETWORK_TARGET_V_PU - linear / (2 * quadratic),
                                                          abs=V_TOLERANCE_PU)


# DC losses of the multi-terminal network, neglected in the expected dispatch, stay below 0.02 MW.
P_TOLERANCE_MW = 0.05


def test_active_power_penalties_of_generators_and_converters_have_their_own_weights():
    """On the multi-terminal network, convA is switched to V_DC mode and holds the DC voltage. convB absorbs its
    fixed 50 MW from B, so gB = 150 MW. Neglecting DC losses, convA balances the DC system: p_A = -50 - p_C, so
    gA = p_A and gC = 100 + p_C. All active power setpoints of the penalized elements are 0 but convB's, so the
    objective is w_gen * (gA**2 + gC**2) + w_conv * p_C**2 plus a constant, minimal at
    p_C = -150 * w_gen / (2 * w_gen + w_conv). With w_gen = 1 and w_conv = 2, p_C = -37.5 MW; swapping the weights
    would give -60 MW, ignoring the converter weight -75 MW, ignoring the generator weight 0 MW."""
    w_gen, w_conv = 1.0, 2.0
    network = create_multi_terminal_p_pcc_network()
    network.update_voltage_source_converters(id='convA', control_mode='V_DC')
    problem = OpfProblem(controls={
        GEN_P: Penalized(quadratic=w_gen),
        Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER): Penalized(quadratic=w_conv),
        Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.DC_VOLTAGE): Fixed()})

    assert pp.opf.run(network, problem).converged

    expected_p_c_mw = -150.0 * w_gen / (2 * w_gen + w_conv)
    assert network.get_voltage_source_converters().loc['convC', 'p_ac'] == pytest.approx(expected_p_c_mw,
                                                                                         abs=P_TOLERANCE_MW)


# The penalized setpoints below are reached exactly: the solver stops within 1e-5 kV and 1e-8 Mvar of them.
DC_V_TOLERANCE_KV = 1e-3
V_TOLERANCE_KV = 1e-3
Q_TOLERANCE_MVAR = 1e-4


def test_dc_voltage_penalty_applies_to_converters_in_v_dc_mode_only():
    """On the bipolar network, conv45 is in V_DC mode and conv23 in P_PCC mode, with its active power fixed. The
    two converters are linked by DC lines whose voltage drop is a few tens of volts. conv45 reaches its DC voltage
    setpoint of 410 kV. Had the penalty also applied to conv23, with a setpoint of 380 kV, conv45 would settle
    halfway, around 395 kV."""
    network = pp.network.create_ac_dc_bipolar_network()
    network.update_voltage_source_converters(id=['conv23', 'conv45'], target_v_dc=[380.0, 410.0])
    problem = OpfProblem(controls={
        Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.DC_VOLTAGE): Penalized(quadratic=1.0),
        Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER): Fixed()})

    assert pp.opf.run(network, problem).converged

    dc_v_kv = network.get_dc_nodes()['v']
    assert dc_v_kv['dn4p'] - dc_v_kv['dn4n'] == pytest.approx(410.0, abs=DC_V_TOLERANCE_KV)


def test_reactive_power_penalty_applies_to_converters_without_voltage_regulation_only():
    """On the asymmetric monopolar network, conv23 regulates its AC voltage, held by a Fixed control at 390 kV, and
    conv45 does not. The penalized quantities, the voltage of g1 and the reactive power of conv45, can both reach their
    setpoints, so the optimum is exact: conv45 at -20 Mvar and g1 at 390 kV. Without the penalty, conv45 would end
    near 1 Mvar. Had the penalty also applied to conv23, whose setpoint of 100 Mvar is reachable only by moving the
    voltage of g1, g1 would end about 1 kV above its setpoint."""
    network = pp.network.create_ac_dc_monopolar_network()
    network.update_voltage_source_converters(id='conv23', target_v_ac=390.0)
    network.update_voltage_source_converters(id='conv23', voltage_regulator_on=True)
    network.update_voltage_source_converters(id=['conv23', 'conv45'], target_q=[100.0, -20.0])
    problem = OpfProblem(controls={
        Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.REACTIVE_POWER): Penalized(quadratic=1.0),
        Target(ElementType.GENERATOR, Quantity.VOLTAGE): Penalized(quadratic=1.0),
        Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.VOLTAGE): Fixed(),
        Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.ACTIVE_POWER): Fixed(),
        Target(ElementType.VOLTAGE_SOURCE_CONVERTER, Quantity.DC_VOLTAGE): Fixed()})

    assert pp.opf.run(network, problem).converged

    assert network.get_voltage_source_converters().loc['conv45', 'q_ac'] == pytest.approx(-20.0,
                                                                                          abs=Q_TOLERANCE_MVAR)
    assert network.get_buses().loc['vl1_0', 'v_mag'] == pytest.approx(390.0, abs=V_TOLERANCE_KV)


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


def test_solver_option_that_cannot_be_set_is_rejected_with_its_name_and_value():
    parameters = SolveParameters(engine_options={'tol': [1e-6]})

    with pytest.raises(ValueError, match=r"IPOPT option 'tol' to \[1e-06\]"):
        pp.opf.run(pp.network.create_ieee14(), catalog.loadflow(), parameters)


@pytest.mark.parametrize('run_opf', [lambda n: pp.opf.run(n, OpfProblem()),
                                     pytest.param(pp.opf.run_ac, marks=pytest.mark.filterwarnings(
                                         'ignore:run_ac and OptimalPowerFlow are deprecated:DeprecationWarning'))],
                         ids=['run-without-checks', 'run_ac'])
def test_an_empty_network_is_rejected(run_opf):
    """The solver would abort the process on a model without variables."""
    with pytest.raises(ValueError, match='no AC bus and no DC node'):
        run_opf(pp.network.create_empty())


# Network tables written back by the OPF.
WRITTEN_BACK_TABLES = ['buses', 'generators', 'lines', '2_windings_transformers', 'vsc_converter_stations',
                       'voltage_source_converters', 'dc_nodes', 'dc_lines']


def test_never_write_back_leaves_the_network_unchanged():
    """With write-back disabled, the run converges and the tables written by the OPF stay unchanged."""
    network = pp.network.create_ac_dc_bipolar_network()
    before = {table: getattr(network, f'get_{table}')() for table in WRITTEN_BACK_TABLES}

    result = pp.opf.run(network, catalog.dc_loss_minimization(), settings=Settings(write_back=WriteBack.NEVER))

    assert result.converged
    for table, df in before.items():
        pd.testing.assert_frame_equal(getattr(network, f'get_{table}')(), df)


@pytest.mark.filterwarnings('ignore:run_ac and OptimalPowerFlow are deprecated:DeprecationWarning')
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
