#
# Copyright (c) 2026, Elia Group (https://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import pandas as pd
import pytest

import pypowsybl as pp
import pypowsybl.report as rp
import pypowsybl.stateestimation as se


@pytest.fixture(autouse=True)
def no_config():
    pp.set_config_read(False)


def add_branch_measurements(network: pp.network.Network, branches: pd.DataFrame) -> None:
    """
    Adds a measurement of the active power, of the reactive power and of the voltage at both sides of the given
    branches. The measured values are the flows and the voltages that are stored in the network, so a load flow
    must run on the network first.

    All the measurements are created in one call, because a call replaces the measurements that an element
    already has.
    """
    buses = network.get_buses()
    measurements = []
    for side, suffix in (('ONE', '1'), ('TWO', '2')):
        quantities = [('ACTIVE_POWER', branches['p' + suffix], 1.0),
                      ('REACTIVE_POWER', branches['q' + suffix], 1.0),
                      ('VOLTAGE', branches['bus' + suffix + '_id'].map(buses.v_mag), 0.1)]
        for measurement_type, values, standard_deviation in quantities:
            measurements.append(pd.DataFrame({'id': [f'{branch_id}_{measurement_type}_{suffix}' for branch_id in branches.index],
                                              'element_id': branches.index,
                                              'type': measurement_type,
                                              'side': side,
                                              'value': values.to_numpy(),
                                              'standard_deviation': standard_deviation,
                                              'valid': True}))
    network.create_extensions('measurements', pd.concat(measurements).set_index('element_id'))


def create_measured_network(create_network=pp.network.create_ieee14, branch_ids=None) -> pp.network.Network:
    """
    Creates a network, runs a load flow on it and adds measurements at both sides of the given branches,
    or of every line and two-winding transformer when no branch is given.
    """
    n = create_network()
    pp.loadflow.run_ac(n)
    columns = ['p1', 'q1', 'p2', 'q2', 'bus1_id', 'bus2_id']
    branches = pd.concat([n.get_lines()[columns], n.get_2_windings_transformers()[columns]])
    add_branch_measurements(n, branches if branch_ids is None else branches.loc[branch_ids])
    return n


@pytest.fixture
def network() -> pp.network.Network:
    """
    The IEEE 14 bus network after a load flow, with measurements at both sides of every branch.
    """
    return create_measured_network()


def test_provider_names_and_default_provider():
    assert 'OpenStateEstimation' in se.get_provider_names()
    assert se.get_default_provider() == 'OpenStateEstimation'
    assert 'maxIterations' in se.get_provider_parameters_names()
    se.set_default_provider('Other')
    assert se.get_default_provider() == 'Other'
    se.set_default_provider('OpenStateEstimation')
    assert se.get_provider_parameters_names('OpenStateEstimation') == se.get_provider_parameters_names()


def test_default_parameters():
    parameters = se.Parameters()
    assert parameters.voltage_init_mode == se.VoltageInitMode.UNIFORM_VALUES
    assert parameters.zero_injection_mode == se.ZeroInjectionMode.HIGH_CONFIDENCE_MEASUREMENT
    assert parameters.bus_injection_policy == se.BusInjectionPolicy.REQUIRE_ALL_METERED
    assert parameters.duplicate_measurement_policy == se.DuplicateMeasurementPolicy.MERGE_INVERSE_VARIANCE
    assert parameters.unobservable_policy == se.UnobservablePolicy.ESTIMATE_OBSERVABLE_ISLANDS
    assert parameters.component_mode == se.ComponentMode.MAIN_CONNECTED
    assert parameters.relative_standard_deviation_floor == 0.0
    assert parameters.residual_threshold == 3.0
    assert not parameters.write_results_to_network
    assert parameters.provider_parameters == {}


def test_parameters_are_converted_to_c_parameters():
    parameters = se.Parameters(voltage_init_mode=se.VoltageInitMode.PREVIOUS_VALUES,
                               zero_injection_mode=se.ZeroInjectionMode.IGNORED,
                               bus_injection_policy=se.BusInjectionPolicy.SUM_METERED,
                               duplicate_measurement_policy=se.DuplicateMeasurementPolicy.KEEP_ALL,
                               unobservable_policy=se.UnobservablePolicy.SKIP_COMPONENT,
                               component_mode=se.ComponentMode.ALL,
                               relative_standard_deviation_floor=0.01,
                               residual_threshold=4.0,
                               write_results_to_network=True,
                               provider_parameters={'maxIterations': '10'})
    c_parameters = parameters._to_c_parameters()
    assert c_parameters.voltage_init_mode == se.VoltageInitMode.PREVIOUS_VALUES
    assert c_parameters.zero_injection_mode == se.ZeroInjectionMode.IGNORED
    assert c_parameters.bus_injection_policy == se.BusInjectionPolicy.SUM_METERED
    assert c_parameters.duplicate_measurement_policy == se.DuplicateMeasurementPolicy.KEEP_ALL
    assert c_parameters.unobservable_policy == se.UnobservablePolicy.SKIP_COMPONENT
    assert c_parameters.component_mode == se.ComponentMode.ALL
    assert c_parameters.relative_standard_deviation_floor == 0.01
    assert c_parameters.residual_threshold == 4.0
    assert c_parameters.write_results_to_network
    assert c_parameters.provider_parameters_keys == ['maxIterations']
    assert c_parameters.provider_parameters_values == ['10']
    assert repr(parameters) == "Parameters(voltage_init_mode=PREVIOUS_VALUES, zero_injection_mode=IGNORED, " \
                               "bus_injection_policy=SUM_METERED, duplicate_measurement_policy=KEEP_ALL, " \
                               "unobservable_policy=SKIP_COMPONENT, component_mode=ALL, " \
                               "relative_standard_deviation_floor=0.01, residual_threshold=4.0, " \
                               "write_results_to_network=True, provider_parameters={'maxIterations': '10'})"


def test_estimate_with_exact_measurements_gives_the_load_flow_state(network):
    load_flow_buses = network.get_buses()[['v_mag', 'v_angle']]
    load_flow_lines = network.get_lines()[['p1', 'q1', 'p2', 'q2']]
    # the DC load flow replaces the voltages and the flows of the AC load flow in the network
    pp.loadflow.run_dc(network)

    result = se.estimate(network, se.Parameters(write_results_to_network=True))

    assert result.status == se.StateEstimationStatus.FULLY_ESTIMATED
    assert repr(result) == 'StateEstimationResult(status=FULLY_ESTIMATED)'
    component_results = result.component_results
    assert len(component_results) == 1
    component = component_results.iloc[0]
    assert component.status == 'ESTIMATED'
    assert component.iteration_count > 0
    assert component.reference_bus_ids in load_flow_buses.index
    assert component.objective_function_value == pytest.approx(0, abs=1e-6)

    # the measurements are exact, so the estimate is the state of the load flow
    estimated_buses = network.get_buses()[['v_mag', 'v_angle']]
    pd.testing.assert_series_equal(load_flow_buses.v_mag, estimated_buses.v_mag, atol=1e-4, rtol=0)
    angle_shift = estimated_buses.v_angle.iloc[0] - load_flow_buses.v_angle.iloc[0]
    pd.testing.assert_series_equal(load_flow_buses.v_angle + angle_shift, estimated_buses.v_angle, atol=1e-4, rtol=0)
    pd.testing.assert_frame_equal(load_flow_lines, network.get_lines()[['p1', 'q1', 'p2', 'q2']], atol=1e-3, rtol=0)


def test_bus_results(network):
    load_flow_buses = network.get_buses()
    bus_results = se.estimate(network).bus_results
    assert list(bus_results.columns) == ['voltage_level_id', 'v_mag', 'v_angle', 'p', 'q']
    assert set(bus_results.index) == set(load_flow_buses.index)
    assert bus_results.loc['VL2_0'].voltage_level_id == 'VL2'
    pd.testing.assert_series_equal(load_flow_buses.v_mag, bus_results.v_mag.loc[load_flow_buses.index],
                                   atol=1e-4, rtol=0, check_names=False)
    # the bus VL2_0 has a load and a generator
    load = network.get_loads(attributes=['p', 'q']).loc['B2-L']
    generator = network.get_generators(attributes=['p', 'q']).loc['B2-G']
    assert bus_results.loc['VL2_0'].p == pytest.approx(load.p + generator.p, abs=1e-3)
    assert bus_results.loc['VL2_0'].q == pytest.approx(load.q + generator.q, abs=1e-3)


def test_bus_results_do_not_need_the_write_to_the_network():
    n = create_measured_network(pp.network.create_four_substations_node_breaker_network)
    bus_results = se.estimate(n).bus_results
    assert set(bus_results.index) == set(n.get_buses().index)
    assert bus_results.v_mag.notna().all()


def test_measurement_results_of_exact_measurements(network):
    measurements = network.get_extensions('measurements').set_index('id')
    result = se.estimate(network)
    measurement_results = result.measurement_results
    assert list(measurement_results.columns) == ['measured_value', 'estimated_value', 'residual',
                                                 'normalized_residual', 'residual_above_threshold']
    assert set(measurement_results.index) <= set(measurements.index)
    assert len(measurement_results) > 0
    row = measurement_results.loc['L1-2-1_ACTIVE_POWER_1']
    assert row.measured_value == pytest.approx(measurements.loc['L1-2-1_ACTIVE_POWER_1'].value)
    assert row.estimated_value == pytest.approx(row.measured_value, abs=1e-3)
    assert row.residual == pytest.approx(0, abs=1e-3)
    assert not measurement_results.residual_above_threshold.any()


def test_quantity_accuracies(network):
    accuracies = se.estimate(network).quantity_accuracies
    assert accuracies.index.names == ['element_id', 'quantity', 'side']
    assert (accuracies.standard_deviation >= 0).all()
    # a voltage has no side
    assert accuracies.loc[('VL1_0', 'VOLTAGE', '')].standard_deviation > 0


def test_estimate_does_not_write_to_the_network_by_default(network):
    pp.loadflow.run_dc(network)
    buses_before = network.get_buses()[['v_mag', 'v_angle']]
    result = se.estimate(network)
    assert result.status == se.StateEstimationStatus.FULLY_ESTIMATED
    pd.testing.assert_frame_equal(buses_before, network.get_buses()[['v_mag', 'v_angle']])


def get_estimation_report(network: pp.network.Network, parameters: se.Parameters) -> str:
    report_node = rp.ReportNode()
    se.estimate(network, parameters, report_node=report_node)
    return str(report_node)


def test_estimate_with_report(network):
    assert len(get_estimation_report(network, se.Parameters())) > len(str(rp.ReportNode()))


def test_voltage_init_mode(network):
    # the network contains the state of the load flow, and this state is the solution of an estimation with exact measurements
    uniform = se.estimate(network, se.Parameters(voltage_init_mode=se.VoltageInitMode.UNIFORM_VALUES))
    previous = se.estimate(network, se.Parameters(voltage_init_mode=se.VoltageInitMode.PREVIOUS_VALUES))
    assert previous.component_results.iloc[0].iteration_count < uniform.component_results.iloc[0].iteration_count
    assert 'DC Values' in get_estimation_report(network, se.Parameters(voltage_init_mode=se.VoltageInitMode.DC_VALUES))


def test_zero_injection_mode(network):
    high_confidence = se.Parameters(zero_injection_mode=se.ZeroInjectionMode.HIGH_CONFIDENCE_MEASUREMENT)
    ignored = se.Parameters(zero_injection_mode=se.ZeroInjectionMode.IGNORED)
    # without the zero injections the estimate has fewer measurements, so it is less accurate
    assert (se.estimate(network, ignored).quantity_accuracies.standard_deviation
            > se.estimate(network, high_confidence).quantity_accuracies.standard_deviation).all()
    equality_constraint = se.Parameters(zero_injection_mode=se.ZeroInjectionMode.EQUALITY_CONSTRAINT)
    with pytest.raises(pp.PyPowsyblError, match='not supported'):
        se.estimate(network, equality_constraint)


def test_bus_injection_policy(network):
    # the bus VL2_0 has a load and a generator, and only the load gets a measurement
    load = network.get_loads().loc[['B2-L']]
    network.create_extensions('measurements', pd.DataFrame({'id': 'B2-L_ACTIVE_POWER',
                                                            'type': 'ACTIVE_POWER',
                                                            'value': load.p.to_numpy(),
                                                            'standard_deviation': 1.0,
                                                            'valid': True},
                                                           index=pd.Index(['B2-L'], name='element_id')))
    require_all = se.estimate(network, se.Parameters(bus_injection_policy=se.BusInjectionPolicy.REQUIRE_ALL_METERED))
    assert 'B2-L_ACTIVE_POWER' not in require_all.measurement_results.index
    sum_metered = se.estimate(network, se.Parameters(bus_injection_policy=se.BusInjectionPolicy.SUM_METERED))
    assert 'B2-L_ACTIVE_POWER' in sum_metered.measurement_results.index


def test_duplicate_measurement_policy(network):
    # the voltage of the bus VL1_0 is measured at side one of the lines L1-2-1 and L1-5-1
    measurements = network.get_extensions('measurements')
    measurements.loc[measurements.id == 'L1-2-1_VOLTAGE_1', 'value'] += 0.5
    network.create_extensions('measurements', measurements)
    ids = ['L1-2-1_VOLTAGE_1', 'L1-5-1_VOLTAGE_1']
    merged = se.estimate(network).measurement_results.loc[ids].measured_value
    assert merged.iloc[0] == merged.iloc[1]
    keep_all = se.Parameters(duplicate_measurement_policy=se.DuplicateMeasurementPolicy.KEEP_ALL)
    kept = se.estimate(network, keep_all).measurement_results.loc[ids].measured_value
    assert kept.iloc[0] - kept.iloc[1] == pytest.approx(0.5)
    with pytest.raises(pp.PyPowsyblError, match='duplicate measurement policy is THROW'):
        se.estimate(network, se.Parameters(duplicate_measurement_policy=se.DuplicateMeasurementPolicy.THROW))


def test_component_mode():
    # two synchronous components in one connected component, which HVDC lines connect
    n = create_measured_network(pp.network.create_four_substations_node_breaker_network)
    main_connected = se.estimate(n, se.Parameters(component_mode=se.ComponentMode.MAIN_CONNECTED))
    assert list(main_connected.component_results.status) == ['ESTIMATED', 'ESTIMATED']
    assert list(main_connected.component_results.index) == [0, 1]
    main_synchronous = se.estimate(n, se.Parameters(component_mode=se.ComponentMode.MAIN_SYNCHRONOUS))
    assert list(main_synchronous.component_results.status) == ['ESTIMATED']


def test_component_mode_all(network):
    # without these two lines the bus VL14_0 is a connected component of its own
    network.update_lines(id=['L13-14-1', 'L9-14-1'], connected1=[False, False], connected2=[False, False])
    main_connected = se.estimate(network, se.Parameters(component_mode=se.ComponentMode.MAIN_CONNECTED))
    assert len(main_connected.component_results) == 1
    all_components = se.estimate(network, se.Parameters(component_mode=se.ComponentMode.ALL))
    assert list(all_components.component_results.reference_bus_ids) == ['VL1_0', 'VL14_0']


def test_partially_estimated_status():
    # the measured lines are in one of the two synchronous components
    n = create_measured_network(pp.network.create_four_substations_node_breaker_network, ['LINE_S2S3', 'LINE_S3S4'])
    result = se.estimate(n)
    assert result.status == se.StateEstimationStatus.PARTIALLY_ESTIMATED
    assert list(result.component_results.status) == ['ESTIMATED', 'UNOBSERVABLE']


def test_relative_standard_deviation_floor(network):
    without_floor = se.estimate(network).quantity_accuracies.standard_deviation
    with_floor = se.estimate(network, se.Parameters(relative_standard_deviation_floor=0.1)).quantity_accuracies.standard_deviation
    assert (with_floor > without_floor).all()


def test_provider_parameters(network):
    result = se.estimate(network, se.Parameters(provider_parameters={'maxIterations': '1'}))
    assert result.status == se.StateEstimationStatus.FAILED
    assert result.component_results.iloc[0].status == 'DID_NOT_CONVERGE'


def test_wrong_measurement_is_flagged(network):
    measurements = network.get_extensions('measurements')
    measurements.loc[measurements.id == 'L1-2-1_ACTIVE_POWER_1', 'value'] += 50
    network.create_extensions('measurements', measurements)
    measurement_results = se.estimate(network).measurement_results
    assert measurement_results.loc['L1-2-1_ACTIVE_POWER_1'].residual_above_threshold
    assert measurement_results.normalized_residual.abs().idxmax() == 'L1-2-1_ACTIVE_POWER_1'
    assert not measurement_results.loc['L13-14-1_ACTIVE_POWER_1'].residual_above_threshold

    measurement_results = se.estimate(network, se.Parameters(residual_threshold=1000)).measurement_results
    assert not measurement_results.residual_above_threshold.any()


def test_observability_of_a_fully_measured_network(network):
    result = se.analyse_observability(network)
    assert result.status == se.ObservabilityStatus.COMPLETED
    assert repr(result) == 'ObservabilityResult(status=COMPLETED)'
    islands = result.islands
    assert set(islands.index) == set(network.get_buses().index)
    assert (islands.status == 'OBSERVABLE').all()
    assert islands.island_num.nunique() == 1
    elements = result.elements
    assert elements.loc['L1-2-1'].observable
    redundancies = result.redundancies
    assert redundancies.index.names == ['element_id', 'quantity', 'side']
    assert set(redundancies.redundancy) <= {'REDUNDANT', 'CRITICAL', 'UNKNOWN'}
    assert redundancies.loc[('L1-2-1', 'ACTIVE_POWER', 'ONE')].redundancy == 'REDUNDANT'
    # a voltage has no side
    assert redundancies.loc[('B1-G', 'VOLTAGE', '')].redundancy == 'REDUNDANT'


def test_only_measurement_of_a_line_is_critical():
    n = pp.network.create_ieee14()
    pp.loadflow.run_ac(n)
    line = n.get_lines().loc['L1-2-1']
    measurements = pd.DataFrame({'id': ['P', 'Q', 'V'],
                                 'type': ['ACTIVE_POWER', 'REACTIVE_POWER', 'VOLTAGE'],
                                 'side': 'ONE',
                                 'value': [line.p1, line.q1, n.get_buses().v_mag['VL1_0']],
                                 'standard_deviation': 1.0,
                                 'valid': True},
                                index=pd.Index(['L1-2-1'] * 3, name='element_id'))
    n.create_extensions('measurements', measurements)
    redundancies = se.analyse_observability(n).redundancies
    assert redundancies.loc[('L1-2-1', 'ACTIVE_POWER', 'ONE')].redundancy == 'CRITICAL'


def test_observability_with_all_arguments(network):
    report_node = rp.ReportNode()
    result = se.analyse_observability(network, se.Parameters(), 'OpenStateEstimation', report_node)
    assert result.status == se.ObservabilityStatus.COMPLETED
    assert result.status_text == ''
    assert len(str(report_node)) > len(str(rp.ReportNode()))


def test_network_without_measurements():
    n = pp.network.create_ieee14()
    result = se.estimate(n)
    assert result.status == se.StateEstimationStatus.FAILED
    assert result.component_results.iloc[0].status == 'UNOBSERVABLE'
    assert result.measurement_results.empty
    assert result.quantity_accuracies.empty
    observability = se.analyse_observability(n)
    assert (observability.islands.status == 'NON_OBSERVABLE').all()
    assert not observability.elements.observable.any()
    assert observability.redundancies.empty


@pytest.fixture
def partly_measured_network() -> pp.network.Network:
    """
    The IEEE 14 bus network after a load flow, with measurements on the lines L1-2-1 and L1-5-1 only.
    These two lines connect the buses 1, 2 and 5.
    """
    return create_measured_network(branch_ids=['L1-2-1', 'L1-5-1'])


def test_observability_of_a_partly_measured_network(partly_measured_network):
    result = se.analyse_observability(partly_measured_network)
    assert result.status == se.ObservabilityStatus.COMPLETED
    islands = result.islands
    observable_buses = set(islands[islands.status == 'OBSERVABLE'].index)
    assert observable_buses == {'VL1_0', 'VL2_0', 'VL5_0'}
    assert not result.elements.loc['L13-14-1'].observable


def test_estimate_of_a_partly_measured_network(partly_measured_network):
    parameters = se.Parameters()
    result = se.estimate(partly_measured_network, parameters)
    # the component has the status of its observable island with the most buses
    assert result.status == se.StateEstimationStatus.FULLY_ESTIMATED
    assert result.component_results.iloc[0].status == 'ESTIMATED'
    assert result.component_results.iloc[0].status_text != ''
    assert set(result.bus_results.index) == {'VL1_0', 'VL2_0', 'VL5_0'}

    parameters.unobservable_policy = se.UnobservablePolicy.SKIP_COMPONENT
    result = se.estimate(partly_measured_network, parameters)
    assert result.status == se.StateEstimationStatus.FAILED
    assert result.component_results.iloc[0].status == 'UNOBSERVABLE'

    parameters.unobservable_policy = se.UnobservablePolicy.THROW
    with pytest.raises(pp.PyPowsyblError, match='not fully observable'):
        se.estimate(partly_measured_network, parameters)


def test_reference_buses_of_several_observable_islands():
    # the lines L1-2-1 and L1-5-1 give one observable island, and the line L9-10-1 gives another
    n = create_measured_network(branch_ids=['L1-2-1', 'L1-5-1', 'L9-10-1'])
    component = se.estimate(n).component_results.iloc[0]
    assert component.status == 'ESTIMATED'
    assert component.reference_bus_ids.split(',') == ['VL1_0', 'VL9_0']


def test_unknown_provider(network):
    with pytest.raises(pp.PyPowsyblError, match="No state estimation provider for name 'unknown'"):
        se.estimate(network, provider='unknown')
