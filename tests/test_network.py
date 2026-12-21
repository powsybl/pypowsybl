#
# Copyright (c) 2020-2022, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
#
import copy
import datetime
import io
import math
import os
import pathlib
import re
import tempfile
import threading
import unittest
import warnings
import zipfile
from os.path import exists

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
import pytest
from numpy import nan

import pypowsybl as pp
import pypowsybl.report as rp
import util
from pypowsybl import PyPowsyblError
from pypowsybl.network import ValidationLevel, SldParameters, ThreeWindingsTransformerFeederInfoMode, NadLayoutType, NadParameters, LayoutParameters, \
    EdgeInfoType, NadProfile, SldProfile, EdgeInfoParameters

TEST_DIR = pathlib.Path(__file__).parent
DATA_DIR = TEST_DIR.parent / 'data'


def test_create_empty_network():
    n = pp.network.create_empty("test")
    assert n is not None


def test_load_network_from_string():
    file_content = """
##C 2007.05.01
##N
##ZBE
BBE1AA1               0 2 400.00 3000.00 0.00000 -1500.0 0.00000 0.00000 -9000.0 9000.00 -9000.0                               F
    """
    n = pp.network.load_from_string('simple-eu.uct', file_content)
    assert 1 == len(n.get_substations())


def test_load_cgmes_zipped():
    with open(DATA_DIR.joinpath('CGMES_Full.zip'), "rb") as fh:
        n = pp.network.load_from_binary_buffer(io.BytesIO(fh.read()))
        assert 3 == len(n.get_substations())


def test_load_cgmes_two_zip():
    with open(DATA_DIR.joinpath('CGMES_Partial.zip'), "rb") as cgmesPartial:
        with open(DATA_DIR.joinpath('Boundary.zip'), "rb") as boundary:
            n = pp.network.load_from_binary_buffers([io.BytesIO(cgmesPartial.read()), io.BytesIO(boundary.read())])
    assert 3 == len(n.get_substations())


def test_update_network_cgmes():
    network = pp.network.load(DATA_DIR.joinpath('load_EQ.xml'))
    assert math.isnan(network.get_loads()["p0"]["EnergyConsumer"])
    network.update_from_file(DATA_DIR.joinpath('load_SSH.xml'))
    assert 10.0 == network.get_loads()["p0"]["EnergyConsumer"]


def test_update_network_from_binary_buffers():
    network = pp.network.load(DATA_DIR.joinpath("load_EQ.xml"))
    assert math.isnan(network.get_loads()["p0"]["EnergyConsumer"])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("load_SSH.xml", DATA_DIR.joinpath("load_SSH.xml").read_bytes())
    buffer.seek(0)
    network.update_from_binary_buffer(buffer)
    assert 10.0 == network.get_loads()["p0"]["EnergyConsumer"]


def _load_ssh_with_later_scenario_time() -> bytes:
    original = b'<md:Model.scenarioTime>2024-02-21T11:00:00Z<'
    ssh = DATA_DIR.joinpath('load_SSH.xml').read_bytes()
    assert original in ssh
    return ssh.replace(original, b'<md:Model.scenarioTime>2024-02-21T15:30:00Z<')


def _assert_times_of_load_eq(network):
    assert datetime.datetime(2024, 2, 21, 11, 0, tzinfo=datetime.timezone.utc) == network.case_date
    assert datetime.timedelta(0) == network.forecast_distance


def _assert_times_of_later_ssh(network):
    assert datetime.datetime(2024, 2, 21, 15, 30, tzinfo=datetime.timezone.utc) == network.case_date
    assert datetime.timedelta(hours=4, minutes=30) == network.forecast_distance


def test_update_network_from_file_refreshes_case_date_and_forecast_distance(tmp_path):
    network = pp.network.load(DATA_DIR.joinpath('load_EQ.xml'))
    _assert_times_of_load_eq(network)
    ssh_file = tmp_path / 'load_SSH.xml'
    ssh_file.write_bytes(_load_ssh_with_later_scenario_time())
    network.update_from_file(ssh_file)
    _assert_times_of_later_ssh(network)


def test_update_network_from_binary_buffer_refreshes_case_date_and_forecast_distance():
    network = pp.network.load(DATA_DIR.joinpath('load_EQ.xml'))
    _assert_times_of_load_eq(network)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as zf:
        zf.writestr('load_SSH.xml', _load_ssh_with_later_scenario_time())
    buffer.seek(0)
    network.update_from_binary_buffer(buffer)
    _assert_times_of_later_ssh(network)


def test_load_post_processor():
    assert ['geoJsonImporter', 'loadflowResultsCompletion', 'replaceIdsByNames', 'replaceTieLinesByLines'] == pp.network.get_import_post_processors()
    pp.network.load(DATA_DIR.joinpath('CGMES_Full.zip'), post_processors=['replaceTieLinesByLines'])


def test_save_cgmes_zip():
    n = pp.network.create_eurostag_tutorial_example1_network()
    buffer = n.save_to_binary_buffer(format='CGMES')
    with zipfile.ZipFile(buffer, 'r') as zip_file:
        assert ['file_EQ.xml', 'file_TP.xml', 'file_SV.xml', 'file_SSH.xml'] == zip_file.namelist()


def test_load_zipped_xiidm():
    with open(DATA_DIR.joinpath('battery_xiidm.zip'), "rb") as fh:
        n = pp.network.load_from_binary_buffer(io.BytesIO(fh.read()))
        assert 2 == len(n.get_substations())


def test_save_to_string():
    bat_path = TEST_DIR.joinpath('battery.xiidm')
    xml = bat_path.read_text()
    n = pp.network.load(str(bat_path))
    assert xml == n.save_to_string()


def test_save_ampl():
    n = pp.network.create_eurostag_tutorial_example1_network()
    with tempfile.TemporaryDirectory() as tmp_dir_name:
        tmp_dir_path = pathlib.Path(tmp_dir_name)
        ampl_base_file = tmp_dir_path.joinpath('ampl')
        n.save(ampl_base_file, format='AMPL')
        file_names = os.listdir(tmp_dir_path)
        file_names_expected = ['ampl_network_vsc_converter_stations.txt', 'ampl_network_branches.txt',
                               'ampl_network_rtc.txt', 'ampl_network_generators.txt',
                               'ampl_network_substations.txt', 'ampl_network_tct.txt', 'ampl_network_loads.txt',
                               'ampl_network_lcc_converter_stations.txt', 'ampl_network_static_var_compensators.txt',
                               'ampl_network_hvdc.txt', 'ampl_network_limits.txt', 'ampl_network_shunts.txt',
                               'ampl_network_batteries.txt', 'ampl_network_ptc.txt', 'ampl_network_buses.txt',
                               'ampl_headers.txt']
        assert len(file_names) == len(file_names_expected)
        for file_name in file_names:
            assert file_name in file_names_expected


def test_save_import_iidm():
    n = pp.network.create_eurostag_tutorial_example1_network()
    with tempfile.TemporaryDirectory() as tmp_dir_name:
        tmp_dir_path = pathlib.Path(tmp_dir_name)
        iidm_file = tmp_dir_path.joinpath('test.xiidm')
        n.save(iidm_file, format='XIIDM')
        file_names = os.listdir(tmp_dir_path)
        assert 1 == len(file_names)
        assert 'test.xiidm' in file_names
        n2 = pp.network.load(iidm_file)
        assert n2.save_to_string() == n.save_to_string()
        assert isinstance(n2, pp.network.Network)


def test_save_matpower():
    n = pp.network.create_eurostag_tutorial_example1_network()
    with tempfile.TemporaryDirectory() as tmp_dir_name:
        tmp_dir_path = pathlib.Path(tmp_dir_name)
        mat_file = tmp_dir_path.joinpath('test.mat')
        n.save(mat_file, format='MATPOWER')
        file_names = os.listdir(tmp_dir_path)
        assert 1 == len(file_names)
        assert 'test.mat' in file_names
        n2 = pp.network.load(mat_file)
        assert isinstance(n2, pp.network.Network)
        # assert n2.save_to_string() == n.save_to_string() # problem import/export matpower


def test_save_ucte():
    ucte_local_path = TEST_DIR.joinpath('test.uct')
    n = pp.network.load(str(ucte_local_path))
    with tempfile.TemporaryDirectory() as tmp_dir_name:
        tmp_dir_path = pathlib.Path(tmp_dir_name)
        ucte_temporary_path = tmp_dir_path.joinpath('test.uct')
        n.save(ucte_temporary_path, format='UCTE')
        file_names = os.listdir(tmp_dir_path)
        assert 1 == len(file_names)
        assert 'test.uct' in file_names
        with open(ucte_temporary_path, 'r') as test_file:
            with open(ucte_local_path, 'r') as expected_file:
                # remove header with specific date
                test_file_str = test_file.read()[0] + test_file.read()[3:]
                expected_file_str = expected_file.read()[0] + expected_file.read()[3:]
                assert test_file_str == expected_file_str


def test_get_import_format():
    formats = pp.network.get_import_formats()
    assert ['BIIDM', 'CGMES', 'IEEE-CDF', 'JIIDM', 'MATPOWER', 'POWER-FACTORY', 'PSS/E', 'UCTE', 'XIIDM'] == formats


def test_get_import_supported_extensions():
    extensions = pp.network.get_import_supported_extensions()
    assert ['RAW', 'RAWX', 'UCT', 'biidm', 'bin', 'dgs', 'iidm', 'jiidm', 'json', 'mat', 'raw', 'rawx', 'txt', 'uct', 'xiidm', 'xml'] == extensions


def test_get_import_parameters():
    parameters = pp.network.get_import_parameters('PSS/E')
    assert 2 == len(parameters)
    assert ['psse.import.ignore-base-voltage', 'psse.import.ignore-node-breaker-topology'] == parameters.index.tolist()
    assert 'Ignore base voltage specified in the file' == parameters['description']['psse.import.ignore-base-voltage']
    assert 'BOOLEAN' == parameters['type']['psse.import.ignore-base-voltage']
    assert 'false' == parameters['default']['psse.import.ignore-base-voltage']
    parameters = pp.network.get_import_parameters('CGMES')
    assert '[mRID, rdfID]' == parameters['possible_values']['iidm.import.cgmes.source-for-iidm-id']


def test_get_export_parameters():
    parameters = pp.network.get_export_parameters('CGMES')
    assert 22 == len(parameters)
    name = 'iidm.export.cgmes.cim-version'
    assert name == parameters.index.tolist()[1]
    assert 'CIM version to export' == parameters['description'][name]
    assert 'STRING' == parameters['type'][name]
    assert '' == parameters['default'][name]
    assert '[EQ, TP, SSH, SV]' == parameters['possible_values']['iidm.export.cgmes.profiles']


def test_get_export_format():
    formats = set(pp.network.get_export_formats())
    assert {'AMPL', 'BIIDM', 'CGMES', 'JIIDM', 'MATPOWER', 'PSS/E', 'UCTE', 'XIIDM'} == formats


def test_load_network():
    n = pp.network.load(str(TEST_DIR.joinpath('empty-network.xml')))
    assert n is not None


def test_load_power_factory_network():
    n = pp.network.load(str(DATA_DIR.joinpath('ieee14.dgs')))
    assert n is not None


def test_connect_disconnect():
    n = pp.network.create_ieee14()
    assert n.disconnect('L1-2-1')
    assert n.connect('L1-2-1')

def test_connect_disconnect_with_modes():
    n = pp.network.create_four_substations_node_breaker_network()
    n.update_switches(id="S2VL1_BBS_LINES2S3_DISCONNECTOR", open=True)

    assert n.disconnect("LINE_S2S3")
    assert not n.connect("LINE_S2S3")
    assert n.connect("LINE_S2S3", operate_disconnectors=True)

    n.update_switches(id="S2VL1_LINES2S3_BREAKER", fictitious=True)
    assert not n.disconnect("LINE_S2S3")
    assert n.disconnect("LINE_S2S3", operate_fictitious=True)
    assert n.connect("LINE_S2S3", operate_fictitious=True)

def test_network_attributes():
    n = pp.network.create_eurostag_tutorial_example1_network()
    assert 'sim1' == n.id
    assert datetime.datetime(2018, 1, 1, 10, 0, tzinfo=datetime.timezone.utc) == n.case_date
    assert 'sim1' == n.name
    assert datetime.timedelta(0) == n.forecast_distance
    assert 'test' == n.source_format


def test_network_attributes_setters():
    n = pp.network.create_eurostag_tutorial_example1_network()
    n.name = 'new_name'
    assert 'new_name' == n.name

    new_date = datetime.datetime(2021, 9, 29, 17, 45, 0, tzinfo=datetime.timezone.utc)
    n.case_date = new_date
    assert new_date == n.case_date

    # Non-UTC timezone should be converted to UTC (fixed offset, not DST-dependent)
    date_utc_plus2 = datetime.datetime(2026, 4, 29, 19, 46, 0,
                                       tzinfo=datetime.timezone(datetime.timedelta(hours=2)))
    n.case_date = date_utc_plus2
    assert datetime.datetime(2026, 4, 29, 17, 46, 0, tzinfo=datetime.timezone.utc) == n.case_date

    # Save and reload to verify the date was propagated to the underlying Java layer
    buf = n.save_to_binary_buffer('BIIDM', {})
    n2 = pp.network.load_from_binary_buffers([buf], {})
    assert datetime.datetime(2026, 4, 29, 17, 46, 0, tzinfo=datetime.timezone.utc) == n2.case_date


def test_network_representation():
    n = pp.network.create_eurostag_tutorial_example1_network()
    expected = 'Network(id=sim1, name=sim1, case_date=2018-01-01 10:00:00+00:00, ' + \
               'forecast_distance=0:00:00, source_format=test)'
    assert str(n) == expected
    assert repr(n) == expected


def test_get_network_element_ids():
    n = pp.network.create_eurostag_tutorial_example1_network()
    assert ['NGEN_NHV1', 'NHV2_NLOAD'] == n.get_elements_ids(pp.network.ElementType.TWO_WINDINGS_TRANSFORMER)
    assert ['NGEN_NHV1'] == n.get_elements_ids(element_type=pp.network.ElementType.TWO_WINDINGS_TRANSFORMER,
                                               nominal_voltages={24})
    assert ['NGEN_NHV1', 'NHV2_NLOAD'] == n.get_elements_ids(
        element_type=pp.network.ElementType.TWO_WINDINGS_TRANSFORMER,
        nominal_voltages={24, 150})
    assert ['LOAD'] == n.get_elements_ids(element_type=pp.network.ElementType.LOAD, nominal_voltages={150})
    assert ['LOAD'] == n.get_elements_ids(element_type=pp.network.ElementType.LOAD, nominal_voltages={150},
                                          countries={'BE'})
    assert [] == n.get_elements_ids(element_type=pp.network.ElementType.LOAD, nominal_voltages={150}, countries={'FR'})
    assert ['NGEN_NHV1'] == n.get_elements_ids(element_type=pp.network.ElementType.TWO_WINDINGS_TRANSFORMER,
                                               nominal_voltages={24}, countries={'FR'})
    assert [] == n.get_elements_ids(element_type=pp.network.ElementType.TWO_WINDINGS_TRANSFORMER, nominal_voltages={24},
                                    countries={'BE'})


def test_buses():
    n = pp.network.create_eurostag_tutorial_example1_network()
    buses = n.get_buses()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['VLGEN_0', 'VLHV1_0', 'VLHV2_0', 'VLLOAD_0']),
                            columns=['name', 'v_mag', 'v_angle', 'connected_component', 'synchronous_component',
                                     'voltage_level_id'],
                            data=[['', nan, nan, 0, 0, 'VLGEN'],
                                  ['', 380, nan, 0, 0, 'VLHV1'],
                                  ['', 380, nan, 0, 0, 'VLHV2'],
                                  ['', nan, nan, 0, 0, 'VLLOAD']])
    pd.testing.assert_frame_equal(expected, buses, check_dtype=False)

    n.update_buses(pd.DataFrame(index=['VLGEN_0'], columns=['v_mag', 'v_angle'], data=[[400, 0]]))
    buses = n.get_buses()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['VLGEN_0', 'VLHV1_0', 'VLHV2_0', 'VLLOAD_0']),
                            columns=['name', 'v_mag', 'v_angle', 'connected_component', 'synchronous_component',
                                     'voltage_level_id'],
                            data=[['', 400, 0, 0, 0, 'VLGEN'],
                                  ['', 380, nan, 0, 0, 'VLHV1'],
                                  ['', 380, nan, 0, 0, 'VLHV2'],
                                  ['', nan, nan, 0, 0, 'VLLOAD']])
    pd.testing.assert_frame_equal(expected, buses, check_dtype=False)


def test_bus_fictitious_injection():
    n = pp.network.create_eurostag_tutorial_example1_network()
    buses = n.get_buses(all_attributes=True)
    assert 'fictitious_p0' in buses.columns
    assert 'fictitious_q0' in buses.columns
    assert 0 == buses['fictitious_p0']['VLGEN_0']
    assert 0 == buses['fictitious_q0']['VLGEN_0']

    n.update_buses(pd.DataFrame(index=['VLGEN_0'], columns=['fictitious_p0', 'fictitious_q0'], data=[[10.0, 20.0]]))
    buses = n.get_buses(all_attributes=True)
    assert 10.0 == buses['fictitious_p0']['VLGEN_0']
    assert 20.0 == buses['fictitious_q0']['VLGEN_0']


def test_bus_breaker_view_fictitious_injection():
    n = pp.network.create_eurostag_tutorial_example1_network()
    buses = n.get_bus_breaker_view_buses(all_attributes=True)
    assert 'fictitious_p0' in buses.columns
    assert 'fictitious_q0' in buses.columns
    assert 0 == buses['fictitious_p0']['NGEN']
    assert 0 == buses['fictitious_q0']['NGEN']


def test_bus_fictitious_injection_node_breaker():
    n = pp.network.create_four_substations_node_breaker_network()
    # both bus views expose the fictitious injection columns for a node/breaker network
    buses = n.get_buses(all_attributes=True)
    assert 'fictitious_p0' in buses.columns
    assert 'fictitious_q0' in buses.columns
    bus_breaker_buses = n.get_bus_breaker_view_buses(all_attributes=True)
    assert 'fictitious_p0' in bus_breaker_buses.columns
    assert 'fictitious_q0' in bus_breaker_buses.columns

    # updating through the bus view round-trips: the value is aggregated over the calculated bus nodes
    bus_id = buses.index[0]
    n.update_buses(pd.DataFrame(index=[bus_id], columns=['fictitious_p0', 'fictitious_q0'], data=[[10.0, 20.0]]))
    buses = n.get_buses(all_attributes=True)
    assert 10.0 == buses['fictitious_p0'][bus_id]
    assert 20.0 == buses['fictitious_q0'][bus_id]


def test_loads_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_network()
    loads = n.get_loads(all_attributes=True)
    assert 600 == loads['p0']['LOAD']
    assert 200 == loads['q0']['LOAD']
    assert 'UNDEFINED' == loads['type']['LOAD']
    assert not loads['fictitious']['LOAD']
    df2 = pd.DataFrame(data=[[500, 300]], columns=['p0', 'q0'], index=['LOAD'])
    n.update_loads(df2)
    df3 = n.get_loads()
    assert 300 == df3['q0']['LOAD']
    assert 500 == df3['p0']['LOAD']
    n = pp.network.create_four_substations_node_breaker_network()
    loads = n.get_loads(attributes=['bus_breaker_bus_id', 'node'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['LD1', 'LD2', 'LD3', 'LD4', 'LD5', 'LD6']),
        columns=['bus_breaker_bus_id', 'node'],
        data=[['S1VL1_2', 2], ['S1VL2_13', 13], ['S1VL2_15', 15], ['S1VL2_17', 17], ['S3VL1_4', 4], ['S4VL1_2', 2]])
    pd.testing.assert_frame_equal(expected, loads, check_dtype=False, atol=1e-2)


def test_grounds():
    n = pp.network.create_eurostag_tutorial_example1_network()
    grounds = n.get_grounds(all_attributes=True)
    assert grounds.empty

    n.create_grounds(id='GROUND', voltage_level_id='VLHV1', bus_id='NHV1')
    expected = pd.DataFrame(index=pd.Series(name='id', data=['GROUND']),
                            columns=['name', 'voltage_level_id', 'bus_id', 'connected'],
                            data=[['', 'VLHV1', 'VLHV1_0', True]])
    pd.testing.assert_frame_equal(expected, n.get_grounds(), check_dtype=False, atol=1e-2)


def test_batteries_data_frame():
    n = pp.network.load(str(TEST_DIR.joinpath('battery.xiidm')))
    batteries = n.get_batteries(all_attributes=True)
    assert 200.0 == batteries['max_p']['BAT2']
    assert not batteries['fictitious']['BAT2']
    df2 = pd.DataFrame(data=[[101, 201]], columns=['target_p', 'target_q'], index=['BAT2'])
    n.update_batteries(df2)
    df3 = n.get_batteries()
    assert 101 == df3['target_p']['BAT2']
    assert 201 == df3['target_q']['BAT2']
    batteries = n.get_batteries(attributes=['bus_breaker_bus_id', 'node'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['BAT', 'BAT2']),
        columns=['bus_breaker_bus_id', 'node'],
        data=[['NBAT', -1], ['NBAT', -1]])
    pd.testing.assert_frame_equal(expected, batteries, check_dtype=False, atol=1e-2)



def test_deprecated_batteries():
    n = pp.network.load(str(TEST_DIR.joinpath('battery.xiidm')))
    with pytest.warns(DeprecationWarning, match='"target_q" of BATTERY is deprecated'):
        n.get_batteries(all_attributes=True)
    with pytest.warns(DeprecationWarning, match='"target_q" is deprecated'):
        n.update_batteries(id='BAT2', target_q=2)


def test_vsc_data_frame():
    n = pp.network.create_four_substations_node_breaker_network()
    stations = n.get_vsc_converter_stations(all_attributes=True)
    assert -550.0 == stations['min_q_at_p']['VSC1']
    assert 570.0 == stations['max_q_at_p']['VSC1']
    assert not stations['fictitious']['VSC1']
    assert 'S1VL2_5' == stations['bus_breaker_bus_id']['VSC1']
    stations = n.get_vsc_converter_stations()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['VSC1', 'VSC2']),
                            columns=['name', 'loss_factor', 'min_q', 'max_q', 'reactive_limits_kind', 'target_v',
                                     'target_q', 'voltage_regulator_on', 'local_target_v', 'local_target_q', 'regulating',
                                     'regulation_mode', 'regulation_value', 'regulated_element_id', 'p', 'q', 'i',
                                     'voltage_level_id', 'bus_id', 'connected', 'hvdc_line_id'],
                            data=[['VSC1', 1.1, nan, nan, 'CURVE', 400, 500, True, 400, 500, True, 'VOLTAGE', nan,
                                   'VSC1', 10.11, -512.081, 739.27, 'S1VL2', 'S1VL2_0', True, 'HVDC1'],
                                  ['VSC2', 1.1, -400, 500, 'MIN_MAX', 0, 120, False, 0, 120, False, '', nan,
                                   'VSC2', -9.89, -120, 170.032, 'S2VL1', 'S2VL1_0', True, 'HVDC1']])
    pd.testing.assert_frame_equal(expected, stations, check_dtype=False, atol=1e-2)

    stations2 = pd.DataFrame(data=[[400.0, 300.0, 'VSC2'], [2.0, 1.0, 'VSC1']],
                             columns=['local_target_q', 'regulation_value', 'regulated_element_id'], index=['VSC1', 'VSC2'])
    n.update_vsc_converter_stations(stations2)
    stations3 = pd.DataFrame(data=[[-350, 400]],
                             columns=['min_q', 'max_q'], index=['VSC2'])
    n.update_vsc_converter_stations(stations3)
    stations = n.get_vsc_converter_stations()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['VSC1', 'VSC2']),
                            columns=['name', 'loss_factor', 'min_q', 'max_q', 'reactive_limits_kind', 'target_v',
                                     'target_q', 'voltage_regulator_on', 'local_target_v', 'local_target_q', 'regulating',
                                     'regulation_mode', 'regulation_value', 'regulated_element_id', 'p', 'q', 'i',
                                     'voltage_level_id', 'bus_id', 'connected', 'hvdc_line_id'],
                            data=[['VSC1', 1.1, nan, nan, 'CURVE', 300, 400, True, 400, 400, True, 'VOLTAGE', 300,
                                   'VSC2', 10.11, -512.081, 739.27, 'S1VL2', 'S1VL2_0', True, 'HVDC1'],
                                  ['VSC2', 1.1, -350, 400, 'MIN_MAX', 0, 2, False, 0, 2, False, '', 1,
                                   'VSC1', -9.89, -120, 170.032, 'S2VL1', 'S2VL1_0', True, 'HVDC1']])
    pd.testing.assert_frame_equal(expected, stations, check_dtype=False, atol=1e-2)
    stations = n.get_vsc_converter_stations(attributes=['bus_breaker_bus_id', 'node'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['VSC1', 'VSC2']),
        columns=['bus_breaker_bus_id', 'node'],
        data=[['S1VL2_5', 5], ['S2VL1_4', 4]])
    pd.testing.assert_frame_equal(expected, stations, check_dtype=False, atol=1e-2)


def test_deprecated_vsc():
    deprecated_columns = ['target_v', 'target_q', 'voltage_regulator_on']
    n = pp.network.create_four_substations_node_breaker_network()
    with pytest.warns(DeprecationWarning) as record:
        n.get_vsc_converter_stations(all_attributes=True)
    assert len(record) == 3
    for i in range(len(record)):
        assert deprecated_columns[i] in record[i].message.args[0]
    with pytest.warns(DeprecationWarning) as record_update:
        n.update_vsc_converter_stations(id='VSC1', target_v=1, target_q=2, voltage_regulator_on=False)
    assert len(record_update) == 3
    for i in range(len(record_update)):
        assert deprecated_columns[i] in record_update[i].message.args[0]


def test_lcc_data_frame():
    n = pp.network.create_four_substations_node_breaker_network()
    stations = n.get_lcc_converter_stations(all_attributes=True)
    assert not stations['fictitious']['LCC1']
    assert 'S1VL2_21' == stations['bus_breaker_bus_id']['LCC1']
    assert 21 == stations['node']['LCC1']
    stations = n.get_lcc_converter_stations()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['LCC1', 'LCC2']),
                            columns=['name', 'power_factor', 'loss_factor', 'p', 'q', 'i', 'voltage_level_id',
                                     'bus_id', 'connected', 'hvdc_line_id'],
                            data=[['LCC1', 0.6, 1.1, 80.88, nan, nan, 'S1VL2', 'S1VL2_0', True, 'HVDC2'],
                                  ['LCC2', 0.6, 1.1, - 79.12, nan, nan, 'S3VL1', 'S3VL1_0', True, 'HVDC2']])
    pd.testing.assert_frame_equal(expected, stations, check_dtype=False)
    n.update_lcc_converter_stations(
        pd.DataFrame(index=['LCC1'],
                     columns=['power_factor', 'loss_factor', 'p', 'q', 'fictitious'],
                     data=[[0.7, 1.2, 82, 69, True]]))
    expected = pd.DataFrame(index=pd.Series(name='id',
                                            data=['LCC1', 'LCC2']),
                            columns=['name', 'power_factor', 'loss_factor', 'p', 'q', 'i', 'voltage_level_id',
                                     'bus_id', 'connected', 'hvdc_line_id'],
                            data=[['LCC1', 0.7, 1.2, 82, 69, 154.68, 'S1VL2', 'S1VL2_0', True, 'HVDC2'],
                                  ['LCC2', 0.6, 1.1, - 79.12, nan, nan, 'S3VL1', 'S3VL1_0', True, 'HVDC2']])
    pd.testing.assert_frame_equal(expected, n.get_lcc_converter_stations(), check_dtype=False, atol=1e-2)


def test_hvdc_data_frame():
    n = pp.network.create_four_substations_node_breaker_network()
    lines = n.get_hvdc_lines(all_attributes=True)
    assert 10 == lines['target_p']['HVDC1']
    assert not lines['fictitious']['HVDC1']
    lines2 = pd.DataFrame(data=[11], columns=['target_p'], index=['HVDC1'])
    n.update_hvdc_lines(lines2)
    lines = n.get_hvdc_lines()
    assert 11 == lines['target_p']['HVDC1']


def test_svc_data_frame():
    n = pp.network.create_four_substations_node_breaker_network()
    svcs = n.get_static_var_compensators(all_attributes=True)
    assert not svcs['fictitious']['SVC']
    assert 'S4VL1_4' == svcs['bus_breaker_bus_id']['SVC']
    assert 4 == svcs['node']['SVC']
    svcs = n.get_static_var_compensators()
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['SVC']),
        columns=['name', 'b_min', 'b_max', 'target_v', 'target_q', 'local_target_v', 'local_target_q',
                 'regulating', 'regulation_mode', 'regulation_value', 'slope',
                 'regulated_element_id', 'p', 'q', 'i', 'voltage_level_id', 'bus_id', 'connected'],
        data=[['', -0.05, 0.05, 400, nan, 400, nan, True, 'VOLTAGE', nan, nan, 'SVC', nan, -12.54, nan, 'S4VL1', 'S4VL1_0', True]])
    pd.testing.assert_frame_equal(expected, svcs, check_dtype=False, atol=1e-2)
    n.update_static_var_compensators(pd.DataFrame(
        index=pd.Series(name='id', data=['SVC']),
        columns=['b_min', 'b_max', 'local_target_v', 'local_target_q', 'regulation_value',
                 'slope', 'regulation_mode', 'p', 'q', 'regulated_element_id'],
        data=[[-0.06, 0.06, 398, 100, 150, 10, 'REACTIVE_POWER', -12, -13, 'VSC1']]))

    svcs = n.get_static_var_compensators()
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['SVC']),
        columns=['name', 'b_min', 'b_max', 'target_v', 'target_q', 'local_target_v', 'local_target_q',
                 'regulating', 'regulation_mode', 'regulation_value', 'slope',
                 'regulated_element_id', 'p', 'q', 'i', 'voltage_level_id', 'bus_id', 'connected'],
        data=[['', -0.06, 0.06, 398, 150, 398, 100, True, 'REACTIVE_POWER', 150, 10, 'VSC1', -12, -13, 25.54, 'S4VL1', 'S4VL1_0', True]])
    pd.testing.assert_frame_equal(expected, svcs, check_dtype=False, atol=1e-2)
    svcs = n.get_static_var_compensators(attributes=['bus_breaker_bus_id', 'node'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['SVC']),
        columns=['bus_breaker_bus_id', 'node'],
        data=[['S4VL1_4', 4]])
    pd.testing.assert_frame_equal(expected, svcs,
                                  check_dtype=False, atol=1e-2)


def test_deprecated_svc():
    deprecated_columns = ['target_v', 'target_q']
    n = pp.network.create_four_substations_node_breaker_network()
    with pytest.warns(DeprecationWarning) as record:
        n.get_static_var_compensators(all_attributes=True)
    assert len(record) == 2
    for i in range(len(record)):
        assert deprecated_columns[i] in record[i].message.args[0]
    with pytest.warns(DeprecationWarning) as record_update:
        n.update_static_var_compensators(id='SVC', target_v=1, target_q=2)
    assert len(record_update) == 2
    for i in range(len(record_update)):
        assert deprecated_columns[i] in record_update[i].message.args[0]


def test_generators_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_network()
    generators = n.get_generators(all_attributes=True)
    assert 'OTHER' == generators['energy_source']['GEN']
    assert 607 == generators['target_p']['GEN']
    assert not generators['fictitious']['GEN']
    assert 'NGEN' == generators['bus_breaker_bus_id']['GEN']
    assert -1 == generators['node']['GEN']
    assert -9999.99 == generators['min_q_at_p']['GEN']
    assert 9999.99 == generators['max_q_at_p']['GEN']
    assert -9999.99 == generators['min_q_at_target_p']['GEN']
    assert 9999.99 == generators['max_q_at_target_p']['GEN']
    n.update_generators(id='GEN', rated_s=100)
    generators = n.get_generators(all_attributes=True)
    assert 100 == generators['rated_s']['GEN']
    n = pp.network.create_four_substations_node_breaker_network()
    generators = n.get_generators(attributes=['bus_breaker_bus_id', 'node'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['GH1', 'GH2', 'GH3', 'GTH1', 'GTH2']),
        columns=['bus_breaker_bus_id', 'node'],
        data=[['S1VL2_7', 7], ['S1VL2_9', 9], ['S1VL2_11', 11], ['S2VL1_2', 2], ['S3VL1_6', 6]])
    pd.testing.assert_frame_equal(expected, generators, check_dtype=False, atol=1e-2)


def test_generator_deprecated_regulation():
    n = pp.network.create_eurostag_tutorial_example1_network()
    with pytest.warns(DeprecationWarning) as record:
        n.get_generators(all_attributes=True)
    deprecated_columns = ['target_v', 'equivalent_local_target_v', 'target_q', 'voltage_regulator_on']
    assert len(record) == 4
    for i in range(len(record)):
        assert deprecated_columns[i] in record[i].message.args[0]


def test_generator_maxq_minq_reactive_limits():
    n = pp.network.create_four_substations_node_breaker_network()
    gen1_id = 'GH1'
    n.update_generators(id=gen1_id, p=50, target_p=80)
    generators = n.get_generators(attributes=['reactive_limits_kind',
                                              'min_q', 'max_q',
                                              'min_q_at_p', 'max_q_at_p',
                                              'min_q_at_target_p', 'max_q_at_target_p'])
    gen1 = generators.loc[gen1_id]
    assert 'CURVE' == gen1['reactive_limits_kind']
    assert np.isnan(gen1['min_q'])
    assert np.isnan(gen1['max_q'])
    assert -769.3, gen1['min_q_at_p']
    assert 860, gen1['max_q_at_p']
    assert -845.5, gen1['min_q_at_target_p']
    assert 929.0, gen1['max_q_at_target_p']
    n = pp.network.create_ieee118()
    gen2_id = 'B1-G'
    gen2 = n.get_generators().loc[gen2_id]
    assert 'MIN_MAX' == gen2['reactive_limits_kind']
    assert -5 == gen2['min_q']
    assert 15 == gen2['max_q']


def test_vsc_maxq_minq_reactive_limits():
    n = pp.network.create_four_substations_node_breaker_network()
    vsc1_id = 'VSC1'
    n.update_vsc_converter_stations(id=vsc1_id, p=50)
    vsc = n.get_vsc_converter_stations(attributes=['min_q_at_p', 'max_q_at_p'])
    vsc1 = vsc.loc[vsc1_id]
    pd.testing.assert_series_equal(pd.Series({'min_q_at_p': -550.0, 'max_q_at_p': 570.0}, name='VSC1'), vsc1)


def test_generator_disconnected_bus_breaker_id():
    n = pp.network.create_eurostag_tutorial_example1_network()
    gen1_id = 'GEN'
    generators = n.get_generators(attributes=['bus_id', 'bus_breaker_bus_id', 'connected'])
    gen1 = generators.loc[gen1_id]
    assert 'VLGEN_0' == gen1['bus_id']
    assert 'NGEN' == gen1['bus_breaker_bus_id']
    assert gen1['connected']

    n.disconnect(gen1_id)
    generators = n.get_generators(attributes=['bus_id', 'bus_breaker_bus_id', 'connected'])
    gen1 = generators.loc[gen1_id]
    assert '' == gen1['bus_id']
    assert 'NGEN' == gen1['bus_breaker_bus_id']
    assert not gen1['connected']


def test_ratio_tap_changer_steps_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_network()
    steps = n.get_ratio_tap_changer_steps()
    assert 0.8505666905244191 == steps.loc['NHV2_NLOAD']['rho'][0]
    assert 0.8505666905244191 == steps.loc[('NHV2_NLOAD', 0), 'rho']
    pd.testing.assert_series_equal(steps.loc[('NHV2_NLOAD', 0)],
                                   pd.Series(data={'side': '', 'rho': 0.850567, 'r': 0, 'x': 0, 'g': 0, 'b': 0},
                                             name=('NHV2_NLOAD', 0)), check_dtype=False)
    pd.testing.assert_series_equal(steps.loc[('NHV2_NLOAD', 1)],
                                   pd.Series(data={'side': '', 'rho': 1.00067, 'r': 0, 'x': 0, 'g': 0, 'b': 0},
                                             name=('NHV2_NLOAD', 1)), check_dtype=False)
    pd.testing.assert_series_equal(steps.loc[('NHV2_NLOAD', 2)],
                                   pd.Series(data={'side': '', 'rho': 1.15077, 'r': 0, 'x': 0, 'g': 0, 'b': 0},
                                             name=('NHV2_NLOAD', 2)), check_dtype=False)
    n.update_ratio_tap_changer_steps(pd.DataFrame(
        index=pd.MultiIndex.from_tuples([('NHV2_NLOAD', 0), ('NHV2_NLOAD', 1)],
                                        names=['id', 'position']), columns=['rho', 'r', 'x', 'g', 'b'],
        data=[[1, 1, 1, 1, 1],
              [1, 1, 1, 1, 1]]))
    steps = n.get_ratio_tap_changer_steps()
    pd.testing.assert_series_equal(steps.loc[('NHV2_NLOAD', 0)],
                                   pd.Series(data={'side': '', 'rho': 1, 'r': 1, 'x': 1, 'g': 1, 'b': 1},
                                             name=('NHV2_NLOAD', 0)), check_dtype=False)
    pd.testing.assert_series_equal(steps.loc[('NHV2_NLOAD', 1)],
                                   pd.Series(data={'side': '', 'rho': 1, 'r': 1, 'x': 1, 'g': 1, 'b': 1},
                                             name=('NHV2_NLOAD', 1)), check_dtype=False)
    pd.testing.assert_series_equal(steps.loc[('NHV2_NLOAD', 2)],
                                   pd.Series(data={'side': '', 'rho': 1.15077, 'r': 0, 'x': 0, 'g': 0, 'b': 0},
                                             name=('NHV2_NLOAD', 2)), check_dtype=False)
    n.update_ratio_tap_changer_steps(id='NHV2_NLOAD', position=0, rho=2, r=3, x=4, g=5, b=6)
    steps = n.get_ratio_tap_changer_steps()
    pd.testing.assert_series_equal(steps.loc[('NHV2_NLOAD', 0)],
                                   pd.Series(data={'side': '', 'rho': 2, 'r': 3, 'x': 4, 'g': 5, 'b': 6},
                                             name=('NHV2_NLOAD', 0)), check_dtype=False)
    pd.testing.assert_series_equal(steps.loc[('NHV2_NLOAD', 1)],
                                   pd.Series(data={'side': '', 'rho': 1, 'r': 1, 'x': 1, 'g': 1, 'b': 1},
                                             name=('NHV2_NLOAD', 1)), check_dtype=False)
    pd.testing.assert_series_equal(steps.loc[('NHV2_NLOAD', 2)],
                                   pd.Series(data={'side': '', 'rho': 1.15077, 'r': 0, 'x': 0, 'g': 0, 'b': 0},
                                             name=('NHV2_NLOAD', 2)), check_dtype=False)


def test_phase_tap_changer_steps_data_frame():
    n = pp.network.create_ieee300()
    steps = n.get_phase_tap_changer_steps()
    assert 11.4 == steps.loc[('T196-2040-1', 0), 'alpha']
    pd.testing.assert_series_equal(steps.loc[('T196-2040-1', 0)],
                                   pd.Series(data={'side': '', 'rho': 1, 'alpha': 11.4, 'r': 0, 'x': 0, 'g': 0, 'b': 0},
                                             name=('T196-2040-1', 0)), check_dtype=False)
    # pd.testing.assert_frame_equal(expected, n.get_phase_tap_changer_steps(), check_dtype=False)
    n.update_phase_tap_changer_steps(pd.DataFrame(
        index=pd.MultiIndex.from_tuples([('T196-2040-1', 0)],
                                        names=['id', 'position']), columns=['alpha', 'rho', 'r', 'x', 'g', 'b'],
        data=[[1, 1, 1, 1, 1, 1]]))
    steps = n.get_phase_tap_changer_steps()
    pd.testing.assert_series_equal(steps.loc[('T196-2040-1', 0)],
                                   pd.Series(data={'side': '', 'rho': 1, 'alpha': 1, 'r': 1, 'x': 1, 'g': 1, 'b': 1},
                                             name=('T196-2040-1', 0)), check_dtype=False)
    n.update_phase_tap_changer_steps(id=['T196-2040-1'], position=[0], rho=[2], alpha=[7], r=[3], x=[4], g=[5],
                                     b=[6])
    steps = n.get_phase_tap_changer_steps()
    pd.testing.assert_series_equal(steps.loc[('T196-2040-1', 0)],
                                   pd.Series(data={'side': '', 'rho': 2, 'alpha': 7, 'r': 3, 'x': 4, 'g': 5, 'b': 6},
                                             name=('T196-2040-1', 0)), check_dtype=False)


def test_update_generators_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_network()
    generators = n.get_generators()
    assert 607 == generators['target_p']['GEN']
    assert generators['regulating']['GEN']
    assert 'VOLTAGE' == generators['regulation_mode']['GEN']
    assert 'GEN' == generators['regulated_element_id']['GEN']
    assert np.isnan(generators['regulation_value']['GEN'])
    generators2 = pd.DataFrame(data=[[608.0, 302.0, 25.0, False, 'REACTIVE_POWER']],
                               columns=['target_p', 'local_target_q', 'local_target_v', 'regulating', 'regulation_mode'], index=['GEN'])
    n.update_generators(generators2)
    generators = n.get_generators()
    assert 608 == generators['target_p']['GEN']
    assert 302.0 == generators['local_target_q']['GEN']
    assert 25.0 == generators['local_target_v']['GEN']
    assert not generators['regulating']['GEN']
    assert 'REACTIVE_POWER' == generators['regulation_mode']['GEN']
    assert np.isnan(generators['regulation_value']['GEN'])


def test_deprecated_update_generators():
    n = pp.network.create_eurostag_tutorial_example1_network()
    with pytest.warns(DeprecationWarning) as record:
        n.update_generators(id='GEN', target_p=608.0, target_q=302.0, target_v=25.0, voltage_regulator_on=False)
    deprecated_columns = ['target_q', 'target_v', 'voltage_regulator_on']
    assert len(record) == 3
    for i in range(len(record)):
        assert deprecated_columns[i] in record[i].message.args[0]


def test_regulated_terminal_bus_breaker():
    n = pp.network.create_eurostag_tutorial_example1_network()
    generators = n.get_generators()
    assert 'GEN' == generators['regulated_element_id']['GEN']
    with pytest.raises(PyPowsyblError):
        n.update_generators(id='GEN', regulated_element_id='NHV1')
    n.update_generators(id='GEN', regulated_element_id='LOAD')
    generators = n.get_generators()
    assert 'LOAD' == generators['regulated_element_id']['GEN']


def test_areas_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_with_tie_lines_and_areas()
    areas = n.get_areas(all_attributes=True)
    assert 3 == len(areas)
    assert not areas['fictitious']['ControlArea_A']
    areas = n.get_areas()
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['ControlArea_A', 'ControlArea_B', 'Region_AB']),
        columns=['name', 'area_type', 'interchange_target', 'interchange', 'ac_interchange', 'dc_interchange'],
        data=[['Control Area A', 'ControlArea', -602.6, -602.88, -602.88, 0.0],
              ['Control Area B', 'ControlArea', +602.6, +602.88, +602.88, 0.0],
              ['Region AB', 'Region', nan, 0.0, 0.0, 0.0]])
    pd.testing.assert_frame_equal(expected, areas, check_dtype=False, atol=1e-2)

    n.update_areas(id='ControlArea_A', name='Awesome Control Area A', interchange_target=-400)
    areas = n.get_areas()
    assert -400 == areas.loc['ControlArea_A']['interchange_target']
    assert 'Awesome Control Area A' == areas.loc['ControlArea_A']['name']
    n.update_areas(id=['ControlArea_A', 'ControlArea_B'], interchange_target=[-500, 500])
    areas = n.get_areas()
    assert -500 == areas.loc['ControlArea_A']['interchange_target']
    assert +500 == areas.loc['ControlArea_B']['interchange_target']

    n.create_areas(id='testArea', area_type='testAreaType')
    areas = n.get_areas()
    assert 4 == len(areas)
    assert 'testAreaType' == areas.loc['testArea']['area_type']
    assert np.isnan(areas.loc['testArea']['interchange_target'])

    n.create_areas(id=['testAreaA', 'testAreaB'],
                   area_type=['testAreaType', 'testAreaType'],
                   interchange_target=[10., nan])
    areas = n.get_areas()
    assert 6 == len(areas)
    assert 10. == areas.loc['testAreaA']['interchange_target']
    assert np.isnan(areas.loc['testAreaB']['interchange_target'])

    n.remove_elements(['testArea', 'testAreaA', 'testAreaB'])
    areas = n.get_areas()
    assert 3 == len(areas)


def test_areas_voltage_levels_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_with_tie_lines_and_areas()
    areas_voltage_levels = n.get_areas_voltage_levels().sort_values(by=['id', 'voltage_level_id'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=[
            'ControlArea_A', 'ControlArea_A',
            'ControlArea_B', 'ControlArea_B',
            'Region_AB', 'Region_AB', 'Region_AB', 'Region_AB']),
        columns=['voltage_level_id'],
        data=[['VLGEN'], ['VLHV1'],
              ['VLHV2'], ['VLLOAD'],
              ['VLGEN'], ['VLHV1'], ['VLHV2'], ['VLLOAD']])
    pd.testing.assert_frame_equal(expected, areas_voltage_levels, check_dtype=False)

    # test adding boundaries to areas
    n = pp.network.create_eurostag_tutorial_example1_network()
    n.create_areas(id=['testAreaA', 'testAreaB'],
                   area_type=['testAreaType', 'testAreaType'],
                   interchange_target=[10., nan])
    n.create_areas_voltage_levels(id=['testAreaA', 'testAreaA', 'testAreaB'],
                               voltage_level_id=['VLGEN', 'VLHV1', 'VLLOAD'])
    areas_voltage_levels = n.get_areas_voltage_levels().sort_values(by=['id', 'voltage_level_id'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=[
            'testAreaA', 'testAreaA',
            'testAreaB']),
        columns=['voltage_level_id'],
        data=[['VLGEN'], ['VLHV1'],
              ['VLLOAD']])
    pd.testing.assert_frame_equal(expected, areas_voltage_levels, check_dtype=False)

    # test removal
    n.create_areas_voltage_levels(id=['testAreaA'], voltage_level_id=[''])
    areas_voltage_levels = n.get_areas_voltage_levels().sort_values(by=['id', 'voltage_level_id'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['testAreaB']),
        columns=['voltage_level_id'],
        data=[['VLLOAD']])
    pd.testing.assert_frame_equal(expected, areas_voltage_levels, check_dtype=False)


def test_areas_boundaries_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_with_tie_lines_and_areas()
    areas_boundaries = n.get_areas_boundaries(all_attributes=True).sort_values(by=['id', 'element'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=[
            'ControlArea_A', 'ControlArea_A',
            'ControlArea_B', 'ControlArea_B']),
        columns=['boundary_type', 'element', 'side', 'ac', 'p', 'q'],
        data=[['BOUNDARY_LINE', 'NHV1_XNODE1', '', True, -301.44, -116.55],
              ['BOUNDARY_LINE', 'NHV1_XNODE2', '', True, -301.44, -116.55],
              ['BOUNDARY_LINE', 'XNODE1_NHV2', '', True, +301.44, +116.55],
              ['BOUNDARY_LINE', 'XNODE2_NHV2', '', True, +301.44, +116.55]])
    pd.testing.assert_frame_equal(expected, areas_boundaries, check_dtype=False, atol=1e-2)

    # test adding boundaries to area
    n = pp.network.create_eurostag_tutorial_example1_with_tie_lines_and_areas()
    n.remove_elements(elements_ids=['ControlArea_A', 'ControlArea_B'])
    n.create_areas(id=['testAreaA', 'testAreaB'],
                   area_type=['testAreaType', 'testAreaType'],
                   interchange_target=[10., nan])
    n.create_areas_boundaries(id=['testAreaA', 'testAreaA', 'testAreaB', 'testAreaB'],
                              boundary_type=['BOUNDARY_LINE', 'BOUNDARY_LINE', 'BOUNDARY_LINE', 'BOUNDARY_LINE'],
                              element=['NHV1_XNODE1', 'NHV1_XNODE2', 'XNODE1_NHV2', 'XNODE2_NHV2'],
                              ac=[True, True, True, True])
    areas_boundaries = n.get_areas_boundaries(all_attributes=True).sort_values(by=['id', 'element'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=[
            'testAreaA', 'testAreaA',
            'testAreaB', 'testAreaB']),
        columns=['boundary_type', 'element', 'side', 'ac', 'p', 'q'],
        data=[['BOUNDARY_LINE', 'NHV1_XNODE1', '', True, -301.44, -116.55],
              ['BOUNDARY_LINE', 'NHV1_XNODE2', '', True, -301.44, -116.55],
              ['BOUNDARY_LINE', 'XNODE1_NHV2', '', True, +301.44, +116.55],
              ['BOUNDARY_LINE', 'XNODE2_NHV2', '', True, +301.44, +116.55]])
    pd.testing.assert_frame_equal(expected, areas_boundaries, check_dtype=False, atol=1e-2)

    # test removal
    n.create_areas_boundaries(id=['testAreaA'],
                              boundary_type=[''],
                              element=[''])
    areas_boundaries = n.get_areas_boundaries(all_attributes=True).sort_values(by=['id', 'element'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=[
            'testAreaB', 'testAreaB']),
        columns=['boundary_type', 'element', 'side', 'ac', 'p', 'q'],
        data=[['BOUNDARY_LINE', 'XNODE1_NHV2', '', True, +301.44, +116.55],
              ['BOUNDARY_LINE', 'XNODE2_NHV2', '', True, +301.44, +116.55]])
    pd.testing.assert_frame_equal(expected, areas_boundaries, check_dtype=False, atol=1e-2)

    # test using terminals instead of boundary lines, e.g. boundary located at NGEN_NHV1 HV side
    n = pp.network.create_eurostag_tutorial_example1_network()
    n.create_areas(id=['testAreaA', 'testAreaB'],
                   area_type=['testAreaType', 'testAreaType'],
                   interchange_target=[10., nan])
    n.update_2_windings_transformers(id='NGEN_NHV1', p2=-600, q2=-50)
    n.update_lines(id=['NHV1_NHV2_1', 'NHV1_NHV2_2'], p1=[300, 300], q1=[25, 25])
    n.create_areas_boundaries(id=['testAreaA', 'testAreaB', 'testAreaB'],
                              boundary_type=['TERMINAL', 'TERMINAL', 'TERMINAL'],
                              element=['NGEN_NHV1', 'NHV1_NHV2_1', 'NHV1_NHV2_2'],
                              side=['TWO', 'ONE', 'ONE'],
                              ac=[True, True, True])
    areas_boundaries = n.get_areas_boundaries(all_attributes=True).sort_values(by=['id', 'element'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['testAreaA', 'testAreaB', 'testAreaB']),
        columns=['boundary_type', 'element', 'side', 'ac', 'p', 'q'],
        data=[['TERMINAL', 'NGEN_NHV1', 'TWO', True, -600, -50],
              ['TERMINAL', 'NHV1_NHV2_1', 'ONE', True, 300, 25],
              ['TERMINAL', 'NHV1_NHV2_2', 'ONE', True, 300, 25]])
    pd.testing.assert_frame_equal(expected, areas_boundaries, check_dtype=False, atol=1e-2)

    # test removal
    n.create_areas_boundaries(id=['testAreaA'],
                              element=[''])
    areas_boundaries = n.get_areas_boundaries(all_attributes=True).sort_values(by=['id', 'element'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['testAreaB', 'testAreaB']),
        columns=['boundary_type', 'element', 'side', 'ac', 'p', 'q'],
        data=[['TERMINAL', 'NHV1_NHV2_1', 'ONE', True, 300, 25],
              ['TERMINAL', 'NHV1_NHV2_2', 'ONE', True, 300, 25]])
    pd.testing.assert_frame_equal(expected, areas_boundaries, check_dtype=False, atol=1e-2)


def test_update_unknown_data():
    n = pp.network.create_eurostag_tutorial_example1_network()
    update = pd.DataFrame(data=[['blob']], columns=['unknown'], index=['GEN'])
    with pytest.raises(ValueError) as context:
        n.update_generators(update)
    assert 'No column named unknown' in str(context)


def test_update_non_modifiable_data():
    n = pp.network.create_eurostag_tutorial_example1_network()
    update = pd.DataFrame(data=[['blob']], columns=['voltage_level_id'], index=['GEN'])
    with pytest.raises(PyPowsyblError) as context:
        n.update_generators(update)
    assert 'Series \'voltage_level_id\' is not modifiable.' == str(context.value)


def test_update_switches_data_frame():
    n = pp.network.load(str(TEST_DIR.joinpath('node-breaker.xiidm')))
    switches = n.get_switches()
    # no open switch
    open_switches = switches[switches['open']].index.tolist()
    assert 0 == len(open_switches)
    # open 1 breaker
    n.update_switches(pd.DataFrame(index=['BREAKER-BB2-VL1_VL2_1'], data={'open': [True]}))
    switches = n.get_switches()
    open_switches = switches[switches['open']].index.tolist()
    assert ['BREAKER-BB2-VL1_VL2_1'] == open_switches


def test_update_2_windings_transformers_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_network()
    df = n.get_2_windings_transformers(all_attributes=True)
    assert not df['fictitious']['NGEN_NHV1']
    df = n.get_2_windings_transformers()
    assert ['name', 'r', 'x', 'g', 'b', 'rated_u1', 'rated_u2', 'rated_s', 'p1', 'q1', 'i1', 'p2', 'q2', 'i2',
            'voltage_level1_id', 'voltage_level2_id', 'bus1_id', 'bus2_id', 'connected1',
            'connected2'] == df.columns.tolist()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['NGEN_NHV1', 'NHV2_NLOAD']),
                            columns=['name', 'r', 'x', 'g', 'b', 'rated_u1', 'rated_u2', 'rated_s', 'p1', 'q1',
                                     'i1', 'p2',
                                     'q2', 'i2', 'voltage_level1_id', 'voltage_level2_id', 'bus1_id', 'bus2_id',
                                     'connected1', 'connected2'],
                            data=[['', 0.27, 11.10, 0, 0, 24, 400, nan, nan, nan, nan, nan, nan,
                                   nan, 'VLGEN', 'VLHV1', 'VLGEN_0', 'VLHV1_0', True, True],
                                  ['', 0.05, 4.05, 0, 0, 400, 158, nan, nan, nan, nan, nan, nan, nan,
                                   'VLHV2', 'VLLOAD', 'VLHV2_0', 'VLLOAD_0', True, True]])
    pd.testing.assert_frame_equal(expected, n.get_2_windings_transformers(), check_dtype=False, atol=1e-2)
    n.update_2_windings_transformers(
        pd.DataFrame(index=['NGEN_NHV1'],
                     columns=['r', 'x', 'g', 'b', 'rated_u1', 'rated_u2', 'connected1', 'connected2'],
                     data=[[0.3, 11.2, 1, 1, 90, 225, False, False]]))
    expected = pd.DataFrame(index=pd.Series(name='id', data=['NGEN_NHV1', 'NHV2_NLOAD']),
                            columns=['name', 'r', 'x', 'g', 'b', 'rated_u1', 'rated_u2', 'rated_s', 'p1', 'q1',
                                     'i1', 'p2',
                                     'q2', 'i2', 'voltage_level1_id', 'voltage_level2_id', 'bus1_id', 'bus2_id',
                                     'connected1', 'connected2'],
                            data=[['', 0.3, 11.2, 1, 1, 90, 225, nan, nan, nan, nan, nan, nan, nan,
                                   'VLGEN', 'VLHV1', '', '', False, False],
                                  ['', 0.047, 4.05, 0, 0, 400, 158, nan, nan, nan, nan, nan, nan, nan,
                                   'VLHV2', 'VLLOAD', 'VLHV2_0', 'VLLOAD_0', True, True]])
    pd.testing.assert_frame_equal(expected, n.get_2_windings_transformers(), check_dtype=False, atol=1e-2)
    n = pp.network.create_four_substations_node_breaker_network()
    twt = n.get_2_windings_transformers(attributes=['bus_breaker_bus1_id', 'node1', 'bus_breaker_bus2_id', 'node2'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['TWT']),
        columns=['bus_breaker_bus1_id', 'node1', 'bus_breaker_bus2_id', 'node2'],
        data=[['S1VL1_4', 4, 'S1VL2_3', 3]])
    pd.testing.assert_frame_equal(expected, twt, check_dtype=False, atol=1e-2)


def test_voltage_levels_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_network()
    voltage_levels = n.get_voltage_levels(all_attributes=True)
    vlgen = voltage_levels.loc['VLGEN']
    assert 24.0 == vlgen['nominal_v']
    assert 'BUS_BREAKER' == vlgen['topology_kind']


def test_substations_data_frame():
    n = pp.network.create_eurostag_tutorial_example1_network()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['P1', 'P2']),
                            columns=['name', 'TSO', 'geo_tags', 'country'],
                            data=[['', 'RTE', 'A', 'FR'],
                                  ['', 'RTE', 'B', 'BE']])
    pd.testing.assert_frame_equal(expected, n.get_substations(), check_dtype=False, atol=1e-2)
    n.update_substations(id='P2', TSO='REE', country='ES')
    expected = pd.DataFrame(index=pd.Series(name='id', data=['P1', 'P2']),
                            columns=['name', 'TSO', 'geo_tags', 'country'],
                            data=[['', 'RTE', 'A', 'FR'],
                                  ['', 'REE', 'B', 'ES']])
    pd.testing.assert_frame_equal(expected, n.get_substations(), check_dtype=False, atol=1e-2)


def test_reactive_capability_curve_points_data_frame():
    n = pp.network.create_four_substations_node_breaker_network()
    points = n.get_reactive_capability_curve_points()
    assert 0 == pytest.approx(points.loc['GH1']['p'][0])
    assert 100 == pytest.approx(points.loc['GH1']['p'][1])
    assert -769.3 == pytest.approx(points.loc['GH1']['min_q'][0])
    assert -864.55 == pytest.approx(points.loc['GH1']['min_q'][1])
    assert 860 == pytest.approx(points.loc['GH1']['max_q'][0])
    assert 946.25 == pytest.approx(points.loc['GH1']['max_q'][1])


def test_droop_curve_segments_data_frame():
    n = pp.network.create_dc_detailed_vsc_symmetrical_monopole_network()
    n.create_droop_curve_segments(id=['VscFr', 'VscFr'], min_v=[-500.0, -100.0], max_v=[-100.0, 300.0], k=[-10.0, -2.0])
    segments = n.get_droop_curve_segments()
    assert 2 == len(segments.loc['VscFr'])
    assert -500.0 == pytest.approx(segments.loc['VscFr']['min_v'][0])
    assert -100.0 == pytest.approx(segments.loc['VscFr']['max_v'][0])
    assert -10.0 == pytest.approx(segments.loc['VscFr']['k'][0])
    assert -100.0 == pytest.approx(segments.loc['VscFr']['min_v'][1])
    assert 300.0 == pytest.approx(segments.loc['VscFr']['max_v'][1])
    assert -2.0 == pytest.approx(segments.loc['VscFr']['k'][1])

    # VscFr's DC node is rated at 250 kV, network default sn is 100 MVA:
    # v_pu = v / nominal_v, k_pu = k * sn / nominal_v
    n.per_unit = True
    segments_pu = n.get_droop_curve_segments()
    assert -2.0 == pytest.approx(segments_pu.loc['VscFr']['min_v'][0])
    assert -0.4 == pytest.approx(segments_pu.loc['VscFr']['max_v'][0])
    assert -4.0 == pytest.approx(segments_pu.loc['VscFr']['k'][0])
    assert -0.4 == pytest.approx(segments_pu.loc['VscFr']['min_v'][1])
    assert 1.2 == pytest.approx(segments_pu.loc['VscFr']['max_v'][1])
    assert -0.8 == pytest.approx(segments_pu.loc['VscFr']['k'][1])


def test_exception():
    n = pp.network.create_ieee14()
    with pytest.raises(PyPowsyblError) as e:
        n.open_switch("aa")
    assert "Switch 'aa' not found" == str(e.value)


def test_ratio_tap_changers():
    n = pp.network.create_eurostag_tutorial_example1_network()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['NHV2_NLOAD']),
                            columns=['side', 'tap', 'solved_tap_position', 'low_tap', 'high_tap', 'step_count', 'oltc',
                                     'regulating', 'regulation_mode', 'regulation_value', 'target_v', 'target_deadband',
                                     'regulated_element_id', 'regulating_bus_id'],
                            data=[['', 1, nan, 0, 2, 3, True, True, 'VOLTAGE', 158.0, 158.0, 0.0, 'NHV2_NLOAD', 'VLLOAD_0']])
    pd.testing.assert_frame_equal(expected, n.get_ratio_tap_changers(), check_dtype=False, atol=1e-2)
    update = pd.DataFrame(index=['NHV2_NLOAD'],
                          columns=['tap', 'regulating', 'regulation_value'],
                          data=[[0, False, 180]])
    n.update_ratio_tap_changers(update)
    expected = pd.DataFrame(index=pd.Series(name='id', data=['NHV2_NLOAD']),
                            columns=['side', 'tap', 'solved_tap_position', 'low_tap', 'high_tap', 'step_count', 'oltc',
                                     'regulating', 'regulation_mode', 'regulation_value', 'target_v', 'target_deadband',
                                     'regulated_element_id', 'regulating_bus_id'],
                            data=[['', 0, nan, 0, 2, 3, True, False, 'VOLTAGE', 180.0, 180.0, 0.0, 'NHV2_NLOAD', 'VLLOAD_0']])
    pd.testing.assert_frame_equal(expected, n.get_ratio_tap_changers(), check_dtype=False, atol=1e-2)


def test_ratio_tap_changer_reactive_power_regulation():
    n = pp.network.create_eurostag_tutorial_example1_network()
    rtc = n.get_ratio_tap_changers(all_attributes=True).loc['NHV2_NLOAD']
    assert 'VOLTAGE' == rtc.regulation_mode
    assert pytest.approx(158.0, abs=1e-2) == rtc.regulation_value

    update = pd.DataFrame(index=['NHV2_NLOAD'],
                          columns=['regulating', 'regulation_mode', 'regulation_value'],
                          data=[[False, 'REACTIVE_POWER', 100.0]])
    n.update_ratio_tap_changers(update)
    rtc = n.get_ratio_tap_changers(all_attributes=True).loc['NHV2_NLOAD']
    assert 'REACTIVE_POWER' == rtc.regulation_mode
    assert pytest.approx(100.0, abs=1e-2) == rtc.regulation_value


def test_ratio_tap_changers_3_windings():
    n = pp.network.create_micro_grid_be_network()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['b94318f6-6d24-4f56-96b9-df2531ad6543',
                                                             'e482b89a-fa84-4ea9-8e70-a83d44790957',
                                                             '84ed55f4-61f5-4d9d-8755-bba7b877a246']),
                            columns=['side', 'tap', 'solved_tap_position', 'low_tap', 'high_tap', 'step_count', 'oltc',
                                     'regulating', 'regulation_mode', 'regulation_value', 'target_v', 'target_deadband',
                                     'regulated_element_id', 'regulating_bus_id'],
                            data=[['', 10, 10, 1, 25, 25, True, False, 'VOLTAGE', 0.0, 0.0, 0.5,
                                   'b94318f6-6d24-4f56-96b9-df2531ad6543', '8bbd7e74-ae20-4dce-8780-c20f8e18c2e0_0'],
                                  ['', 14, 18, 1, 33, 33, True, True, 'VOLTAGE', 10.815, 10.815, 0.5,
                                   'e482b89a-fa84-4ea9-8e70-a83d44790957', '4ba71b59-ee2f-450b-9f7d-cc2f1cc5e386_0'],
                                  ['TWO', 17, 17, 1, 33, 33, True, False, 'VOLTAGE', 0.0, 0.0, 0.5,
                                   '84ed55f4-61f5-4d9d-8755-bba7b877a246', 'b10b171b-3bc5-4849-bb1f-61ed9ea1ec7c_0']])
    pd.testing.assert_frame_equal(expected, n.get_ratio_tap_changers(), check_dtype=False, atol=1e-2)

    update = pd.DataFrame(index=pd.MultiIndex.from_tuples([('84ed55f4-61f5-4d9d-8755-bba7b877a246', 'TWO')],
                                                          names=['id', 'side']),
                                                          columns=['tap', 'regulation_value', 'regulating'],
                                                          data=[[9, 16.7, True]])
    n.update_ratio_tap_changers(update)

    expected = pd.DataFrame(index=pd.Series(name='id', data=['b94318f6-6d24-4f56-96b9-df2531ad6543',
                                                             'e482b89a-fa84-4ea9-8e70-a83d44790957',
                                                             '84ed55f4-61f5-4d9d-8755-bba7b877a246']),
                            columns=['side', 'tap', 'solved_tap_position', 'low_tap', 'high_tap', 'step_count', 'oltc',
                                     'regulating', 'regulation_mode', 'regulation_value', 'target_v', 'target_deadband',
                                     'regulated_element_id', 'regulating_bus_id'],
                            data=[['', 10, 10, 1, 25, 25, True, False, 'VOLTAGE', 0.0, 0.0, 0.5,
                                   'b94318f6-6d24-4f56-96b9-df2531ad6543', '8bbd7e74-ae20-4dce-8780-c20f8e18c2e0_0'],
                                  ['', 14, 18, 1, 33, 33, True, True, 'VOLTAGE', 10.815, 10.815, 0.5,
                                   'e482b89a-fa84-4ea9-8e70-a83d44790957', '4ba71b59-ee2f-450b-9f7d-cc2f1cc5e386_0'],
                                  ['TWO', 9, 17, 1, 33, 33, True, True, 'VOLTAGE', 16.7, 16.7, 0.5,
                                   '84ed55f4-61f5-4d9d-8755-bba7b877a246', 'b10b171b-3bc5-4849-bb1f-61ed9ea1ec7c_0']])
    pd.testing.assert_frame_equal(expected, n.get_ratio_tap_changers(), check_dtype=False, atol=1e-2)

    steps = n.get_ratio_tap_changer_steps()
    assert 91 == len(steps)
    assert '' == steps.loc['e482b89a-fa84-4ea9-8e70-a83d44790957', 3]['side']
    assert 'TWO' == steps.loc['84ed55f4-61f5-4d9d-8755-bba7b877a246', 3]['side']


def test_not_regulating_tap_changers():
    n = pp.network.create_ieee300()
    rtc = n.get_ratio_tap_changers(all_attributes=True).loc["T37-9001-1"]
    assert False == rtc['regulating']
    assert np.isnan(rtc['regulation_value'])
    assert np.isnan(rtc['target_deadband'])
    assert '' == rtc['regulated_element_id']
    assert '' == rtc['regulated_side']

    n.update_ratio_tap_changers(id='T37-9001-1', regulation_value=10.0, target_deadband=0.1)
    rtc = n.get_ratio_tap_changers(all_attributes=True).loc["T37-9001-1"]
    assert False == rtc['regulating']
    assert 10.0 == rtc['regulation_value']
    assert 0.1 == rtc['target_deadband']

    n.per_unit = True
    rtc = n.get_ratio_tap_changers(all_attributes=True).loc["T37-9001-1"]
    assert False == rtc['regulating']
    # Values can't be per-united without regulated element specified
    assert np.isnan(rtc['regulation_value'])
    assert np.isnan(rtc['target_deadband'])
    assert '' == rtc['regulated_element_id']
    assert '' == rtc['regulated_side']


def test_deprecated_ratio_tap_changer():
    n = pp.network.create_eurostag_tutorial_example1_network()
    with pytest.warns(DeprecationWarning, match='"target_v" of RATIO_TAP_CHANGER is deprecated'):
        n.get_ratio_tap_changers(all_attributes=True)
    with pytest.warns(DeprecationWarning, match='"target_v" is deprecated'):
        n.update_ratio_tap_changers(id='NHV2_NLOAD', target_v=2)


def test_phase_tap_changers():
    n = pp.network.create_four_substations_node_breaker_network()
    tap_changers = n.get_phase_tap_changers()
    assert ['side', 'tap', 'solved_tap_position', 'low_tap', 'high_tap', 'step_count', 'oltc', 'regulating',
            'regulation_mode', 'regulation_value', 'target_deadband', 'regulating_bus_id'] == tap_changers.columns.tolist()
    twt_values = tap_changers.loc['TWT']
    assert 15 == twt_values.tap
    assert 0 == twt_values.low_tap
    assert 32 == twt_values.high_tap
    assert 33 == twt_values.step_count
    assert not twt_values.regulating
    assert 'CURRENT_LIMITER' == twt_values.regulation_mode
    assert pd.isna(twt_values.regulation_value)
    assert pd.isna(twt_values.target_deadband)
    update = pd.DataFrame(index=['TWT'],
                          columns=['tap', 'target_deadband', 'regulation_value', 'regulation_mode', 'regulating'],
                          data=[[10, 100, 1000, 'CURRENT_LIMITER', True]])
    n.update_ratio_tap_changers(id='TWT', regulating=False)
    n.update_phase_tap_changers(update)
    tap_changers = n.get_phase_tap_changers()
    assert ['side', 'tap', 'solved_tap_position', 'low_tap', 'high_tap', 'step_count', 'oltc', 'regulating',
            'regulation_mode', 'regulation_value', 'target_deadband', 'regulating_bus_id'] == tap_changers.columns.tolist()
    twt_values = tap_changers.loc['TWT']
    assert 10 == twt_values.tap
    assert twt_values.regulating
    assert 'CURRENT_LIMITER' == twt_values.regulation_mode
    assert 1000 == pytest.approx(twt_values.regulation_value)
    assert 100 == pytest.approx(twt_values.target_deadband)


def test_variant():
    n = pp.network.load(str(TEST_DIR.joinpath('node-breaker.xiidm')))
    assert 'InitialState' == n.get_working_variant_id()
    n.clone_variant('InitialState', 'WorkingState')
    n.update_switches(pd.DataFrame(index=['BREAKER-BB2-VL1_VL2_1'], data={'open': [True]}))
    n.set_working_variant('WorkingState')
    assert 'WorkingState' == n.get_working_variant_id()
    assert ['InitialState', 'WorkingState'] == n.get_variant_ids()
    assert 0 == len(n.get_switches()[n.get_switches()['open']].index.tolist())
    n.set_working_variant('InitialState')
    n.remove_variant('WorkingState')
    assert ['BREAKER-BB2-VL1_VL2_1'] == n.get_switches()[n.get_switches()['open']].index.tolist()
    assert 'InitialState' == n.get_working_variant_id()
    assert 1 == len(n.get_variant_ids())


def test_sld_parameters():
    parameters = SldParameters()
    assert not parameters.use_name
    assert not parameters.center_name
    assert not parameters.diagonal_label
    assert not parameters.nodes_infos
    assert not parameters.display_current_feeder_info
    assert parameters.topological_coloring
    assert 'Convergence' == parameters.component_library
    assert "" == parameters.active_power_unit
    assert "" == parameters.reactive_power_unit
    assert "" == parameters.current_unit
    assert ThreeWindingsTransformerFeederInfoMode.ONLY_OUTSIDE_VOLTAGE_LEVEL == parameters.three_windings_transformer_feeder_info_mode

    parameters = SldParameters(use_name=True, center_name=True, diagonal_label=True,
                               nodes_infos=True, tooltip_enabled=True, topological_coloring=False,
                               component_library='FlatDesign', display_current_feeder_info=True,
                               active_power_unit='a', reactive_power_unit='b', current_unit='c',
                               three_windings_transformer_feeder_info_mode=ThreeWindingsTransformerFeederInfoMode.FULL_3WT)
    assert parameters.use_name
    assert parameters.center_name
    assert parameters.diagonal_label
    assert parameters.nodes_infos
    assert parameters.tool_tip_enabled
    assert parameters.display_current_feeder_info
    assert not parameters.topological_coloring
    assert 'FlatDesign' == parameters.component_library
    assert 'a' == parameters.active_power_unit
    assert 'b' == parameters.reactive_power_unit
    assert 'c' ==  parameters.current_unit
    assert ThreeWindingsTransformerFeederInfoMode.FULL_3WT == parameters.three_windings_transformer_feeder_info_mode


def test_layout_parameters():
    with pytest.warns(DeprecationWarning, match=re.escape("LayoutParameters is deprecated, use SldParameters instead")):
        parameters = LayoutParameters()
        assert not parameters.use_name
        assert not parameters.center_name
        assert not parameters.diagonal_label
        assert parameters.topological_coloring
        assert not parameters.nodes_infos
    with pytest.warns(DeprecationWarning, match=re.escape("LayoutParameters is deprecated, use SldParameters instead")):
        parameters = LayoutParameters(use_name=True, center_name=True, diagonal_label=True, topological_coloring=False,
                                      nodes_infos=True)
        assert parameters.use_name
        assert parameters.center_name
        assert parameters.diagonal_label
        assert not parameters.topological_coloring
        assert parameters.nodes_infos


def test_sld_svg():
    n = pp.network.create_four_substations_node_breaker_network()
    sld = n.get_single_line_diagram('S1VL1')
    assert re.search('.*<svg.*', sld.svg)
    assert len(sld.metadata) > 0
    sld1 = n.get_single_line_diagram('S1VL1', SldParameters(use_name=True, center_name=True, diagonal_label=True,
                                                            topological_coloring=False, tooltip_enabled=True))
    assert re.search('.*<svg.*', sld1.svg)
    assert len(sld1.metadata) > 0
    sld2 = n.get_single_line_diagram('S1VL1', SldParameters(use_name=True, center_name=True, diagonal_label=True,
                                                            nodes_infos=True, topological_coloring=True,
                                                            tooltip_enabled=True,
                                                            three_windings_transformer_feeder_info_mode=ThreeWindingsTransformerFeederInfoMode.FULL_3WT))
    assert re.search('.*<svg.*', sld2.svg)
    assert len(sld2.metadata) > 0

    sld3 = n.get_single_line_diagram('S1VL1', SldParameters(three_windings_transformer_feeder_info_mode=ThreeWindingsTransformerFeederInfoMode.ONLY_INSIDE_VOLTAGE_LEVEL))
    assert re.search('.*<svg.*', sld3.svg)
    assert len(sld3.metadata) > 0

    sld_multi_substation = n.get_matrix_multi_substation_single_line_diagram([['S1', 'S2'], ['S3', 'S4']])
    assert re.search('.*<svg.*', sld_multi_substation.svg)
    assert len(sld_multi_substation.metadata) > 0

    sld_multi_substation1 = n.get_matrix_multi_substation_single_line_diagram([['S1', 'S2'], ['S3', 'S4']],
                                                                              SldParameters(use_name=True, center_name=True,
                                                                                            diagonal_label=True, topological_coloring=False,
                                                                                            tooltip_enabled=True))
    assert re.search('.*<svg.*', sld_multi_substation1.svg)
    assert len(sld_multi_substation1.metadata) > 0

    sld_multi_substation2 = n.get_matrix_multi_substation_single_line_diagram([['S1', 'S2'], ['S3', 'S4']],
                                                                              SldParameters(use_name=True, center_name=True,
                                                                                            diagonal_label=True, nodes_infos=True, topological_coloring=True,
                                                                                            tooltip_enabled=True))
    assert re.search('.*<svg.*', sld_multi_substation2.svg)
    assert len(sld_multi_substation2.metadata) > 0

    sld_multi_substation3 = n.get_matrix_multi_substation_single_line_diagram([['S1'],['S2']])
    assert re.search('.*<svg.*', sld_multi_substation3.svg)
    assert len(sld_multi_substation3.metadata) > 0

    sld_multi_substation4 = n.get_matrix_multi_substation_single_line_diagram([['S1', 'S2']])
    assert re.search('.*<svg.*', sld_multi_substation4.svg)
    assert len(sld_multi_substation4.metadata) > 0

    sld_multi_substation5 = n.get_matrix_multi_substation_single_line_diagram([['S1', ''], ['', 'S2']])
    assert re.search('.*<svg.*', sld_multi_substation5.svg)
    assert len(sld_multi_substation5.metadata) > 0

def test_sld_svg_backward_compatibility():
    n = pp.network.create_four_substations_node_breaker_network()
    with pytest.warns(DeprecationWarning, match=re.escape("LayoutParameters is deprecated, use SldParameters instead")):
        sld = n.get_single_line_diagram('S1VL1', LayoutParameters(use_name=True, center_name=True, diagonal_label=True,
                                                                  topological_coloring=False))
        assert re.search('.*<svg.*', sld.svg)
        assert len(sld.metadata) > 0
    with pytest.warns(DeprecationWarning, match=re.escape("LayoutParameters is deprecated, use SldParameters instead")):
        sld1 = n.get_single_line_diagram('S1VL1', LayoutParameters(use_name=True, center_name=True, diagonal_label=True,
                                                                   topological_coloring=True, nodes_infos=True))
        assert re.search('.*<svg.*', sld1.svg)
        assert len(sld1.metadata) > 0


def test_nad():
    n = pp.network.create_ieee14()
    nad = n.get_network_area_diagram()
    assert re.search('.*<svg.*', nad.svg)
    assert len(nad.metadata) > 0
    nad = n.get_network_area_diagram(voltage_level_ids=None)
    assert re.search('.*<svg.*', nad.svg)
    nad = n.get_network_area_diagram('VL1')
    assert re.search('.*<svg.*', nad.svg)
    nad = n.get_network_area_diagram(['VL1', 'VL2'])
    assert re.search('.*<svg.*', nad.svg)
    nad = n.get_network_area_diagram('VL6', high_nominal_voltage_bound=50, low_nominal_voltage_bound=10, depth=10)
    assert re.search('.*<svg.*', nad.svg)
    nad = n.get_network_area_diagram('VL6', low_nominal_voltage_bound=10, depth=10)
    assert re.search('.*<svg.*', nad.svg)
    nad = n.get_network_area_diagram('VL6', high_nominal_voltage_bound=50, depth=10)
    assert re.search('.*<svg.*', nad.svg)
    edge_info_parameters = EdgeInfoParameters(info_side_external=EdgeInfoType.ACTIVE_POWER,
                                              info_middle_side1=EdgeInfoType.NAME,
                                              info_middle_side2=EdgeInfoType.REACTIVE_POWER,
                                              info_side_internal=EdgeInfoType.CURRENT)
    nad = n.get_network_area_diagram('VL6', nad_parameters=NadParameters(id_displayed=True,
                                                                         edge_info_along_edge=False,
                                                                         power_value_precision=1,
                                                                         angle_value_precision=0,
                                                                         current_value_precision=1,
                                                                         voltage_value_precision=0,
                                                                         bus_legend=False,
                                                                         substation_description_displayed=True,
                                                                         voltage_level_details=False,
                                                                         injections_added=False,
                                                                         edge_info_parameters=edge_info_parameters
                                                                         ))
    assert re.search('.*<svg.*', nad.svg)
    with tempfile.TemporaryDirectory() as tmp_dir_name:
        test_svg = tmp_dir_name + "test.svg"
        n.write_network_area_diagram_svg(test_svg, None)
        n.write_network_area_diagram_svg(test_svg, ['VL1'])
        n.write_network_area_diagram_svg(test_svg, ['VL1', 'VL2'])
        n.write_network_area_diagram_svg(test_svg, high_nominal_voltage_bound=50, low_nominal_voltage_bound=10,
                                         depth=10)
        n.write_network_area_diagram_svg(test_svg, high_nominal_voltage_bound=50)
        n.write_network_area_diagram_svg(test_svg, low_nominal_voltage_bound=10)
        n.write_network_area_diagram_svg(test_svg, low_nominal_voltage_bound=10, depth=10)
        n.write_network_area_diagram_svg(test_svg, high_nominal_voltage_bound=50, depth=10)
        n.write_network_area_diagram(test_svg, nad_parameters=NadParameters(id_displayed=True,
                                                                            edge_info_along_edge=False,
                                                                            power_value_precision=1,
                                                                            angle_value_precision=0,
                                                                            current_value_precision=1,
                                                                            voltage_value_precision=0,
                                                                            bus_legend=False,
                                                                            substation_description_displayed=True,
                                                                            voltage_level_details=False,
                                                                            injections_added=False,
                                                                            edge_info_parameters=edge_info_parameters
                                                                            ))


def test_nad_displayed_voltage_levels():
    n = pp.network.create_ieee14()
    list_vl = n.get_network_area_diagram_displayed_voltage_levels('VL1', 1)
    assert ['VL1', 'VL2', 'VL5'] == list_vl


def test_nad_fixed_positions():
    n = pp.network.create_ieee14()
    fixed_positions_df = pd.DataFrame.from_records(index='id', data=[{'id': 'VL8', 'x': 10.0, 'y': 20.0}])
    nad1=n.get_network_area_diagram(voltage_level_ids=['VL8', 'VL7'], fixed_positions=fixed_positions_df)
    assert re.search('.*<svg.*', nad1.svg)
    assert len(nad1.metadata) > 0

    fixed_positions_df2 = pd.DataFrame.from_records(index='id',
                                                   data=[{'id': 'VL8', 'x': 10.0, 'y': 20.0,
                                                          'legend_shift_x': 50.0, 'legend_shift_y': 51.0,
                                                          'legend_connection_shift_x': 52.0, 'legend_connection_shift_y': 53.0}])
    nad2=n.get_network_area_diagram(voltage_level_ids=['VL8', 'VL7'], fixed_positions=fixed_positions_df2)
    assert re.search('.*<svg.*', nad2.svg)
    assert len(nad2.metadata) > 0

    with tempfile.TemporaryDirectory() as tmp_dir_name:
        tmp_dir_path = pathlib.Path(tmp_dir_name)
        fixed_positions_svg_file = tmp_dir_path.joinpath('test_fixed_positions.svg')
        n.write_network_area_diagram(fixed_positions_svg_file, voltage_level_ids=['VL8', 'VL7'], fixed_positions=fixed_positions_df2)
        assert exists(fixed_positions_svg_file)


def test_nad_profile():
    diagram_profile = NadProfile()
    assert not diagram_profile.branch_labels
    diagram_profile = NadProfile(branch_labels=None)
    assert not diagram_profile.branch_labels
    n = pp.network.create_ieee14()
    branch_labels_df = pd.DataFrame.from_records(index='id',
                                             data=[{'id': 'L1-5-1', 'side1Internal': 'S1_1_Internal', 'side1External': 'S1_1_External',
                                                    'middle1': 'MIDDLE_1', 'middle2': 'MIDDLE_2', 'side2Internal': 'S2_1_Internal', 'side2External': 'S2_1_External',
                                                    'arrow1': 'IN', 'arrowMiddle': 'IN', 'arrow2': 'IN'},
                                                   {'id': 'L2-5-1', 'side1Internal': 'S1_2_Internal', 'side1External': 'S1_2_External',
                                                    'middle1': 'MIDDLE_1', 'middle2': 'MIDDLE_2', 'side2Internal': 'S2_2_Internal', 'side2External': 'S2_2_External',
                                                    'arrow1': 'OUT', 'arrowMiddle': 'OUT', 'arrow2': 'OUT'}])
    vl_descriptions_df=pd.DataFrame.from_records(index='id',
                                             data=[
                                                 {'id': 'VL1', 'type': 'HEADER', 'description': 'VL1 header'},
                                                 {'id': 'VL1', 'type': 'HEADER', 'description': 'VL1 header2'},
                                                 {'id': 'VL1', 'type': 'FOOTER', 'description': 'VL1 footer'},
                                                 {'id': 'VL2', 'type': 'HEADER', 'description': 'VL2 header'},
                                                 {'id': 'VL5', 'type': 'FOOTER', 'description': 'VL5 footer'}
                                                 ])
    bus_descriptions_df = pd.DataFrame.from_records(index='id',
                                            data=[
                                                {'id': 'VL1_0', 'description': 'VL1 bus'},
                                                {'id': 'VL2_0', 'description': 'VL2 bus'},
                                                {'id': 'VL5_0', 'description': 'VL3 bus'}
                                                ])
    diagram_profile=NadProfile(branch_labels=branch_labels_df, vl_descriptions=vl_descriptions_df, bus_descriptions=bus_descriptions_df)
    assert isinstance(diagram_profile.branch_labels, pd.DataFrame)
    assert isinstance(diagram_profile.vl_descriptions, pd.DataFrame)
    assert isinstance(diagram_profile.bus_descriptions, pd.DataFrame)
    edge_info_parameters = EdgeInfoParameters(info_side_external=EdgeInfoType.ACTIVE_POWER,
                                              info_middle_side1=EdgeInfoType.NAME,
                                              info_middle_side2=EdgeInfoType.REACTIVE_POWER,
                                              info_side_internal=EdgeInfoType.CURRENT)
    pars=pp.network.NadParameters(edge_info_parameters=edge_info_parameters)
    nad1=n.get_network_area_diagram(voltage_level_ids='VL1', depth=1, nad_parameters=pars, nad_profile=diagram_profile)
    assert re.search('.*<svg.*', nad1.svg)
    assert len(nad1.metadata) > 0

    with tempfile.TemporaryDirectory() as tmp_dir_name:
        tmp_dir_path = pathlib.Path(tmp_dir_name)
        branch_labels_svg_file = tmp_dir_path.joinpath('test_branch_labels.svg')
        n.write_network_area_diagram(branch_labels_svg_file, voltage_level_ids='VL1', depth=1, nad_parameters=pars, nad_profile=diagram_profile)
        assert exists(branch_labels_svg_file)

    n_three_wt=pp.network._create_network('three_windings_transformer')
    three_wt_labels_df = pd.DataFrame.from_records(index='id',
                                                   data=[
                                                       {'id': '3WT', 'side1Internal': 'SIDE1', 'side1External': 'SIDE1',
                                                        'side2Internal': 'SIDE2', 'side2External': 'SIDE2',
                                                        'side3Internal': 'SIDE3', 'side3External': 'SIDE3',
                                                        'arrow1':'OUT', 'arrow2':'IN', 'arrow3':'OUT'}
                                                        ])
    three_wt_vl_descriptions_df=pd.DataFrame.from_records(index='id',
                                                          data=[
                                                              {'id': 'VL_132', 'type': 'HEADER', 'description': 'VL A'},
                                                              {'id': 'VL_33',  'type': 'HEADER','description': 'VL B'},
                                                              {'id': 'VL_11',  'type': 'HEADER','description': 'VL C'}
                                                              ])
    three_wt_bus_descriptions_df = pd.DataFrame.from_records(index='id',
                                                             data=[
                                                                 {'id': 'VL_132_0', 'description': 'BUS A'},
                                                                 {'id': 'VL_33_0', 'description': 'BUS B'},
                                                                 {'id': 'VL_11_0', 'description': 'BUS C'}
                                                                 ])
    diagram_profile_three_wt=pp.network.NadProfile(three_wt_labels = three_wt_labels_df, vl_descriptions=three_wt_vl_descriptions_df,
                                                         bus_descriptions=three_wt_bus_descriptions_df)
    assert isinstance(diagram_profile_three_wt.three_wt_labels, pd.DataFrame)
    nad_three_wt=n_three_wt.get_network_area_diagram(nad_parameters=pars, nad_profile=diagram_profile_three_wt)
    assert re.search('.*<svg.*', nad_three_wt.svg)
    assert len(nad_three_wt.metadata) > 0

    injections_labels_df = pd.DataFrame.from_records(index='id',
                                                     data=[
                                                         {'id': 'LOAD_33', 'labelInternal': 'LOAD_33_Internal', 'labelExternal': 'LOAD_33_External', 'arrow': 'IN'},
                                                         {'id': 'LOAD_11', 'labelInternal': 'LOAD_11_Internal', 'labelExternal': 'LOAD_11_External', 'arrow': 'IN'},
                                                         {'id': 'GEN_132', 'labelInternal': 'GEN_132_Internal', 'labelExternal': 'GEN_132_External', 'arrow': 'OUT'},
                                                     ])
    diagram_profile_injections=pp.network.NadProfile(vl_descriptions=three_wt_vl_descriptions_df,
                                                   bus_descriptions=three_wt_bus_descriptions_df,
                                                   injections_labels=injections_labels_df)
    assert isinstance(diagram_profile_injections.injections_labels, pd.DataFrame)
    nad_injections=n_three_wt.get_network_area_diagram(nad_parameters=pars, nad_profile=diagram_profile_injections)
    assert re.search('.*<svg.*', nad_injections.svg)
    assert len(nad_injections.metadata) > 0

    default_profile = n_three_wt.get_default_nad_profile()
    assert ["side1Internal", "side1External", "middle1", "middle2", "side2Internal",
                    "side2External", "arrow1", "arrowMiddle", "arrow2"] == list(default_profile.branch_labels.columns)
    assert ["side1Internal", "side1External", "side2Internal", "side2External", "side3Internal",
            "side3External", "arrow1", "arrow2", "arrow3"] == list(default_profile.three_wt_labels.columns)
    assert ['description'] == list(default_profile.bus_descriptions)
    assert ['type', 'description'] == list(default_profile.vl_descriptions)
    assert ["labelInternal", "labelExternal", "arrow"] == list(default_profile.injections_labels.columns)


def test_sld_profile():
    diagram_profile = SldProfile()
    assert not diagram_profile.labels
    diagram_profile = SldProfile(labels=None)
    assert not diagram_profile.labels
    n = pp.network.create_ieee14()
    sld_labels_df = pd.DataFrame.from_records(index='id', columns=['id', 'label', 'additional_label'],
                                              data=[('B1-G', 'MY-GENERATOR', 'MGEN'),
                                                    ('L1-5-1', 'MY-LINE1', ''),
                                                    ('L1-2-1', 'MY-LINE2', ''),
                                                    ('B1', 'MY-BUS1', '')])
    sld_feeders_info_df = pd.DataFrame.from_records(index='id', columns=['id', 'type', 'side', 'direction', 'label'],
                                                    data=[('L1-5-1', 'ARROW_ACTIVE', 'ONE', 'IN', 'ACTIVE VALUE1'),
                                                          ('L1-5-1', 'ARROW_REACTIVE', 'ONE', 'OUT', 'REACTIVE VALUE1'),
                                                          ('L1-2-1', 'ARROW_CURRENT', 'ONE', 'IN', 'CURRENT VALUE1'),
                                                          ('B1-G', 'ARROW_ACTIVE', None, 'IN', 'G VALUE1')])
    sld_styles_df = pd.DataFrame.from_records(index='id', columns=['id', 'color', 'bus_width', 'width', 'dash'],
                                              data=[('B1', 'orange', '4px', '2px', '2, 2')])

    diagram_profile=SldProfile(labels=sld_labels_df, feeders_info=sld_feeders_info_df, styles=sld_styles_df)
    assert isinstance(diagram_profile.labels, pd.DataFrame)
    assert isinstance(diagram_profile.feeders_info, pd.DataFrame)
    assert isinstance(diagram_profile.styles, pd.DataFrame)
    sld1=n.get_single_line_diagram('VL1', sld_profile=diagram_profile)
    assert re.search('.*<svg.*', sld1.svg)
    assert len(sld1.metadata) > 0


def test_deep_copy():
    n = pp.network.create_eurostag_tutorial_example1_network()
    copy_n = copy.deepcopy(n)
    assert "sim1" == copy_n.id
    assert ['NGEN_NHV1', 'NHV2_NLOAD'] == copy_n.get_elements_ids(pp.network.ElementType.TWO_WINDINGS_TRANSFORMER)


def test_lines():
    n = pp.network.create_four_substations_node_breaker_network()
    df = n.get_lines(all_attributes=True)
    assert not df['fictitious']['LINE_S2S3']
    expected = pd.DataFrame(index=pd.Series(name='id', data=['LINE_S2S3', 'LINE_S3S4']),
                            columns=['name', 'r', 'x', 'g1', 'b1', 'g2', 'b2', 'p1', 'q1', 'i1', 'p2', 'q2', 'i2',
                                     'voltage_level1_id',
                                     'voltage_level2_id', 'bus1_id', 'bus2_id', 'connected1', 'connected2'],
                            data=[
                                ['', 0.01, 19.1, 0, 0, 0, 0, 109.889, 190.023, 309.979, -109.886, -184.517, 309.978,
                                 'S2VL1',
                                 'S3VL1',
                                 'S2VL1_0', 'S3VL1_0', True, True],
                                ['', 0.01, 13.1, 0, 0, 0, 0, 240.004, 2.1751, 346.43, -240, 2.5415, 346.43, 'S3VL1',
                                 'S4VL1',
                                 'S3VL1_0', 'S4VL1_0', True, True]])
    pd.testing.assert_frame_equal(expected, n.get_lines(), check_dtype=False)
    lines_update = pd.DataFrame(index=['LINE_S2S3'],
                                columns=['r', 'x', 'g1', 'b1', 'g2', 'b2', 'p1', 'q1', 'p2', 'q2'],
                                data=[[1, 2, 3, 4, 5, 6, 7, 8, 9, 10]])
    n.update_lines(lines_update)
    expected = pd.DataFrame(index=pd.Series(name='id', data=['LINE_S2S3', 'LINE_S3S4']),
                            columns=['name', 'r', 'x', 'g1', 'b1', 'g2', 'b2', 'p1', 'q1', 'i1', 'p2', 'q2', 'i2',
                                     'voltage_level1_id', 'voltage_level2_id', 'bus1_id', 'bus2_id', 'connected1',
                                     'connected2'],
                            data=[['', 1, 2, 3, 4, 5, 6, 7, 8, 15.011282, 9, 10, 19.418634,
                                   'S2VL1', 'S3VL1', 'S2VL1_0', 'S3VL1_0', True, True],
                                  ['', 0.01, 13.1, 0, 0, 0, 0, 240.004, 2.1751, 346.429584, -240, 2.5415,
                                   346.429584, 'S3VL1', 'S4VL1', 'S3VL1_0', 'S4VL1_0', True, True]])
    pd.testing.assert_frame_equal(expected, n.get_lines(), check_dtype=False)
    lines = n.get_lines()
    pd.testing.assert_frame_equal(expected, lines, check_dtype=False)
    lines = n.get_lines(attributes=['bus_breaker_bus1_id', 'node1', 'bus_breaker_bus2_id', 'node2'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['LINE_S2S3', 'LINE_S3S4']),
        columns=['bus_breaker_bus1_id', 'node1', 'bus_breaker_bus2_id', 'node2'],
        data=[['S2VL1_6', 6, 'S3VL1_2', 2], ['S3VL1_8', 8, 'S4VL1_6', 6]])
    pd.testing.assert_frame_equal(expected, lines, check_dtype=False, atol=1e-2)


def test_boundary_lines():
    n = util.create_boundary_lines_network()
    df = n.get_boundary_lines(all_attributes=True)
    assert not df['fictitious']['BL']
    expected = pd.DataFrame(index=pd.Series(name='id', data=['BL']),
                            columns=['name', 'r', 'x', 'g', 'b', 'p0', 'q0', 'p', 'q', 'i', 'voltage_level_id',
                                     'bus_id',
                                     'connected', 'pairing_key', 'ucte_xnode_code', 'paired', 'tie_line_id'],
                            data=[['', 10.0, 1.0, 0.0001, 0.00001, 50.0, 30.0, nan, nan, nan, 'VL', 'VL_0', True,
                                   '', '', False, '']])
    pd.testing.assert_frame_equal(expected, n.get_boundary_lines(), check_dtype=False)
    n.update_boundary_lines(
        pd.DataFrame(index=['BL'], columns=['r', 'x', 'g', 'b', 'p0', 'q0', 'connected'],
                     data=[[11.0, 1.1, 0.0002, 0.00002, 40.0, 40.0, False]]))
    updated = pd.DataFrame(index=pd.Series(name='id', data=['BL']),
                           columns=['name', 'r', 'x', 'g', 'b', 'p0', 'q0', 'p', 'q', 'i', 'voltage_level_id',
                                    'bus_id', 'connected', 'pairing_key', 'ucte_xnode_code', 'paired', 'tie_line_id'],
                           data=[['', 11.0, 1.1, 0.0002, 0.00002, 40.0, 40.0, nan, nan, nan, 'VL', '', False,
                                  '', '', False, '']])
    pd.testing.assert_frame_equal(updated, n.get_boundary_lines(), check_dtype=False)
    n = util.create_boundary_lines_network()
    boundary_lines = n.get_boundary_lines(attributes=['bus_breaker_bus_id', 'node'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['BL']),
        columns=['bus_breaker_bus_id', 'node'],
        data=[['BUS', -1]])
    pd.testing.assert_frame_equal(expected, boundary_lines, check_dtype=False, atol=1e-2)

    # test boundary point columns
    n = pp.network.create_micro_grid_be_network()
    boundary_lines = n.get_boundary_lines(attributes=['p', 'q',
                                                      'boundary_p', 'boundary_q', 'boundary_i', 'boundary_v_mag', 'boundary_v_angle'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['17086487-56ba-4979-b8de-064025a6b4da',
                                         '78736387-5f60-4832-b3fe-d50daf81b0a6',
                                         'b18cd1aa-7808-49b9-a7cf-605eaf07b006',
                                         'a16b4a6c-70b1-4abf-9a9d-bd0fa47f9fe4',
                                         'ed0c5d75-4a54-43c8-b782-b20d7431630b']),
        columns=['p', 'q', 'boundary_p', 'boundary_q', 'boundary_i', 'boundary_v_mag', 'boundary_v_angle'],
        data=[[-25.77,  -2.82, 27.36,   -0.42,   70.27,  224.86, -5.51],
              [-36.59,  54.18, 46.81,  -79.19,  129.30,  410.79, -6.56],
              [-82.84, 138.45, 90.03, -148.60,  244.20,  410.80, -6.57],
              [-23.83,   1.27, 26.80,   -1.48,   68.95,  224.81, -5.52],
              [-36.85,  80.68, 43.68,  -84.87,  133.58,  412.60, -6.74]])
    pd.testing.assert_frame_equal(expected, boundary_lines, check_dtype=False, atol=1e-2)


def test_boundary_line_generation():
    n = util.create_boundary_lines_network()
    df = n.get_boundary_lines_generation()
    assert df.empty

    wrong_generation_df = pd.DataFrame(index=pd.Series(name='id', data=['BL2_wrong']), columns=["target_v", "voltage_regulator_on"],
                                 data=[[225, True]])
    with pytest.raises(PyPowsyblError) as context:
        n.create_boundary_lines(generation_df=wrong_generation_df, id='BL2_wrong', voltage_level_id='VL', bus_id='BUS',
                                p0=100, q0=100, r=0, x=0, g=0, b=0)
    assert "invalid value (NaN) for active power setpoint" in str(context)

    generation_df = pd.DataFrame(index=pd.Series(name='id', data=['BL2']),
                                 columns=["min_p", "max_p", "target_p", "target_v", "voltage_regulator_on"],
                                 data= [[0, 100, 100, 225, True]])
    n.create_boundary_lines(generation_df=generation_df, id='BL2', voltage_level_id='VL', bus_id='BUS',
                            p0=100, q0=100, r=0, x=0, g=0, b=0)
    df2 = n.get_boundary_lines_generation()
    assert df2['voltage_regulator_on']['BL2']
    assert math.isnan(df2['target_q']['BL2'])

    n.update_boundary_lines_generation(pd.DataFrame(index=['BL2'], columns=['target_q', 'voltage_regulator_on'],
                                         data=[[100, False]]))
    df3 = n.get_boundary_lines_generation()
    assert not df3['voltage_regulator_on']['BL2']
    assert 100 == df3['target_q']['BL2']


def test_deprecated_dangling_line():
    n = util.create_boundary_lines_network()
    with pytest.warns(DeprecationWarning):
        n.get_dangling_lines()
    with pytest.warns(DeprecationWarning):
        n.get_dangling_lines_generation()

    generation_df = pd.DataFrame(index=pd.Series(name='id', data=['DL2']),
                                 columns=["min_p", "max_p", "target_p", "target_v", "voltage_regulator_on"],
                                 data= [[0, 100, 100, 225, True]])
    with pytest.warns(DeprecationWarning):
        n.create_dangling_lines(generation_df=generation_df, id='DL2', voltage_level_id='VL', bus_id='BUS',
                            p0=100, q0=100, r=0, x=0, g=0, b=0)
    assert n.get_boundary_lines()['connected']['DL2']
    with pytest.warns(DeprecationWarning):
        n.update_dangling_lines_generation(pd.DataFrame(index=['DL2'], columns=['target_q', 'voltage_regulator_on'],
                                                        data=[[100, False]]))
    with pytest.warns(DeprecationWarning):
        n.update_dangling_lines(pd.DataFrame(index=['DL2'], columns=['r', 'x', 'g', 'b', 'p0', 'q0', 'connected'],
                         data=[[11.0, 1.1, 0.0002, 0.00002, 40.0, 40.0, False]]))
    assert not n.get_boundary_lines()['connected']['DL2']


def test_batteries():
    n = util.create_battery_network()
    df = n.get_batteries(all_attributes=True)
    assert not df['fictitious']['BAT']
    expected = pd.DataFrame(index=pd.Series(name='id', data=['BAT', 'BAT2']),
                            columns=['name', 'max_p', 'min_p', 'min_q', 'max_q', 'reactive_limits_kind', 'target_p',
                                     'target_q', 'local_target_v', 'local_target_q', 'regulating', 'regulation_mode',
                                     'regulation_value', 'regulated_element_id',
                                     'p', 'q', 'i', 'voltage_level_id', 'bus_id', 'connected'],
                            data=[['', 9999.99, -9999.99, -9999.99, 9999.99, 'MIN_MAX', 9999.99, 9999.99, nan, 9999.99,
                                   False, '', nan, 'BAT', -605, -225, nan, 'VLBAT', 'VLBAT_0', True],
                                  ['', 200, -200, nan, nan, 'CURVE', 100, 200, nan, 200,
                                   False, '', nan, 'BAT2', -605, -225, nan, 'VLBAT', 'VLBAT_0', True]])
    pd.testing.assert_frame_equal(expected, n.get_batteries(), check_dtype=False)
    n.update_batteries(pd.DataFrame(index=['BAT2'], columns=['target_p', 'local_target_q'], data=[[50, 100]]))
    n.update_batteries(pd.DataFrame(index=['BAT'], columns=['min_q', 'max_q'], data=[[-500, 500]]))
    expected = pd.DataFrame(index=pd.Series(name='id', data=['BAT', 'BAT2']),
                            columns=['name', 'max_p', 'min_p', 'min_q', 'max_q', 'reactive_limits_kind', 'target_p',
                                     'target_q', 'local_target_v', 'local_target_q', 'regulating', 'regulation_mode',
                                     'regulation_value', 'regulated_element_id',
                                     'p', 'q', 'i', 'voltage_level_id', 'bus_id', 'connected'],
                            data=[['', 9999.99, -9999.99, -500, 500, 'MIN_MAX', 9999.99, 9999.99, nan, 9999.99,
                                   False, '', nan, 'BAT', -605, -225, nan, 'VLBAT', 'VLBAT_0', True],
                                  ['', 200, -200, nan, nan, 'CURVE', 50, 100, nan, 100,
                                   False, '', nan, 'BAT2', -605, -225, nan, 'VLBAT', 'VLBAT_0', True]])
    pd.testing.assert_frame_equal(expected, n.get_batteries(), check_dtype=False)


def test_shunt():
    n = pp.network.create_four_substations_node_breaker_network()
    df = n.get_shunt_compensators(all_attributes=True)
    assert not df['fictitious']['SHUNT']
    expected = pd.DataFrame(index=pd.Series(name='id', data=['SHUNT']),
                            columns=['name', 'g', 'b', 'model_type', 'max_section_count', 'section_count', 'solved_section_count',
                                     'voltage_regulation_on', 'target_v', 'local_target_v', 'regulating', 'regulation_mode',
                                     'regulation_value', 'regulated_element_id', 'target_deadband', 'regulating_bus_id',
                                     'p', 'q', 'i', 'voltage_level_id', 'bus_id', 'connected'],
                            data=[['', 0.0, -0.012, 'LINEAR', 1, 1, nan, False, nan, nan, False, '', nan,
                                   'SHUNT', nan, 'S1VL2_0', nan, 1920, nan, 'S1VL2', 'S1VL2_0', True]])
    pd.testing.assert_frame_equal(expected, n.get_shunt_compensators(), check_dtype=False)
    n.update_shunt_compensators(
        pd.DataFrame(index=['SHUNT'],
                     columns=['q', 'section_count', 'local_target_v', 'target_deadband',
                              'connected'],
                     data=[[1900, 0, 50, 3, False]]))
    n.update_shunt_compensators(
        pd.DataFrame(index=['SHUNT'],
                     columns=['regulation_mode', 'regulating'],
                     data=[['VOLTAGE', True]]))
    expected = pd.DataFrame(index=pd.Series(name='id', data=['SHUNT']),
                            columns=['name', 'g', 'b', 'model_type', 'max_section_count', 'section_count', 'solved_section_count',
                                     'voltage_regulation_on', 'target_v', 'local_target_v', 'regulating', 'regulation_mode',
                                     'regulation_value', 'regulated_element_id', 'target_deadband', 'regulating_bus_id',
                                     'p', 'q', 'i', 'voltage_level_id', 'bus_id', 'connected'],
                            data=[['', 0.0, 0.0, 'LINEAR', 1, 0, nan, True, 50, 50, True, 'VOLTAGE', nan,
                                   'SHUNT', 3, '', nan, 1900, nan, 'S1VL2', '', False]])
    pd.testing.assert_frame_equal(expected, n.get_shunt_compensators(), check_dtype=False)
    shunts = n.get_shunt_compensators(attributes=['bus_breaker_bus_id', 'node'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['SHUNT']),
        columns=['bus_breaker_bus_id', 'node'],
        data=[['S1VL2_19', 19]])
    pd.testing.assert_frame_equal(expected, shunts, check_dtype=False, atol=1e-2)



def test_deprecated_shunt_compensator():
    deprecated_columns = ['voltage_regulation_on', 'target_v']
    n = pp.network.create_four_substations_node_breaker_network()
    with pytest.warns(DeprecationWarning) as record:
        n.get_shunt_compensators(all_attributes=True)
    assert len(record) == 2
    for i in range(len(record)):
        assert deprecated_columns[i] in record[i].message.args[0]
    with pytest.warns(DeprecationWarning) as record_update:
        n.update_shunt_compensators(id='SHUNT', voltage_regulation_on=False, target_v=1)
    assert len(record_update) == 2
    for i in range(len(record_update)):
        assert deprecated_columns[i] in record_update[i].message.args[0]


def test_3_windings_transformers():
    n = util.create_three_windings_transformer_network()
    expected = pd.DataFrame(index=pd.Series(name='id', data=['3WT']),
                            columns=['name', 'rated_u0', 'r1', 'x1', 'g1', 'b1', 'rated_u1', 'rated_s1',
                                     'ratio_tap_position1', 'phase_tap_position1', 'p1', 'q1', 'i1',
                                     'voltage_level1_id', 'bus1_id', 'connected1', 'r2', 'x2', 'g2', 'b2',
                                     'rated_u2', 'rated_s2', 'ratio_tap_position2', 'phase_tap_position2', 'p2',
                                     'q2', 'i2', 'voltage_level2_id', 'bus2_id', 'connected2', 'r3', 'x3', 'g3',
                                     'b3', 'rated_u3', 'rated_s3', 'ratio_tap_position3', 'phase_tap_position3',
                                     'p3', 'q3', 'i3', 'voltage_level3_id', 'bus3_id', 'connected3'],
                            data=[['', 132, 17.424, 1.7424, 0.00573921, 0.000573921, 132, nan, -99999, -99999, nan,
                                   nan,
                                   nan, 'VL_132', 'VL_132_0', True, 1.089, 0.1089, 0, 0, 33, nan, 2, -99999, nan,
                                   nan, nan, 'VL_33', 'VL_33_0', True, 0.121, 0.0121, 0, 0, 11, nan, 0, -99999, nan,
                                   nan, nan, 'VL_11', 'VL_11_0', True]])
    pd.testing.assert_frame_equal(expected, n.get_3_windings_transformers(), check_dtype=False)
    t3wt = n.get_3_windings_transformers(
        attributes=['bus_breaker_bus1_id', 'node1', 'bus_breaker_bus2_id', 'node2', 'bus_breaker_bus3_id', 'node3'])
    expected = pd.DataFrame(
        index=pd.Series(name='id', data=['3WT']),
        columns=['bus_breaker_bus1_id', 'node1', 'bus_breaker_bus2_id', 'node2', 'bus_breaker_bus3_id', 'node3'],
        data=[['BUS_132', -1, 'BUS_33', -1, 'BUS_11', -1]])
    pd.testing.assert_frame_equal(expected, t3wt, check_dtype=False, atol=1e-2)
    df = n.get_3_windings_transformers(all_attributes=True)
    assert not df['fictitious']['3WT']
    # test update
    n.update_3_windings_transformers(id='3WT', r1=20, x1=2, g1=0.008, b1=0.0007, rated_u1=125, rated_s1=10,
                                     ratio_tap_position1=1, phase_tap_position1=1, r2=22, x2=1, g2=0.009, b2=0.0009,
                                     rated_u2=127, rated_s2=11,
                                     ratio_tap_position2=1, phase_tap_position2=1, r3=24, x3=3, g3=0.01, b3=0.001,
                                     rated_u3=129, rated_s3=12,
                                     ratio_tap_position3=2, phase_tap_position3=1, connected3=False, fictitious=True)
    t3wt = n.get_3_windings_transformers(all_attributes=True).loc['3WT']
    assert 20 == t3wt.r1
    assert 2 == t3wt.x1
    assert 0.008 == t3wt.g1
    assert 0.0007 == t3wt.b1
    assert 125 == t3wt.rated_u1
    assert 10 == t3wt.rated_s1
    assert -99999 == t3wt.ratio_tap_position1
    assert -99999 == t3wt.phase_tap_position1
    assert 22 == t3wt.r2
    assert 1 == t3wt.x2
    assert 0.009 == t3wt.g2
    assert 0.0009 == t3wt.b2
    assert 127 == t3wt.rated_u2
    assert 11 == t3wt.rated_s2
    assert 1 == t3wt.ratio_tap_position2
    assert -99999 == t3wt.phase_tap_position2
    assert 24 == t3wt.r3
    assert 3 == t3wt.x3
    assert 0.01 == t3wt.g3
    assert 0.001 == t3wt.b3
    assert 129 == t3wt.rated_u3
    assert 12 == t3wt.rated_s3
    assert 2 == t3wt.ratio_tap_position3
    assert -99999 == t3wt.phase_tap_position3
    assert not t3wt.connected3
    assert t3wt.fictitious


def test_busbar_sections():
    n = pp.network.create_four_substations_node_breaker_network()
    expected = pd.DataFrame(index=pd.Series(name='id',
                                            data=['S1VL1_BBS', 'S1VL2_BBS1', 'S1VL2_BBS2', 'S2VL1_BBS', 'S3VL1_BBS',
                                                  'S4VL1_BBS']),
                            columns=['name', 'v', 'angle', 'voltage_level_id', 'bus_id', 'connected'],
                            data=[['S1VL1_BBS', 224.6139, 2.2822, 'S1VL1', 'S1VL1_0', True],
                                  ['S1VL2_BBS1', 400.0000, 0.0000, 'S1VL2', 'S1VL2_0', True],
                                  ['S1VL2_BBS2', 400.0000, 0.0000, 'S1VL2', 'S1VL2_0', True],
                                  ['S2VL1_BBS', 408.8470, 0.7347, 'S2VL1', 'S2VL1_0', True],
                                  ['S3VL1_BBS', 400.0000, 0.0000, 'S3VL1', 'S3VL1_0', True],
                                  ['S4VL1_BBS', 400.0000, -1.1259, 'S4VL1', 'S4VL1_0', True]])
    pd.testing.assert_frame_equal(expected, n.get_busbar_sections(), check_dtype=False)

    n.update_busbar_sections(
        pd.DataFrame(index=['S1VL1_BBS'],
                     columns=['fictitious'],
                     data=[[True]]))
    expected = pd.DataFrame(index=pd.Series(name='id',
                                            data=['S1VL1_BBS', 'S1VL2_BBS1', 'S1VL2_BBS2', 'S2VL1_BBS', 'S3VL1_BBS',
                                                  'S4VL1_BBS']),
                            columns=['name', 'v', 'angle', 'voltage_level_id', 'bus_id', 'bus_breaker_bus_id', 'node',
                                     'connected', 'fictitious'],
                            data=[['S1VL1_BBS', 224.6139, 2.2822, 'S1VL1', 'S1VL1_0', 'S1VL1_0', 0, True, True],
                                  ['S1VL2_BBS1', 400.0000, 0.0000, 'S1VL2', 'S1VL2_0', 'S1VL2_0', 0, True, False],
                                  ['S1VL2_BBS2', 400.0000, 0.0000, 'S1VL2', 'S1VL2_0', 'S1VL2_1', 1, True, False],
                                  ['S2VL1_BBS', 408.8470, 0.7347, 'S2VL1', 'S2VL1_0', 'S2VL1_0', 0, True, False],
                                  ['S3VL1_BBS', 400.0000, 0.0000, 'S3VL1', 'S3VL1_0', 'S3VL1_0', 0, True, False],
                                  ['S4VL1_BBS', 400.0000, -1.1259, 'S4VL1', 'S4VL1_0', 'S4VL1_0', 0, True, False]])
    pd.testing.assert_frame_equal(expected, n.get_busbar_sections(all_attributes=True), check_dtype=False)


def test_non_linear_shunt():
    n = util.create_non_linear_shunt_network()
    non_linear_shunt_sections = n.get_non_linear_shunt_compensator_sections()
    pd.testing.assert_series_equal(non_linear_shunt_sections.loc[('SHUNT', 1)],
                                   pd.Series(data={'g': 0.0, 'b': 0.00001},
                                             name=('SHUNT', 1)), check_dtype=False)
    pd.testing.assert_series_equal(non_linear_shunt_sections.loc[('SHUNT', 2)],
                                   pd.Series(data={'g': 0.3, 'b': 0.0200},
                                             name=('SHUNT', 2)), check_dtype=False)
    update = pd.DataFrame(index=pd.MultiIndex.from_tuples([('SHUNT', 1), ('SHUNT', 2)], names=['id', 'section']),
                          columns=['g', 'b'],
                          data=[[0.1, 0.00002],
                                [0.4, 0.03]])
    n.update_non_linear_shunt_compensator_sections(update)
    non_linear_shunt_sections = n.get_non_linear_shunt_compensator_sections()
    pd.testing.assert_series_equal(non_linear_shunt_sections.loc[('SHUNT', 1)],
                                   pd.Series(data={'g': 0.1, 'b': 0.00002},
                                             name=('SHUNT', 1)), check_dtype=False)
    pd.testing.assert_series_equal(non_linear_shunt_sections.loc[('SHUNT', 2)],
                                   pd.Series(data={'g': 0.4, 'b': 0.03},
                                             name=('SHUNT', 2)), check_dtype=False)


def test_voltage_levels():
    n = pp.network.create_eurostag_tutorial_example1_network()
    df = n.get_voltage_levels(all_attributes=True)
    assert not df['fictitious']['VLGEN']
    expected = pd.DataFrame(index=pd.Series(name='id',
                                            data=['VLGEN', 'VLHV1', 'VLHV2', 'VLLOAD']),
                            columns=['name', 'substation_id', 'nominal_v', 'high_voltage_limit',
                                     'low_voltage_limit'],
                            data=[['', 'P1', 24, nan, nan],
                                  ['', 'P1', 380, 500, 400],
                                  ['', 'P2', 380, 500, 300],
                                  ['', 'P2', 150, nan, nan]])
    pd.testing.assert_frame_equal(expected, n.get_voltage_levels(), check_dtype=False)
    n.update_voltage_levels(id=['VLGEN', 'VLLOAD'], nominal_v=[25, 151], high_voltage_limit=[50, 175],
                            low_voltage_limit=[20, 125])
    expected = pd.DataFrame(index=pd.Series(name='id',
                                            data=['VLGEN', 'VLHV1', 'VLHV2', 'VLLOAD']),
                            columns=['name', 'substation_id', 'nominal_v', 'high_voltage_limit',
                                     'low_voltage_limit'],
                            data=[['', 'P1', 25, 50, 20],
                                  ['', 'P1', 380, 500, 400],
                                  ['', 'P2', 380, 500, 300],
                                  ['', 'P2', 151, 175, 125]])
    pd.testing.assert_frame_equal(expected, n.get_voltage_levels(), check_dtype=False)


def test_update_non_linear_shunt_with_keywords():
    n = util.create_non_linear_shunt_network()
    n.update_non_linear_shunt_compensator_sections(id='SHUNT', section=1, g=0.2, b=0.000001)
    n.update_non_linear_shunt_compensator_sections(id='SHUNT', section=2, g=0.3, b=0.000002)
    sections = n.get_non_linear_shunt_compensator_sections()
    assert 0.2 == sections.loc['SHUNT', 1]['g']
    assert 0.000001 == sections.loc['SHUNT', 1]['b']
    assert 0.3 == sections.loc['SHUNT', 2]['g']
    assert 0.000002 == sections.loc['SHUNT', 2]['b']


def test_update_non_linear_shunt_wrong_section():
    n = util.create_non_linear_shunt_network()
    with pytest.raises(PyPowsyblError) as exc:
        n.update_non_linear_shunt_compensator_sections(id='SHUNT', section=0, g=0.2, b=0.000001)
    assert exc.match('Section number must be between 1 and 2, inclusive')
    with pytest.raises(PyPowsyblError) as exc:
        n.update_non_linear_shunt_compensator_sections(id='SHUNT', section=3, g=0.2, b=0.000001)
    assert exc.match('Section number must be between 1 and 2, inclusive')


def test_update_generators_with_keywords():
    n = pp.network.create_four_substations_node_breaker_network()
    n.update_generators(id=['GTH1', 'GTH2'], target_p=[200, 300])
    assert [200, 300] == n.get_generators().loc[['GTH1', 'GTH2'], 'target_p'].to_list()


def test_update_generators_minax_reactive_limits():
    n = pp.network.create_micro_grid_be_network()
    generators = n.get_generators()
    gen_with_min_max_reactive_limits = '550ebe0d-f2b2-48c1-991f-cebea43a21aa'
    assert 'MIN_MAX' == generators['reactive_limits_kind'][gen_with_min_max_reactive_limits]
    assert -200.0 == generators['min_q'][gen_with_min_max_reactive_limits]
    assert 200.0 == generators['max_q'][gen_with_min_max_reactive_limits]
    n.update_generators(id=[gen_with_min_max_reactive_limits], min_q=[-205], max_q=[205])
    generators = n.get_generators()
    assert 'MIN_MAX' == generators['reactive_limits_kind'][gen_with_min_max_reactive_limits]
    assert -205.0 == generators['min_q'][gen_with_min_max_reactive_limits]
    assert 205.0 == generators['max_q'][gen_with_min_max_reactive_limits]
    gen_with_curve_reactive_limits = '3a3b27be-b18b-4385-b557-6735d733baf0'
    with pytest.raises(PyPowsyblError):
        n.update_generators(id=[gen_with_curve_reactive_limits], min_q=[-200])


def test_invalid_update_kwargs():
    n = pp.network.create_four_substations_node_breaker_network()

    with pytest.raises(RuntimeError) as context:
        n.update_generators(df=pd.DataFrame(index=['GTH1'], columns=['target_p'], data=[300]),
                            id='GTH1', target_p=300)
    assert 'only one form' in str(context)

    with pytest.raises(ValueError) as context:
        n.update_generators(id=['GTH1', 'GTH2'], target_p=100)
    assert 'same size' in str(context)

    with pytest.raises(ValueError) as context:
        n.update_generators(id=np.array(0, ndmin=3))
    assert 'dimensions' in str(context)


def test_create_network():
    n = pp.network.create_ieee9()
    assert 'ieee9cdf' == n.id
    n = pp.network.create_ieee30()
    assert 'ieee30cdf' == n.id
    n = pp.network.create_ieee57()
    assert 'ieee57cdf' == n.id
    n = pp.network.create_ieee118()
    assert 'ieee118cdf' == n.id


def test_node_breaker_view():
    n = pp.network.create_four_substations_node_breaker_network()
    topology = n.get_node_breaker_topology('S4VL1')
    switches = topology.switches
    nodes = topology.nodes
    assert 6 == len(switches)
    assert 'S4VL1_BBS_LINES3S4_DISCONNECTOR' == switches.loc['S4VL1_BBS_LINES3S4_DISCONNECTOR']['name']
    assert 'DISCONNECTOR' == switches.loc['S4VL1_BBS_LINES3S4_DISCONNECTOR']['kind']
    assert not switches.loc['S4VL1_BBS_LINES3S4_DISCONNECTOR']['open']
    assert 0 == switches.loc['S4VL1_BBS_LINES3S4_DISCONNECTOR']['node1']
    assert 5 == switches.loc['S4VL1_BBS_LINES3S4_DISCONNECTOR']['node2']
    assert 7 == len(nodes)
    assert 'S4VL1_BBS' == nodes.iloc[0]['connectable_id']
    assert 'BUSBAR_SECTION' == nodes.iloc[0]['connectable_type']
    assert topology.internal_connections.empty

    with pytest.raises(PyPowsyblError) as exc:
        n.get_node_breaker_topology('wrongVL')
    assert "Voltage level \'wrongVL\' does not exist." in str(exc)


def test_graph():
    n = pp.network.create_four_substations_node_breaker_network()
    network_topology = n.get_node_breaker_topology('S4VL1')
    graph = network_topology.create_graph()
    assert 7 == len(graph.nodes)
    assert [0, 1, 2, 3, 4, 5, 6] == list(graph.nodes)
    assert {'connectable_id': 'S4VL1_BBS', 'connectable_type': 'BUSBAR_SECTION'} == graph.nodes[0]
    assert [(0, 5), (0, 1), (0, 3), (1, 2), (3, 4), (5, 6)] == list(graph.edges)
    assert {'id': 'S4VL1_BBS_LINES3S4_DISCONNECTOR',
            'kind': 'DISCONNECTOR',
            'name': 'S4VL1_BBS_LINES3S4_DISCONNECTOR',
            'open': False,
            'retained': False} == graph.edges[0, 5]


@unittest.skip("plot graph skipping")
def test_node_breaker_view_draw_graph():
    n = pp.network.create_four_substations_node_breaker_network()
    network_topology = n.get_node_breaker_topology('S4VL1')
    graph = network_topology.create_graph()
    nx.draw_shell(graph, with_labels=True)
    plt.show()


def test_network_merge():
    be = pp.network.create_micro_grid_be_network()
    assert 6 == len(be.get_voltage_levels())
    nl = pp.network.create_micro_grid_nl_network()
    assert 4 == len(nl.get_voltage_levels())
    be.merge(nl)
    merge = be
    assert 10 == len(merge.get_voltage_levels())
    sub_networks = merge.get_sub_networks()
    expected_sub_networks = pd.DataFrame(index=pd.Series(name='id',
                                                         data=['urn:uuid:d400c631-75a0-4c30-8aed-832b0d282e73',
                                                               'urn:uuid:77b55f87-fc1e-4046-9599-6c6b4f991a86']))
    pd.testing.assert_frame_equal(expected_sub_networks, sub_networks, check_dtype=False)
    be_from_merge = merge.get_sub_network('urn:uuid:d400c631-75a0-4c30-8aed-832b0d282e73')
    assert 6 == len(be_from_merge.get_voltage_levels())
    nl_from_merge = merge.get_sub_network('urn:uuid:77b55f87-fc1e-4046-9599-6c6b4f991a86')
    assert 4 == len(nl_from_merge.get_voltage_levels())
    be_from_merge.detach()
    assert 6 == len(be_from_merge.get_voltage_levels())
    assert 4 == len(merge.get_voltage_levels())  # only remain NL in the merge
    sub_networks = merge.get_sub_networks()
    expected_sub_networks = pd.DataFrame(index=pd.Series(name='id',
                                                         data=['urn:uuid:77b55f87-fc1e-4046-9599-6c6b4f991a86']))
    pd.testing.assert_frame_equal(expected_sub_networks, sub_networks, check_dtype=False)
    nl_from_merge.detach()
    assert 4 == len(nl_from_merge.get_voltage_levels())
    assert 0 == len(merge.get_voltage_levels())  # merge is empty


def test_network_flatten():
    be = pp.network.create_micro_grid_be_network()
    assert 6 == len(be.get_voltage_levels())
    nl = pp.network.create_micro_grid_nl_network()
    assert 4 == len(nl.get_voltage_levels())
    be.merge(nl)
    merge = be
    assert 10 == len(merge.get_voltage_levels())
    sub_networks = merge.get_sub_networks()
    expected_sub_networks = pd.DataFrame(
        index=pd.Series(
            name="id",
            data=[
                "urn:uuid:d400c631-75a0-4c30-8aed-832b0d282e73",
                "urn:uuid:77b55f87-fc1e-4046-9599-6c6b4f991a86",
            ],
        )
    )
    pd.testing.assert_frame_equal(expected_sub_networks, sub_networks, check_dtype=False)
    assert 2 == len(merge.get_sub_networks())
    merge.flatten()
    assert 0 == len(merge.get_sub_networks())
    assert 10 == len(merge.get_voltage_levels())


def test_linear_shunt_compensator_sections():
    n = pp.network.create_four_substations_node_breaker_network()
    expected = pd.DataFrame(index=pd.Series(name='id',
                                            data=['SHUNT']),
                            columns=['g_per_section', 'b_per_section', 'max_section_count'],
                            data=[[nan, -0.012, 1]])
    pd.testing.assert_frame_equal(expected, n.get_linear_shunt_compensator_sections(), check_dtype=False)
    n.update_linear_shunt_compensator_sections(
        pd.DataFrame(index=['SHUNT'],
                     columns=['g_per_section', 'b_per_section', 'max_section_count'],
                     data=[[0.14, -0.01, 4]]))
    expected = pd.DataFrame(index=pd.Series(name='id',
                                            data=['SHUNT']),
                            columns=['g_per_section', 'b_per_section', 'max_section_count'],
                            data=[[0.14, -0.01, 4]])
    pd.testing.assert_frame_equal(expected, n.get_linear_shunt_compensator_sections(), check_dtype=False)
    n.update_linear_shunt_compensator_sections(id='SHUNT', g_per_section=0.15, b_per_section=-0.02)
    assert 0.15 == n.get_linear_shunt_compensator_sections().loc['SHUNT']['g_per_section']
    assert -0.02 == n.get_linear_shunt_compensator_sections().loc['SHUNT']['b_per_section']


def test_bus_breaker_view():
    n = pp.network.create_four_substations_node_breaker_network()
    n.update_switches(pd.DataFrame(index=['S1VL2_COUPLER'], data={'open': [True]}))
    topology = n.get_bus_breaker_topology('S1VL2')
    switches = topology.switches
    buses = topology.buses
    elements = topology.elements
    expected_switches = pd.DataFrame(index=pd.Series(name='id',
                                                     data=['S1VL2_TWT_BREAKER', 'S1VL2_VSC1_BREAKER',
                                                           'S1VL2_GH1_BREAKER', 'S1VL2_GH2_BREAKER',
                                                           'S1VL2_GH3_BREAKER', 'S1VL2_LD2_BREAKER',
                                                           'S1VL2_LD3_BREAKER', 'S1VL2_LD4_BREAKER',
                                                           'S1VL2_SHUNT_BREAKER', 'S1VL2_LCC1_BREAKER',
                                                           'S1VL2_COUPLER']),
                                     columns=['kind', 'open', 'bus1_id', 'bus2_id'],
                                     data=[['BREAKER', False, 'S1VL2_0', 'S1VL2_3'],
                                           ['BREAKER', False, 'S1VL2_1', 'S1VL2_5'],
                                           ['BREAKER', False, 'S1VL2_0', 'S1VL2_7'],
                                           ['BREAKER', False, 'S1VL2_0', 'S1VL2_9'],
                                           ['BREAKER', False, 'S1VL2_0', 'S1VL2_11'],
                                           ['BREAKER', False, 'S1VL2_1', 'S1VL2_13'],
                                           ['BREAKER', False, 'S1VL2_1', 'S1VL2_15'],
                                           ['BREAKER', False, 'S1VL2_1', 'S1VL2_17'],
                                           ['BREAKER', False, 'S1VL2_0', 'S1VL2_19'],
                                           ['BREAKER', False, 'S1VL2_1', 'S1VL2_21'],
                                           ['BREAKER', True, 'S1VL2_0', 'S1VL2_1']])
    expected_buses = pd.DataFrame(index=pd.Series(name='id',
                                                  data=['S1VL2_0', 'S1VL2_1', 'S1VL2_3', 'S1VL2_5', 'S1VL2_7',
                                                        'S1VL2_9', 'S1VL2_11', 'S1VL2_13', 'S1VL2_15', 'S1VL2_17',
                                                        'S1VL2_19', 'S1VL2_21']),
                                  columns=['name', 'bus_id'],
                                  data=[['', 'S1VL2_0'], ['', 'S1VL2_1'], ['', 'S1VL2_0'], ['', 'S1VL2_1'],
                                        ['', 'S1VL2_0'], ['', 'S1VL2_0'], ['', 'S1VL2_0'], ['', 'S1VL2_1'],
                                        ['', 'S1VL2_1'], ['', 'S1VL2_1'], ['', 'S1VL2_0'], ['', 'S1VL2_1']])

    expected_elements = pd.DataFrame.from_records(index='id', columns=['id', 'type', 'bus_id', 'side'],
                                                  data=[
                                                      ('S1VL2_BBS1', 'BUSBAR_SECTION', 'S1VL2_0', ''),
                                                      ('S1VL2_BBS2', 'BUSBAR_SECTION', 'S1VL2_1', ''),
                                                      ('TWT', 'TWO_WINDINGS_TRANSFORMER', 'S1VL2_3', 'TWO'),
                                                      ('VSC1', 'HVDC_CONVERTER_STATION', 'S1VL2_5', ''),
                                                      ('GH1', 'GENERATOR', 'S1VL2_7', ''),
                                                      ('GH2', 'GENERATOR', 'S1VL2_9', ''),
                                                      ('GH3', 'GENERATOR', 'S1VL2_11', ''),
                                                      ('LD2', 'LOAD', 'S1VL2_13', ''),
                                                      ('LD3', 'LOAD', 'S1VL2_15', ''),
                                                      ('LD4', 'LOAD', 'S1VL2_17', ''),
                                                      ('SHUNT', 'SHUNT_COMPENSATOR', 'S1VL2_19', ''),
                                                      ('LCC1', 'HVDC_CONVERTER_STATION', 'S1VL2_21', ''),
                                                  ])
    pd.testing.assert_frame_equal(expected_switches, switches, check_dtype=False)
    pd.testing.assert_frame_equal(expected_buses, buses, check_dtype=False)
    pd.testing.assert_frame_equal(expected_elements, elements, check_dtype=False)


def test_switch_flows():
    # The idea behind this test case is to compare the switch flow over a single switch against a variant that "manually"
    # computes the switch flow: We first compute a loadflow on a copy of the grid, then open the coupler and use powsybl's
    # bus/branch functionality to locate the elements on each side of the coupler. The summed injections on these should
    # match the computed flows over the closed coupler, as the loadflow was not recomputed after opening the coupler.
    network = pp.network.create_four_substations_node_breaker_network()
    pp.loadflow.run_ac(network)
    # This is the default openloadflow parameter for active power mismatch -> we can not expect better.
    maxActivePowerMismatch = 1e-2

    switch_flows = network.get_switch_flows('S1VL2_COUPLER')
    flow = switch_flows.loc['S1VL2_COUPLER']
    assert list(switch_flows.columns) == ['p', 'q', 'first_parallel_switch_id']
    assert flow['first_parallel_switch_id'] is None


    topology_network = pp.network.create_four_substations_node_breaker_network()
    pp.loadflow.run_ac(topology_network)
    topology_network.update_switches(id='S1VL2_COUPLER', open=True)
    topology = topology_network.get_bus_breaker_topology('S1VL2')
    coupler = topology.switches.loc['S1VL2_COUPLER']

    graph = nx.Graph()
    graph.add_nodes_from(topology.buses.index)
    for switch_id, switch in topology.switches.iterrows():
        if switch_id == 'S1VL2_COUPLER' or switch['open']:
            continue
        graph.add_edge(switch['bus1_id'], switch['bus2_id'])

    side1_buses = nx.node_connected_component(graph, coupler['bus1_id'])
    side2_buses = nx.node_connected_component(graph, coupler['bus2_id'])
    assert side1_buses.isdisjoint(side2_buses)

    elements = topology.elements
    side1_elements = elements[elements['bus_id'].isin(side1_buses)]

    branches = topology_network.get_branches(attributes=['p1', 'q1', 'p2', 'q2'])
    injections = topology_network.get_injections(attributes=['p', 'q'])

    def sum_side_flows(side_elements: pd.DataFrame) -> tuple[float, float]:
        active_power = 0.0
        reactive_power = 0.0
        for element_id, row in side_elements.iterrows():
            if row['type'] == 'BUSBAR_SECTION':
                continue
            if element_id in branches.index:
                side = row['side']
                if side == 'ONE':
                    active_power += branches.at[element_id, 'p1']
                    reactive_power += branches.at[element_id, 'q1']
                else:
                    active_power += branches.at[element_id, 'p2']
                    reactive_power += branches.at[element_id, 'q2']
            else:
                active_power += injections.at[element_id, 'p']
                reactive_power += injections.at[element_id, 'q']
        return active_power, reactive_power

    side1_flow = sum_side_flows(side1_elements)

    assert flow['p'] == pytest.approx(-side1_flow[0], abs=maxActivePowerMismatch)
    assert flow['q'] == pytest.approx(-side1_flow[1], abs=maxActivePowerMismatch)


def test_switch_flows_parallel_switches_node_breaker():
    reference_network = pp.network.create_four_substations_node_breaker_network()
    pp.loadflow.run_ac(reference_network)
    reference = reference_network.get_switch_flows('S1VL2_COUPLER').loc['S1VL2_COUPLER']

    # Add a second closed breaker between the same nodes as S1VL2_COUPLER (22 and 23)
    network = pp.network.create_four_substations_node_breaker_network()
    network.create_switches(id='S1VL2_COUPLER_PAR', kind='BREAKER', voltage_level_id='S1VL2',
                            node1=22, node2=23, open=False, retained=True)
    pp.loadflow.run_ac(network)
    flows = network.get_switch_flows(['S1VL2_COUPLER', 'S1VL2_COUPLER_PAR', 'S1VL2_SHUNT_BREAKER'])

    assert list(flows.columns) == ['p', 'q', 'first_parallel_switch_id']
    assert flows.at['S1VL2_COUPLER', 'first_parallel_switch_id'] == 'S1VL2_COUPLER_PAR'
    assert flows.at['S1VL2_COUPLER_PAR', 'first_parallel_switch_id'] == 'S1VL2_COUPLER'
    assert flows.at['S1VL2_SHUNT_BREAKER', 'first_parallel_switch_id'] is None
    # The cut flow is allocated to one of the parallel switches, the sum will match.
    assert flows.at['S1VL2_COUPLER', 'p'] + flows.at['S1VL2_COUPLER_PAR', 'p'] == pytest.approx(reference['p'], abs=1e-6)
    assert flows.at['S1VL2_COUPLER', 'q'] + flows.at['S1VL2_COUPLER_PAR', 'q'] == pytest.approx(reference['q'], abs=1e-6)


def test_outage_groups_types():
    network = pp.network.create_four_substations_node_breaker_network()
    element_ids = ('S4VL1_BBS', 'LD6')

    outage_groups = network.get_outage_groups(element_ids=element_ids)

    assert isinstance(outage_groups, dict)
    assert all(isinstance(group_id, str) for group_id in outage_groups)
    assert set(outage_groups) == set(element_ids)
    assert all(isinstance(outage_group, list) for outage_group in outage_groups.values())
    assert all(isinstance(equipment_id, str)
               for outage_group in outage_groups.values()
               for equipment_id in outage_group)

    # a single element id may be passed as a string
    assert network.get_outage_groups(element_ids='LD6') == {'LD6': outage_groups['LD6']}


def test_bus_breaker_view_buses():
    n = pp.network.create_eurostag_tutorial_example1_network()
    buses = n.get_bus_breaker_view_buses()
    expected_buses = pd.DataFrame(
        index=pd.Series(name='id', data=['NGEN', 'NHV1', 'NHV2', 'NLOAD']),
        columns=['name', 'v_mag', 'v_angle', 'connected_component', 'synchronous_component',
                 'voltage_level_id', 'bus_id'],
        data=[['', nan, nan, 0, 0, 'VLGEN', 'VLGEN_0'],
              ['', 380, nan, 0, 0, 'VLHV1', 'VLHV1_0'],
              ['', 380, nan, 0, 0, 'VLHV2', 'VLHV2_0'],
              ['', nan, nan, 0, 0, 'VLLOAD', 'VLLOAD_0']])
    pd.testing.assert_frame_equal(expected_buses, buses, check_dtype=False)


def test_set_bus_breaker_bus_id():
    n = pp.network.create_eurostag_tutorial_example1_network()
    n.create_buses(id='B1', voltage_level_id='VLLOAD')
    n.create_switches(id='S1', voltage_level_id='VLLOAD', bus1_id='NLOAD', bus2_id='B1')
    n.update_loads(id='LOAD', bus_breaker_bus_id='B1')
    loads = n.get_loads(attributes=['bus_breaker_bus_id'])
    expected_loads = pd.DataFrame(
        index=pd.Series(name='id', data=['LOAD']),
        columns=['bus_breaker_bus_id'],
        data=[['B1']])
    pd.testing.assert_frame_equal(expected_loads, loads, check_dtype=False)

    # try on a node/breaker one
    n = pp.network.create_four_substations_node_breaker_network()
    with pytest.raises(PyPowsyblError) as e:
        n.update_loads(id='LD1', bus_breaker_bus_id='S1VL1_0')
    assert "Not supported in a node/breaker topology" in str(e) # this is expected


def test_injection_set_bus_breaker_bus_id():
    n = pp.network.create_eurostag_tutorial_example1_network()
    n.create_buses(id='B1', voltage_level_id='VLLOAD')
    n.create_switches(id='S1', voltage_level_id='VLLOAD', bus1_id='NLOAD', bus2_id='B1')
    n.update_injections(id='LOAD', bus_breaker_bus_id='B1', connected=True)
    loads = n.get_loads(attributes=['bus_breaker_bus_id', 'connected'])
    expected_loads = pd.DataFrame(
        index=pd.Series(name='id', data=['LOAD']),
        columns=['bus_breaker_bus_id', 'connected'],
        data=[['B1', True]])
    pd.testing.assert_frame_equal(expected_loads, loads, check_dtype=False)


def test_branch_set_bus_breaker_bus_id():
    n = pp.network.create_eurostag_tutorial_example1_network()
    n.create_buses(id='B1', voltage_level_id='VLHV1')
    n.create_switches(id='S1', voltage_level_id='VLHV1', bus1_id='NHV1', bus2_id='B1')
    n.update_branches(id='NHV1_NHV2_1', bus_breaker_bus1_id='B1', connected1=False)
    lines = n.get_lines(attributes=['bus_breaker_bus1_id', 'bus_breaker_bus2_id', 'connected1', 'connected2'])
    expected_lines = pd.DataFrame(
        index=pd.Series(name='id', data=['NHV1_NHV2_1', 'NHV1_NHV2_2']),
        columns=['bus_breaker_bus1_id', 'bus_breaker_bus2_id', 'connected1', 'connected2'],
        data=[['B1', 'NHV2', False, True], ['NHV1', 'NHV2', True, True]])
    pd.testing.assert_frame_equal(expected_lines, lines, check_dtype=False)


def test_bb_topology_with_no_bus_view_bus_does_not_throw():
    n = pp.network.create_empty()
    n.create_substations(id='S')
    n.create_voltage_levels(id='VL', substation_id='S', nominal_v=380, topology_kind='NODE_BREAKER')
    n.create_busbar_sections(id='BB', voltage_level_id='VL', node=0)
    n.create_loads(id='L', voltage_level_id='VL', p0=0, q0=0, node=1)
    n.create_switches(id='SW', kind='DISCONNECTOR', voltage_level_id='VL', node1=0, node2=1, open=True)

    # must not throw
    topo = n.get_bus_breaker_topology('VL')
    assert ['VL_0', 'VL_1'] == topo.buses.index.to_list()


def test_not_connected_bus_breaker():
    n = pp.network.create_eurostag_tutorial_example1_network()
    expected = pd.DataFrame.from_records(index='id', data=[{'id': 'NHV1', 'name': '', 'bus_id': 'VLHV1_0'}])
    pd.testing.assert_frame_equal(expected, n.get_bus_breaker_topology('VLHV1').buses, check_dtype=False)
    n.update_lines(id=['NHV1_NHV2_1', 'NHV1_NHV2_2'], connected1=[False, False], connected2=[False, False])
    n.update_2_windings_transformers(id='NGEN_NHV1', connected1=False, connected2=False)

    topo = n.get_bus_breaker_topology('VLHV1')
    bb_bus = topo.buses.loc['NHV1']
    assert '' == bb_bus['name']
    assert '' == bb_bus['bus_id']

    line = topo.elements.loc['NHV1_NHV2_1']
    assert '' == line['bus_id']


def test_graph_busbreakerview():
    n = pp.network.create_four_substations_node_breaker_network()
    network_topology = n.get_bus_breaker_topology('S4VL1')
    graph = network_topology.create_graph()
    assert 4 == len(graph.nodes)
    assert [('S4VL1_0', 'S4VL1_6'), ('S4VL1_0', 'S4VL1_2'), ('S4VL1_0', 'S4VL1_4')] == list(graph.edges)


@unittest.skip("plot graph skipping")
def test_bus_breaker_view_draw_graph():
    n = pp.network.create_four_substations_node_breaker_network()
    network_topology = n.get_bus_breaker_topology('S1VL2')
    graph = network_topology.create_graph()
    nx.draw_shell(graph, with_labels=True)
    plt.show()


def test_bus_breaker_topology_no_connected_terminal():
    n = pp.network.create_empty()
    n.create_substations(id='S')

    n.create_voltage_levels(id='VL1', substation_id='S', nominal_v=380, topology_kind='BUS_BREAKER')
    n.create_buses(id='B1', voltage_level_id='VL1')
    n.create_buses(id='B2', voltage_level_id='VL1')
    n.create_buses(id='B3', voltage_level_id='VL1')
    n.create_loads(id='L1', voltage_level_id='VL1', p0=0, q0=0, bus_id='B1', connectable_bus_id='B1')
    n.create_switches(id='CB1.1', kind='BREAKER', voltage_level_id='VL1', bus1_id='B1', bus2_id='B2', open=False)
    n.create_switches(id='CB1.2', kind='BREAKER', voltage_level_id='VL1', bus1_id='B2', bus2_id='B3', open=True)

    n.create_voltage_levels(id='VL2', substation_id='S', nominal_v=380, topology_kind='NODE_BREAKER')
    n.create_busbar_sections(id='BB', voltage_level_id='VL2', node=0)
    n.create_switches(id='CB2.1', kind='BREAKER', voltage_level_id='VL2', node1=0, node2=1, open=False, retained=True)
    n.create_switches(id='CB2.2', kind='BREAKER', voltage_level_id='VL2', node1=1, node2=2, open=True, retained=True)
    n.create_switches(id='SW', kind='DISCONNECTOR', voltage_level_id='VL2', node1=0, node2=3, open=False)
    n.create_loads(id='L2', voltage_level_id='VL2', p0=0, q0=0, node=3)

    topo_vl1 = n.get_bus_breaker_topology('VL1').buses
    assert 'VL1_0' == topo_vl1.loc['B1']['bus_id']
    assert 'VL1_0' == topo_vl1.loc['B2']['bus_id']
    assert '' == topo_vl1.loc['B3']['bus_id']

    topo_vl2 = n.get_bus_breaker_topology('VL2').buses
    assert 'VL2_0' == topo_vl2.loc['VL2_0']['bus_id']
    assert 'VL2_0' == topo_vl2.loc['VL2_1']['bus_id']
    assert '' == topo_vl2.loc['VL2_2']['bus_id']


def test_dataframe_attributes_filtering():
    n = pp.network.create_eurostag_tutorial_example1_network()
    buses_selected_attributes = n.get_buses(attributes=['v_mag', 'voltage_level_id'])
    expected = pd.DataFrame(index=pd.Series(name='id', data=['VLGEN_0', 'VLHV1_0', 'VLHV2_0', 'VLLOAD_0']),
                            columns=['v_mag', 'voltage_level_id'],
                            data=[[nan, 'VLGEN'],
                                  [380, 'VLHV1'],
                                  [380, 'VLHV2'],
                                  [nan, 'VLLOAD']])
    pd.testing.assert_frame_equal(expected, buses_selected_attributes, check_dtype=False)
    buses_default_attributes = n.get_buses(all_attributes=False)
    expected_default_attributes = pd.DataFrame(
        index=pd.Series(name='id', data=['VLGEN_0', 'VLHV1_0', 'VLHV2_0', 'VLLOAD_0']),
        columns=['name', 'v_mag', 'v_angle', 'connected_component', 'synchronous_component',
                 'voltage_level_id'],
        data=[['', nan, nan, 0, 0, 'VLGEN'],
              ['', 380, nan, 0, 0, 'VLHV1'],
              ['', 380, nan, 0, 0, 'VLHV2'],
              ['', nan, nan, 0, 0, 'VLLOAD']])
    pd.testing.assert_frame_equal(expected_default_attributes, buses_default_attributes, check_dtype=False)
    buses_empty = n.get_buses(attributes=[])
    expected_empty = expected_default_attributes[[]]
    assert expected_empty.empty
    assert buses_empty.empty

    buses_all_attributes = n.get_buses(all_attributes=True)
    expected_all_attributes = pd.DataFrame(
        index=pd.Series(name='id', data=['VLGEN_0', 'VLHV1_0', 'VLHV2_0', 'VLLOAD_0']),
        columns=['name', 'v_mag', 'v_angle', 'connected_component', 'synchronous_component',
                 'voltage_level_id', 'fictitious', 'fictitious_p0', 'fictitious_q0'],
        data=[['', nan, nan, 0, 0, 'VLGEN', False, 0, 0],
              ['', 380, nan, 0, 0, 'VLHV1', False, 0, 0],
              ['', 380, nan, 0, 0, 'VLHV2', False, 0, 0],
              ['', nan, nan, 0, 0, 'VLLOAD', False, 0, 0]])
    pd.testing.assert_frame_equal(expected_all_attributes, buses_all_attributes, check_dtype=False)
    with pytest.raises(RuntimeError) as e:
        n.get_buses(all_attributes=True, attributes=['v_mag', 'voltage_level_id'])
    assert "parameters \"all_attributes\" and \"attributes\" are mutually exclusive" in str(e)


def test_metadata():
    meta_gen = pp._pypowsybl.get_network_elements_dataframe_metadata(pp._pypowsybl.ElementType.GENERATOR)
    meta_gen_index_default = [x for x in meta_gen if (x.is_index == True) and (x.is_default == True)]
    assert len(meta_gen_index_default) > 0


def test_dataframe_elements_filtering():
    network_four_subs = pp.network.create_four_substations_node_breaker_network()
    network_micro_grid = pp.network.create_micro_grid_be_network()
    network_eurostag = pp.network.create_eurostag_tutorial_example1_network()
    network_non_linear_shunt = util.create_non_linear_shunt_network()
    network_with_batteries = pp.network.load(str(TEST_DIR.joinpath('battery.xiidm')))

    expected_selection = network_four_subs.get_2_windings_transformers().loc[['TWT']]
    filtered_selection = network_four_subs.get_2_windings_transformers(id='TWT')
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)
    expected_selection = network_micro_grid.get_3_windings_transformers().loc[
        ['84ed55f4-61f5-4d9d-8755-bba7b877a246']]
    filtered_selection = network_micro_grid.get_3_windings_transformers(
        id=['84ed55f4-61f5-4d9d-8755-bba7b877a246'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_micro_grid.get_shunt_compensators().loc[['002b0a40-3957-46db-b84a-30420083558f']]
    filtered_selection = network_micro_grid.get_shunt_compensators(id=['002b0a40-3957-46db-b84a-30420083558f'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_with_batteries.get_batteries().loc[['BAT2']]
    filtered_selection = network_with_batteries.get_batteries(id=['BAT2'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_busbar_sections().loc[['S1VL2_BBS2']]
    filtered_selection = network_four_subs.get_busbar_sections(id=['S1VL2_BBS2'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_buses().loc[['S3VL1_0']]
    filtered_selection = network_four_subs.get_buses(id=['S3VL1_0'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_eurostag.get_generators().loc[['GEN2', 'GEN']]
    filtered_selection = network_eurostag.get_generators(id=['GEN2', 'GEN'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_hvdc_lines().loc[['HVDC2']]
    filtered_selection = network_four_subs.get_hvdc_lines(id=['HVDC2'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_lcc_converter_stations().loc[['LCC2']]
    filtered_selection = network_four_subs.get_lcc_converter_stations(id=['LCC2'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_linear_shunt_compensator_sections().loc[['SHUNT']]
    filtered_selection = network_four_subs.get_linear_shunt_compensator_sections(id=['SHUNT'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_lines().loc[['LINE_S3S4']]
    filtered_selection = network_four_subs.get_lines(id=['LINE_S3S4'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_loads().loc[['LD4']]
    filtered_selection = network_four_subs.get_loads(id=['LD4'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_non_linear_shunt.get_non_linear_shunt_compensator_sections().loc[
        pd.MultiIndex.from_tuples([('SHUNT', 1)], names=['id', 'section'])]
    filtered_selection = network_non_linear_shunt.get_non_linear_shunt_compensator_sections(id=['SHUNT'],
                                                                                            section=[1])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_phase_tap_changer_steps().loc[
        pd.MultiIndex.from_tuples([('TWT', 6)], names=['id', 'position'])]
    filtered_selection = network_four_subs.get_phase_tap_changer_steps(id=['TWT'], position=[6])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_phase_tap_changers().loc[['TWT']]
    filtered_selection = network_four_subs.get_phase_tap_changers(id=['TWT'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_eurostag.get_ratio_tap_changer_steps().loc[
        pd.MultiIndex.from_tuples([('NHV2_NLOAD', 0), ('NHV2_NLOAD', 2)],
                                  names=['id', 'position'])]
    filtered_selection = network_eurostag.get_ratio_tap_changer_steps(id=['NHV2_NLOAD', 'NHV2_NLOAD'],
                                                                      position=[0, 2])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_eurostag.get_ratio_tap_changers().loc[['NHV2_NLOAD']]
    filtered_selection = network_eurostag.get_ratio_tap_changers(id=['NHV2_NLOAD'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_static_var_compensators().loc[['SVC']]
    filtered_selection = network_four_subs.get_static_var_compensators(id=['SVC'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_eurostag.get_substations().loc[['P2']]
    filtered_selection = network_eurostag.get_substations(id=['P2'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_switches().loc[
        ['S1VL2_GH1_BREAKER', 'S4VL1_BBS_SVC_DISCONNECTOR', 'S1VL2_COUPLER']]
    filtered_selection = network_four_subs.get_switches(
        id=['S1VL2_GH1_BREAKER', 'S4VL1_BBS_SVC_DISCONNECTOR', 'S1VL2_COUPLER'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_voltage_levels().loc[['S2VL1']]
    filtered_selection = network_four_subs.get_voltage_levels(id=['S2VL1'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection = network_four_subs.get_vsc_converter_stations().loc[['VSC2']]
    filtered_selection = network_four_subs.get_vsc_converter_stations(id=['VSC2'])
    pd.testing.assert_frame_equal(expected_selection, filtered_selection, check_dtype=True)

    expected_selection_empty = network_four_subs.get_generators().loc[pd.Index([], name='id')]
    assert expected_selection_empty.empty
    filtered_selection_empty = network_four_subs.get_generators(id=[])
    assert filtered_selection_empty.empty


def test_limits():
    network = util.create_boundary_lines_network()

    expected = pd.DataFrame.from_records(
        index=['element_id', 'side', 'type', 'acceptable_duration', 'group_name'],
        columns=['element_id', 'element_type', 'side', 'name', 'type', 'value', 'acceptable_duration',
                 'fictitious', 'group_name', 'selected'],
        data=[('BL', 'BOUNDARY_LINE', 'NONE', 'permanent_limit', 'CURRENT', 100, -1, False, 'DEFAULT', True),
              ('BL', 'BOUNDARY_LINE', 'NONE', '20\'', 'CURRENT', 120, 1200, False, 'DEFAULT', True),
              ('BL', 'BOUNDARY_LINE', 'NONE', '10\'', 'CURRENT', 140, 600, False, 'DEFAULT', True)]
    )
    pd.testing.assert_frame_equal(expected, network.get_loading_limits(all_attributes=True), check_dtype=False,
                                  check_index_type=False)

    network = pp.network.create_eurostag_tutorial_example1_with_power_limits_network()
    expected = pd.DataFrame.from_records(
        index=['side', 'type', 'acceptable_duration', 'group_name'],
        columns=['element_type', 'side', 'name', 'type', 'value', 'acceptable_duration',
                 'fictitious', 'group_name', 'selected'],
        data=[('LINE', 'ONE', 'permanent_limit', 'ACTIVE_POWER', 500, -1, False, 'DEFAULT', True),
              ('LINE', 'ONE', 'permanent_limit', 'APPARENT_POWER', 500, -1, False, 'DEFAULT', True),
              ('LINE', 'TWO', 'permanent_limit', 'ACTIVE_POWER', 1100, -1, False, 'DEFAULT', True),
              ('LINE', 'TWO', 'permanent_limit', 'APPARENT_POWER', 1100, -1, False, 'DEFAULT', True)])
    limits = network.get_loading_limits(all_attributes=True).loc['NHV1_NHV2_1']
    limits = limits[limits['name'] == 'permanent_limit']
    pd.testing.assert_frame_equal(expected, limits, check_dtype=False, check_index_type=False)
    expected = pd.DataFrame.from_records(
        index=['side', 'type', 'acceptable_duration', 'group_name'],
        columns=['element_type', 'side', 'name', 'type', 'value', 'acceptable_duration',
                 'fictitious', 'group_name', 'selected'],
        data=[['LINE', 'ONE', "20'", 'ACTIVE_POWER', 1200, 1200, False, 'DEFAULT', True],
              ['LINE', 'ONE', "20'", 'APPARENT_POWER', 1200, 1200, False, 'DEFAULT', True]])
    limits = network.get_loading_limits(all_attributes=True).loc['NHV1_NHV2_2']
    limits = limits[limits['name'] == '20\'']
    pd.testing.assert_frame_equal(expected, limits, check_dtype=False, check_index_type=False)
    network = util.create_three_windings_transformer_with_current_limits_network()
    expected = pd.DataFrame.from_records(
        index=['side', 'type', 'acceptable_duration', 'group_name'],
        columns=['element_type', 'side', 'name', 'type', 'value', 'acceptable_duration',
                 'fictitious', 'group_name', 'selected'],
        data=[['THREE_WINDINGS_TRANSFORMER', 'ONE', "10'", 'CURRENT', 1400, 600, False, 'DEFAULT', True],
              ['THREE_WINDINGS_TRANSFORMER', 'TWO', "10'", 'CURRENT', 140, 600, False, 'DEFAULT', True],
              ['THREE_WINDINGS_TRANSFORMER', 'THREE', "10'", 'CURRENT', 14, 600, False, 'DEFAULT', True]])
    limits = network.get_loading_limits(all_attributes=True).loc['3WT']
    limits = limits[limits['name'] == '10\'']
    pd.testing.assert_frame_equal(expected, limits, check_dtype=False, check_index_type=False)

def test_multiple_limit_groups():
    network = pp.network.create_eurostag_tutorial_example1_network()
    network.create_loading_limits(pd.DataFrame.from_records(index='element_id', data=[
        {'element_id': 'NHV1_NHV2_1', 'name': 'permanent_limit', 'side': 'ONE',
         'type': 'APPARENT_POWER', 'value': 600,
         'acceptable_duration': np.inf, 'fictitious': False, 'group_name': 'SUMMER'},
        {'element_id': 'NHV1_NHV2_1', 'name': '1\'', 'side': 'ONE',
         'type': 'APPARENT_POWER', 'value': 1000,
         'acceptable_duration': 60, 'fictitious': False, 'group_name': 'SUMMER'},
        {'element_id': 'NHV1_NHV2_1', 'name': 'permanent_limit', 'side': 'ONE',
         'type': 'ACTIVE_POWER', 'value': 400,
         'acceptable_duration': np.inf, 'fictitious': False, 'group_name': 'SUMMER'},
        {'element_id': 'NHV1_NHV2_1', 'name': '1\'', 'side': 'ONE',
         'type': 'ACTIVE_POWER', 'value': 700,
         'acceptable_duration': 60, 'fictitious': False, 'group_name': 'SUMMER'}
    ]))

    limits = network.get_loading_limits(all_attributes=True)
    assert('APPARENT_POWER' not in limits.index.get_level_values('type').to_list())
    all_limits = network.get_loading_limits(all_attributes=True, show_inactive_sets=True)
    assert('APPARENT_POWER' in all_limits.index.get_level_values('type').to_list())

    assert "DEFAULT" == network.get_lines(all_attributes=True).loc["NHV1_NHV2_1"]["selected_limits_group_1"]
    network.update_lines(id="NHV1_NHV2_1", selected_limits_group_1="SUMMER")
    assert "SUMMER" == network.get_lines(all_attributes=True).loc["NHV1_NHV2_1"]["selected_limits_group_1"]

def test_update_limits():
    network = pp.network.create_eurostag_tutorial_example1_with_power_limits_network()
    assert 500 == network.get_loading_limits().loc["NHV1_NHV2_1", "ONE", "ACTIVE_POWER", -1, "DEFAULT"].value
    updating_df = pd.DataFrame.from_records(
        index=['element_id', 'side', 'type', 'acceptable_duration', 'group_name'],
        columns=['element_id', 'side', 'type', 'acceptable_duration', 'group_name', 'value'],
        data=[('NHV1_NHV2_1', 'ONE', 'ACTIVE_POWER', -1, 'DEFAULT', 400)]
    )
    network.update_loading_limits(df=updating_df)
    assert 400 == network.get_loading_limits().loc["NHV1_NHV2_1", "ONE", "ACTIVE_POWER", -1, "DEFAULT"].value

def test_deprecated_operational_limits():
    network = pp.network.create_eurostag_tutorial_example1_with_power_limits_network()
    with pytest.warns(DeprecationWarning, match="get_operational_limits is deprecated, use get_loading_limits instead"):
        assert 500 == network.get_operational_limits().loc["NHV1_NHV2_1", "ONE", "ACTIVE_POWER", -1, "DEFAULT"].value
    updating_df = pd.DataFrame.from_records(
        index=['element_id', 'side', 'type', 'acceptable_duration', 'group_name'],
        columns=['element_id', 'side', 'type', 'acceptable_duration', 'group_name', 'value'],
        data=[('NHV1_NHV2_1', 'ONE', 'ACTIVE_POWER', -1, 'DEFAULT', 400)]
    )
    with pytest.warns(DeprecationWarning, match="update_operational_limits is deprecated, use update_loading_limits instead"):
        network.update_operational_limits(df=updating_df)
        assert 400 == network.get_loading_limits().loc["NHV1_NHV2_1", "ONE", "ACTIVE_POWER", -1, "DEFAULT"].value

def test_validation_level():
    n = pp.network.create_ieee14()
    vl = n.get_validation_level()
    assert ValidationLevel.STEADY_STATE_HYPOTHESIS == vl
    with pytest.raises(PyPowsyblError) as exc:
        n.update_generators(id='B1-G', target_p=np.nan)
    assert "Generator 'B1-G': invalid value (NaN) for active power setpoint" == str(exc.value)

    n.set_min_validation_level(ValidationLevel.EQUIPMENT)
    n.update_generators(id='B1-G', target_p=np.nan)
    vl = n.get_validation_level()
    assert ValidationLevel.EQUIPMENT == vl

    n.update_generators(id='B1-G', target_p=100)
    level = n.validate()
    assert ValidationLevel.STEADY_STATE_HYPOTHESIS == level


def test_validate():
    n = pp.network.create_ieee14()
    vl = n.validate()
    assert ValidationLevel.STEADY_STATE_HYPOTHESIS == vl
    n.set_min_validation_level(ValidationLevel.EQUIPMENT)
    vl = n.validate()
    assert ValidationLevel.STEADY_STATE_HYPOTHESIS == vl
    n.update_generators(id='B1-G', target_p=np.nan)
    with pytest.raises(PyPowsyblError) as exc:
        n.validate()
    assert "Generator 'B1-G': invalid value (NaN) for active power setpoint" == str(exc.value)

def test_validate_with_report():
    n = pp.network.create_ieee14()
    n.set_min_validation_level(ValidationLevel.EQUIPMENT)
    n.update_generators(id='B1-G', target_p=np.nan)
    report_node = pp.report.ReportNode()
    n.validate(report_node)
    assert "B1-G" in report_node.to_json()
    assert "NaN" in report_node.to_json()


def test_switches_node_breaker_connection_info():
    n = pp.network.create_four_substations_node_breaker_network()
    switches = n.get_switches(attributes=['bus_breaker_bus1_id', 'bus_breaker_bus2_id', 'node1', 'node2'])
    assert (switches['node1'] >= 0).all()
    assert (switches['node2'] >= 0).all()
    disc = switches.loc['S1VL1_BBS_LD1_DISCONNECTOR']
    assert 0 == disc.node1
    assert 1 == disc.node2
    breaker = switches.loc['S1VL1_LD1_BREAKER']
    assert 'S1VL1_0' == breaker.bus_breaker_bus1_id
    assert 'S1VL1_2' == breaker.bus_breaker_bus2_id
    assert 1 == breaker.node1
    assert 2 == breaker.node2


def test_switches_bus_breaker_connection_info():
    n = pp.network.create_empty()
    n.create_substations(id='S')
    n.create_voltage_levels(id='VL', substation_id='S', topology_kind='BUS_BREAKER', nominal_v=400)
    n.create_buses(id=['B1', 'B2'], voltage_level_id=['VL', 'VL'])
    n.create_switches(id='BREAKER', voltage_level_id='VL', bus1_id='B1', bus2_id='B2')
    switches = n.get_switches(attributes=['bus_breaker_bus1_id', 'bus_breaker_bus2_id', 'node1', 'node2'])
    expected = pd.DataFrame.from_records(index='id',
                                         data=[{'id': 'BREAKER',
                                                'bus_breaker_bus1_id': 'B1',
                                                'bus_breaker_bus2_id': 'B2',
                                                'node1': -1,
                                                'node2': -1}])

    pd.testing.assert_frame_equal(switches, expected, check_dtype=False)


def test_get_empty_attributes():
    network = pp.network.create_eurostag_tutorial_example1_network()
    gens = network.get_generators(attributes=[])
    assert ['GEN', 'GEN2'] == gens.index.tolist()
    assert gens.columns.empty


def test_properties():
    network = pp.network.create_eurostag_tutorial_example1_network()
    properties = pd.DataFrame.from_records(index='id', data=[
        {'id': 'GEN', 'prop1': 'test_prop1', 'prop2': 'test_prop2'},
        {'id': 'NHV1_NHV2_1', 'prop1': 'test_prop1', 'prop2': 'test_prop2'}
    ])
    network.add_elements_properties(properties)
    expected = pd.DataFrame.from_records(index='id',
                                         data=[{'id': 'NHV1_NHV2_1', 'prop1': 'test_prop1', 'prop2': 'test_prop2'},
                                               {'id': 'NHV1_NHV2_2', 'prop1': '', 'prop2': ''}])
    pd.testing.assert_frame_equal(network.get_lines(attributes=['prop1', 'prop2']), expected, check_dtype=False)
    expected = pd.DataFrame.from_records(index='id',
                                         data=[{'id': 'GEN', 'prop1': 'test_prop1', 'prop2': 'test_prop2'},
                                               {'id': 'GEN2', 'prop1': '', 'prop2': ''}])
    pd.testing.assert_frame_equal(network.get_generators(attributes=['prop1', 'prop2']), expected,
                                  check_dtype=False)
    network.add_elements_properties(id='NHV1_NHV2_2', prop3='test_prop3')
    expected = pd.DataFrame.from_records(index='id',
                                         data=[{'id': 'NHV1_NHV2_1', 'prop1': 'test_prop1', 'prop2': 'test_prop2',
                                                'prop3': ''},
                                               {'id': 'NHV1_NHV2_2', 'prop1': '', 'prop2': '',
                                                'prop3': 'test_prop3'}])
    pd.testing.assert_frame_equal(network.get_lines(attributes=['prop1', 'prop2', 'prop3']), expected,
                                  check_dtype=False)
    network.remove_elements_properties(ids='GEN', properties=['prop1', 'prop2'])
    columns = network.get_generators(all_attributes=True).columns
    assert 'prop1' not in columns and 'prop2' not in columns and 'prop3' not in columns
    network.remove_elements_properties(ids='NHV1_NHV2_2', properties='prop3')
    network.remove_elements_properties(ids='NHV1_NHV2_1', properties=['prop2', 'prop1'])
    columns = network.get_lines(all_attributes=True).columns
    assert 'prop1' not in columns and 'prop2' not in columns and 'prop3' not in columns
    network.add_elements_properties(id='GEN', test=1)
    assert '1' == network.get_generators(all_attributes=True).loc['GEN']['test']

    properties = pd.DataFrame.from_records(index='id', data=[
        {'id': 'GEN', 'prop1': 'test_prop1', 'prop2': 'test_prop2'},
        {'id': 'NHV1_NHV2_1', 'prop1': 'test_prop1'}
    ])
    with pytest.raises(PyPowsyblError) as exc:
        network.add_elements_properties(properties)
    assert 'dataframe can not contain NaN values' in str(exc)

    with pytest.raises(PyPowsyblError) as exc:
        network.remove_elements_properties(ids='notHere', properties='test')
    assert "Network element \'notHere\' does not exist." in str(exc)


def test_get_properties():
    network = pp.network.create_eurostag_tutorial_example1_network()
    assert network.get_elements_properties().empty
    network.add_elements_properties(id=network.id, key1='value1', key2='value2')
    network.add_elements_properties(id='GEN', key3='value3')
    expected = pd.DataFrame.from_records(index='id',
                                         data=[{'id': 'sim1', 'type': 'NETWORK', 'key': 'key1', 'value': 'value1'},
                                               {'id': 'sim1', 'type': 'NETWORK', 'key': 'key2', 'value': 'value2'},
                                               {'id': 'GEN', 'type': 'GENERATOR', 'key': 'key3', 'value': 'value3'}])
    pd.testing.assert_frame_equal(network.get_elements_properties(), expected, check_dtype=False)


def test_pathlib_load_save(tmpdir):
    bat_path = TEST_DIR.joinpath('battery.xiidm')
    n_path = pp.network.load(bat_path)
    n_str = pp.network.load(str(bat_path))
    assert n_path.save_to_string() == n_str.save_to_string()
    data = tmpdir.mkdir('data')
    n_path.save(data.join('test.xiidm'))
    n_path = pp.network.load(data.join('test.xiidm'))
    assert n_path.save_to_string() == n_str.save_to_string()


def test_write_svg_file(tmpdir):
    data = tmpdir.mkdir('data')
    net = pp.network.create_four_substations_node_breaker_network()
    assert not exists(data.join('test_nad.svg'))
    net.write_network_area_diagram_svg(data.join('test_nad.svg'))
    assert exists(data.join('test_nad.svg'))
    assert not exists(data.join('test_sld.svg'))
    net.write_single_line_diagram_svg('S1VL1', data.join('test_sld.svg'))
    assert exists(data.join('test_sld.svg'))
    assert not exists(data.join('test2_sld.svg'))
    assert not exists(data.join('test2_sld.json'))
    net.write_single_line_diagram_svg('S1VL1', data.join('test2_sld.svg'), data.join('test2_sld.json'))
    assert exists(data.join('test2_sld.svg'))
    assert exists(data.join('test2_sld.json'))
    net.write_matrix_multi_substation_single_line_diagram_svg([['S1', 'S2'], ['S3', 'S4']],
                                                              data.join('test_sld_multi_substation.svg'))
    assert exists(data.join('test_sld_multi_substation.svg'))


def test_get_single_line_diagram_component_library_names():
    assert ['Convergence', 'FlatDesign'] == pp.network.get_single_line_diagram_component_library_names()


def test_attributes_order():
    n = pp.network.create_four_substations_node_breaker_network()
    assert ['target_p', 'energy_source'] == list(n.get_generators(attributes=['target_p', 'energy_source']).columns)
    assert ['energy_source', 'target_p'] == list(n.get_generators(attributes=['energy_source', 'target_p']).columns)
    assert ['r', 'x', 'g1'] == list(n.get_lines(attributes=['r', 'x', 'g1']).columns)
    assert ['g1', 'r', 'x'] == list(n.get_lines(attributes=['g1', 'r', 'x']).columns)


def test_load_network_with_report():
    report_node = rp.ReportNode()
    report1 = str(report_node)
    assert len(report1) > 0
    pp.network.load(str(DATA_DIR.joinpath('ieee14.dgs')), report_node=report_node)
    report2 = str(report_node)
    assert len(report2) >= len(report1)


def test_load_network_from_string_with_report():
    file_content = """
##C 2007.05.01
##N
##ZBE
BBE1AA1               0 2 400.00 3000.00 0.00000 -1500.0 0.00000 0.00000 -9000.0 9000.00 -9000.0                               F
    """
    report_node = rp.ReportNode()
    report1 = str(report_node)
    assert len(report1) > 0
    pp.network.load_from_string('simple-eu.uct', file_content, report_node=report_node)
    report2 = str(report_node)
    assert len(report2) > len(report1)


def test_save_to_string_with_report():
    bat_path = TEST_DIR.joinpath('battery.xiidm')
    report_node = rp.ReportNode()
    report1 = str(report_node)
    assert len(report1) > 0
    bat_path.read_text()
    pp.network.load(str(bat_path), report_node=report_node)
    report2 = str(report_node)
    assert len(report2) >= len(report1)


def test_ratio_tap_changer_regulated_side():
    n = pp.network.create_ieee9()
    tap_changer = n.get_ratio_tap_changers(attributes=['regulated_side', 'regulating']).loc['T4-1-0']
    assert not tap_changer.regulating
    assert '' == tap_changer.regulated_side

    with pytest.raises(PyPowsyblError, match='the terminal is not set'):
        n.update_ratio_tap_changers(id='T4-1-0', target_v=100, regulating=True)

    with pytest.raises(PyPowsyblError, match='must be ONE or TWO'):
        n.update_ratio_tap_changers(id='T4-1-0', regulated_side='INVALID', target_v=100, regulating=True)

    n.update_ratio_tap_changers(id='T4-1-0', regulated_side='TWO', target_v=100, target_deadband=0, regulating=True)
    tap_changer = n.get_ratio_tap_changers(attributes=['regulated_side', 'regulating']).loc['T4-1-0']
    assert tap_changer.regulating
    assert 'TWO' == tap_changer.regulated_side


def test_phase_tap_changer_regulated_side():
    n = pp.network.create_four_substations_node_breaker_network()
    tap_changer = n.get_phase_tap_changers(all_attributes=True).loc['TWT']
    assert not tap_changer.regulating
    assert 'ONE' == tap_changer.regulated_side
    assert 'CURRENT_LIMITER' == tap_changer.regulation_mode
    n.update_ratio_tap_changers(id='TWT', regulating=False)
    with pytest.raises(PyPowsyblError, match='regulated terminal is not set'):
        n.update_phase_tap_changers(id='TWT', target_deadband=0, regulation_value=300,
                                    regulation_mode='CURRENT_LIMITER',
                                    regulating=True, regulated_side='')

    n.update_phase_tap_changers(id='TWT', target_deadband=0, regulation_value=300, regulation_mode='CURRENT_LIMITER',
                                regulating=True, regulated_side='TWO')
    tap_changer = n.get_phase_tap_changers(all_attributes=True).loc['TWT']
    assert tap_changer.regulating
    assert 'TWO' == tap_changer.regulated_side
    assert 'CURRENT_LIMITER' == tap_changer.regulation_mode


def test_aliases():
    n = pp.network.create_four_substations_node_breaker_network()
    assert n.get_aliases().empty
    n.add_aliases(id='TWT', alias='test', alias_type='type')
    alias = n.get_aliases().loc['TWT']
    assert 'TWO_WINDINGS_TRANSFORMER' == alias['type']
    assert 'test' == alias['alias']
    assert 'type' == alias['alias_type']
    twt = n.get_2_windings_transformers(id='test')
    assert 1 == twt.shape[0]
    assert 2.0 == twt.loc['TWT']['r']
    n.add_aliases(id='GH1', alias='no_type_test')
    alias2 = n.get_aliases().loc['GH1']
    assert 'GENERATOR' == alias2['type']
    assert 'no_type_test' == alias2['alias']
    assert '' == alias2['alias_type']
    n.remove_aliases(id=['TWT', 'GH1'], alias=['test', 'no_type_test'])
    assert n.get_aliases().empty


def test_identifiables():
    n = pp.network.create_four_substations_node_breaker_network()
    assert 'GENERATOR' == n.get_identifiables().loc['GH3'].type
    assert 'TWO_WINDINGS_TRANSFORMER' == n.get_identifiables().loc['TWT'].type


def test_injections():
    n = pp.network.create_four_substations_node_breaker_network()
    load = n.get_injections(all_attributes=True).loc['LD1']
    assert 'LOAD' == load.type
    assert 'S1VL1' == load.voltage_level_id
    assert 'S1VL1_0' == load.bus_id
    assert 2 == load.node


def test_branches():
    n = pp.network.create_four_substations_node_breaker_network()
    twt = n.get_branches(all_attributes=True).loc['TWT']
    assert 'S1VL1' == twt.voltage_level1_id
    assert 4 == twt.node1
    assert 'S1VL1_0' == twt.bus1_id
    assert 'S1VL2' == twt.voltage_level2_id
    assert 3 == twt.node2
    assert 'S1VL2_0' == twt.bus2_id
    assert twt.connected1
    assert twt.connected2
    n.update_branches(id='TWT', connected1=False, connected2=False)
    twt = n.get_branches().loc['TWT']
    assert not twt.connected1
    assert not twt.connected2


def test_branch_and_injection_by_id():
    n = pp.network.create_four_substations_node_breaker_network()
    assert 1 == len(n.get_branches(id='TWT'))
    assert 1 == len(n.get_injections(id='LD2'))


def test_branches_and_injections_flow():
    n = pp.network.create_four_substations_node_breaker_network()
    expected_branches = pd.DataFrame.from_records(index='id',
                                         data=[{'id': 'LINE_S2S3', 'p1': 109.8893, 'q1': 190.0229, 'p2': -109.8864, 'q2': -184.5171}])
    pd.testing.assert_frame_equal(expected_branches,
                                  n.get_branches(id="LINE_S2S3", attributes=["p1", "q1", "p2", "q2"]),
                                  check_dtype=False)
    expected_injections = pd.DataFrame.from_records(index='id',
                                         data=[{'id': 'LD2', 'p': 60.0, 'q': 5.0}])
    pd.testing.assert_frame_equal(expected_injections,
                                  n.get_injections(id="LD2", attributes=["p", "q"]),
                                  check_dtype=False)


def test_terminals():
    n = pp.network.create_four_substations_node_breaker_network()
    terminals = n.get_terminals()
    shunt = terminals.loc['SHUNT']
    assert 'S1VL2' == shunt.voltage_level_id
    assert 'S1VL2_0' == shunt.bus_id
    line = terminals.loc['LINE_S2S3']
    assert 2 == line.shape[0]
    assert 'ONE' == line.iloc[0].element_side
    assert 'TWO' == line.iloc[1].element_side
    n.update_terminals(element_id='GH1', connected=False)
    terminals = n.get_terminals()
    gen = terminals.loc['GH1']
    assert not gen.connected
    n.update_terminals(element_id='LINE_S2S3', connected=False, element_side='ONE')
    terminals = n.get_terminals()
    line = terminals.loc['LINE_S2S3']
    assert not line.iloc[0].connected
    with pytest.raises(PyPowsyblError) as e:
        n.update_terminals(element_id='GH1', connected=False, element_side='ONE')
    assert "no side ONE for this element" in str(e)
    with pytest.raises(PyPowsyblError) as e:
        n.update_terminals(element_id='LINE_S2S3', connected=False)
    assert "side must be provided for this element" in str(e)
    with pytest.raises(PyPowsyblError) as e:
        n.update_terminals(element_id='LINE_S2S3', connected=False, element_side='THREE')
    assert "no side THREE for this element" in str(e)
    with pytest.raises(PyPowsyblError) as e:
        n.update_terminals(element_id='LINE_S2S3', connected=False, element_side='side')
    assert "No enum constant" in str(e)


def test_dc_nodes():
    n = pp.network.create_dc_detailed_vsc_symmetrical_monopole_network()
    n.update_dc_nodes(pd.DataFrame(data={'nominal_v': 500}, index=['dcNodeFrPos']))
    expected = pd.DataFrame({
        'name': ['', '', '', ''],
        'dc_bus_id': ['dcNodeGbNeg_dcBus', 'dcNodeGbPos_dcBus', 'dcNodeFrNeg_dcBus', 'dcNodeFrPos_dcBus'],
        'nominal_v': [250, 250, 250, 500],
        'v': [nan, nan, nan, nan]
    }, index=pd.Series(['dcNodeGbNeg', 'dcNodeGbPos', 'dcNodeFrNeg', 'dcNodeFrPos'], name="id"))
    pd.testing.assert_frame_equal(expected, n.get_dc_nodes(), check_dtype=False)

    dc_nodes = n.get_dc_nodes(attributes=['nominal_v'])
    expected = pd.DataFrame({'nominal_v': [250, 250, 250, 500]},
                            index=pd.Series(['dcNodeGbNeg', 'dcNodeGbPos', 'dcNodeFrNeg', 'dcNodeFrPos'], name="id"))
    pd.testing.assert_frame_equal(expected, dc_nodes, check_dtype=False, atol=1e-2)


def test_dc_lines():
    n = pp.network.create_dc_detailed_vsc_symmetrical_monopole_network()
    n.update_dc_lines(pd.DataFrame(data={'r': 1.0, 'i1': 10.0, 'i2': 10.0}, index=['dcLineNeg']))
    n.update_dc_lines(pd.DataFrame(data={'connected1': False}, index=['dcLinePos']))
    expected = pd.DataFrame({
        'name': ['', ''],
        'dc_node1_id': ['dcNodeFrNeg', 'dcNodeFrPos'],
        'dc_node2_id': ['dcNodeGbNeg', 'dcNodeGbPos'],
        'connected1': [True, False],
        'connected2': [True, True],
        'r': [1.0, 5.0],
        'i1': [10.0, nan],
        'p1': [nan, nan],
        'i2': [10.0, nan],
        'p2': [nan, nan]
    }, index=pd.Series(['dcLineNeg', 'dcLinePos'], name="id"))

    pd.testing.assert_frame_equal(expected, n.get_dc_lines(), check_dtype=False)

    dc_lines = n.get_dc_lines(attributes=['dc_node1_id', 'dc_node2_id'])
    expected = pd.DataFrame({
        'dc_node1_id': ['dcNodeFrNeg', 'dcNodeFrPos'],
        'dc_node2_id': ['dcNodeGbNeg', 'dcNodeGbPos']
    }, index=pd.Series(['dcLineNeg', 'dcLinePos'], name="id"))

    pd.testing.assert_frame_equal(expected, dc_lines, check_dtype=False, atol=1e-2)


def test_voltage_source_converters():
    n = pp.network.create_dc_detailed_vsc_symmetrical_monopole_network()
    n.update_voltage_source_converters(pd.DataFrame(data={
        'dc_connected1': True,
        'dc_connected2': True,
        'regulating': False,
        'control_mode': 'V_DC',
        'pcc_terminal_id': 'VscFr',
        'target_v_dc': 400.0,
        'local_target_v_ac': 400.0,
        'target_p': -50.0,
        'local_target_q': 0.0,
        'idle_loss': 0.5,
        'switching_loss': 1.0,
        'resistive_loss': 0.2,
        'p_ac': 10.0,
        'q_ac': 10.0,
        'p_dc1': 10.0,
        'p_dc2': 10.0
    }, index=['VscFr']))

    expected = pd.DataFrame({
        'name': ['', ''],
        'voltage_level_id': ['VLDC-FR-xNodeDc1fr-150', 'VLDC-GB-xNodeDc1gb-150'],
        'bus1_id': ['VLDC-FR-xNodeDc1fr-150_0', 'VLDC-GB-xNodeDc1gb-150_0'],
        'bus2_id': ['', ''],
        'dc_node1_id': ['dcNodeFrNeg', 'dcNodeGbNeg'],
        'dc_node2_id': ['dcNodeFrPos', 'dcNodeGbPos'],
        'connected1': [True, True],
        'connected2': [False, False],
        'dc_connected1': [True, True],
        'dc_connected2': [True, True],
        'pcc_terminal_id': ['VscFr', 'TRDC-GB-xNodeDc1gb'],
        'voltage_regulator_on': [False, False],
        'control_mode': ['V_DC', 'P_PCC'],
        'target_v_dc': [400.0, 500.0],
        'target_v_ac': [400.0, 400.0],
        'target_p': [-50.0, -200.0],
        'target_q': [0.0, 0.0],
        'local_target_v_ac': [400.0, 400.0],
        'local_target_q': [0.0, 0.0],
        'regulating': [False, False],
        'regulation_mode': ['', ''],
        'regulation_value': [nan, nan],
        'regulated_element_id': ['VscFr', 'TRDC-GB-xNodeDc1gb'],
        'idle_loss': [0.5, 0.0],
        'switching_loss': [1.0, 0.0],
        'resistive_loss': [0.2, 0.0],
        'p_ac': [10.0, nan],
        'q_ac': [10.0, nan],
        'p_dc1': [10.0, nan],
        'p_dc2': [10.0, nan],
    }, index=pd.Series(['VscFr', 'VscGb'], name="id"))

    pd.testing.assert_frame_equal(expected, n.get_voltage_source_converters(), check_dtype=False)

    voltage_source_converters = n.get_voltage_source_converters(attributes=['voltage_level_id'])
    expected = pd.DataFrame({'voltage_level_id': ['VLDC-FR-xNodeDc1fr-150', 'VLDC-GB-xNodeDc1gb-150']},
                            index=pd.Series(['VscFr', 'VscGb'], name="id"))
    pd.testing.assert_frame_equal(expected, voltage_source_converters, check_dtype=False, atol=1e-2)

    # Test update of connected2 attribute. Should raise an error as there is no second AC bus
    with pytest.raises(PyPowsyblError) as e:
        n.update_voltage_source_converters(id="VscFr", connected2=True)
    assert "Terminal2 of converter VscFr is missing" == e.value.args[0]

    # Same test for bus_breaker_bus2_id attribute
    with pytest.raises(PyPowsyblError) as e2:
        n.update_voltage_source_converters(id="VscFr", bus_breaker_bus2_id='Some id')
    assert "Terminal2 of converter VscFr is missing" == e2.value.args[0]


def test_voltage_source_converters_min_max_p():
    n = pp.network.create_dc_detailed_vsc_symmetrical_monopole_network()

    # optional: absent from the default frame (regression-safety of optionality)
    default_cols = n.get_voltage_source_converters().columns
    assert 'min_p' not in default_cols and 'max_p' not in default_cols

    # visible with all_attributes; unbounded core default reads as +/-inf
    df = n.get_voltage_source_converters(all_attributes=True)
    assert 'min_p' in df.columns and 'max_p' in df.columns
    assert np.isneginf(df['min_p']['VscFr'])
    assert np.isposinf(df['max_p']['VscFr'])

    # explicit attribute selection works too
    sel = n.get_voltage_source_converters(attributes=['min_p', 'max_p'])
    assert ['min_p', 'max_p'] == list(sel.columns)


def test_voltage_source_converters_update_min_max_p():
    n = pp.network.create_dc_detailed_vsc_symmetrical_monopole_network()

    # set finite limits in MW, read back
    n.update_voltage_source_converters(id='VscFr', min_p=-100.0, max_p=100.0)
    df = n.get_voltage_source_converters(all_attributes=True)
    assert pytest.approx(-100.0) == df['min_p']['VscFr']
    assert pytest.approx(100.0) == df['max_p']['VscFr']

    # updating only max_p must leave min_p untouched
    n.update_voltage_source_converters(id='VscFr', max_p=150.0)
    df = n.get_voltage_source_converters(all_attributes=True)
    assert pytest.approx(-100.0) == df['min_p']['VscFr'] # unchanged
    assert pytest.approx(150.0) == df['max_p']['VscFr']

    # +/-inf round-trips back to "unbounded"
    n.update_voltage_source_converters(id='VscFr', min_p=-np.inf, max_p=np.inf)
    df = n.get_voltage_source_converters(all_attributes=True)
    assert np.isneginf(df['min_p']['VscFr'])
    assert np.isposinf(df['max_p']['VscFr'])


def test_deprecated_voltage_source_converters():
    deprecated_columns = ['voltage_regulator_on', 'target_v_ac', 'target_q']
    n = pp.network.create_dc_detailed_vsc_symmetrical_monopole_network()
    with pytest.warns(DeprecationWarning) as record:
        n.get_voltage_source_converters(all_attributes=True)
    assert len(record) == 3
    for i in range(len(record)):
        assert deprecated_columns[i] in record[i].message.args[0]
    with pytest.warns(DeprecationWarning) as record_update:
        n.update_voltage_source_converters(id='VscFr', voltage_regulator_on=True, target_v_ac=1, target_q=2)
    assert len(record_update) == 3
    for i in range(len(record_update)):
        assert deprecated_columns[i] in record_update[i].message.args[0]


def test_dc_grounds():
    n = pp.network.create_dc_detailed_lcc_bipole_ground_return_network()
    n.update_dc_grounds(pd.DataFrame(data={'r': 1.0, 'connected': False}, index=['dcGroundGb']))
    expected = pd.DataFrame({
        'name': ['', ''],
        'dc_node_id': ['dcNodeGbMid', 'dcNodeFrMid'],
        'connected': [False, True],
        'r': [1.0, 0.0]
    }, index=pd.Series(['dcGroundGb', 'dcGroundFr'], name="id"))

    pd.testing.assert_frame_equal(expected, n.get_dc_grounds(), check_dtype=False)

    dc_grounds = n.get_dc_grounds(attributes=['dc_node_id'])
    expected = pd.DataFrame({'dc_node_id': ['dcNodeGbMid', 'dcNodeFrMid']},
                            index=pd.Series(['dcGroundGb', 'dcGroundFr'], name="id"))
    pd.testing.assert_frame_equal(expected, dc_grounds, check_dtype=False, atol=1e-2)


def test_dc_switches():
    n = pp.network.create_dc_detailed_dc_switch_2_nodes()
    n.update_dc_switches(pd.DataFrame(data={'r': 0.0}, index=['dcSwitch']))

    expected = pd.DataFrame(index=pd.Series(name='id', data=['dcSwitch']),
                            columns=['name', 'r', 'dc_node1_id', 'dc_node2_id', 'kind', 'open'],
                            data=[['', 0.0, 'dcNode1', 'dcNode2', 'DISCONNECTOR', False]])
    dc_switches = n.get_dc_switches()
    # check_like = True to avoid testing column ordering - not specified
    pd.testing.assert_frame_equal(expected, dc_switches, check_dtype=False, check_like=True)

    dc_switches = n.get_dc_switches(attributes=['dc_node1_id'])
    expected = pd.DataFrame(index=pd.Series(name='id', data=['dcSwitch']),
                            columns=['dc_node1_id'], data=[['dcNode1']])
    pd.testing.assert_frame_equal(expected, dc_switches, check_dtype=False, check_like=True)

    has_changed = n.open_dc_switch('dcSwitch')
    assert has_changed
    dc_switches = n.get_dc_switches(attributes=['open'])
    expected = pd.DataFrame(index=pd.Series(name='id', data=['dcSwitch']),
                            columns=['open'], data=[[True]])
    pd.testing.assert_frame_equal(expected, dc_switches, check_dtype=False, check_like=True)

    has_changed = n.open_dc_switch('dcSwitch')
    assert not has_changed

    has_changed = n.close_dc_switch('dcSwitch')
    assert has_changed
    dc_switches = n.get_dc_switches(attributes=['open'])
    expected = pd.DataFrame(index=pd.Series(name='id', data=['dcSwitch']),
                            columns=['open'], data=[[False]])
    pd.testing.assert_frame_equal(expected, dc_switches, check_dtype=False, check_like=True)

    has_changed = n.close_dc_switch('dcSwitch')
    assert not has_changed

    # update open state via dataframe
    n.update_dc_switches(id='dcSwitch', open=True)
    dc_switches = n.get_dc_switches(attributes=['open'])
    expected = pd.DataFrame(index=pd.Series(name='id', data=['dcSwitch']),
                            columns=['open'], data=[[True]])
    pd.testing.assert_frame_equal(expected, dc_switches, check_dtype=False, check_like=True)

    n.update_dc_switches(id='dcSwitch', open=False)
    dc_switches = n.get_dc_switches(attributes=['open'])
    expected = pd.DataFrame(index=pd.Series(name='id', data=['dcSwitch']),
                            columns=['open'], data=[[False]])
    pd.testing.assert_frame_equal(expected, dc_switches, check_dtype=False, check_like=True)

    # update name via dataframe
    n.update_dc_switches(id='dcSwitch', name='My DC Switch')
    dc_switches = n.get_dc_switches(attributes=['name'])
    expected = pd.DataFrame(index=pd.Series(name='id', data=['dcSwitch']),
                            columns=['name'], data=[['My DC Switch']])
    pd.testing.assert_frame_equal(expected, dc_switches, check_dtype=False, check_like=True)


def test_dc_buses():
    n = pp.network.create_dc_detailed_vsc_symmetrical_monopole_network()
    n.update_dc_buses(pd.DataFrame(data={'v': 100}, index=['dcNodeFrPos_dcBus']))
    expected = pd.DataFrame({
        'name': ['', '', '', ''],
        'connected_component': [0, 0, 0, 0],
        'dc_component': [0, 0, 0, 0],
        'v': [100, nan, nan, nan]
    }, index=pd.Series(['dcNodeFrPos_dcBus', 'dcNodeFrNeg_dcBus', 'dcNodeGbPos_dcBus', 'dcNodeGbNeg_dcBus'], name="id"))
    pd.testing.assert_frame_equal(expected, n.get_dc_buses(), check_dtype=False)

    dc_buses = n.get_dc_buses(attributes=['v'])
    expected = pd.DataFrame({'v': [100, nan, nan, nan]},
                            index=pd.Series(
                                ['dcNodeFrPos_dcBus', 'dcNodeFrNeg_dcBus', 'dcNodeGbPos_dcBus', 'dcNodeGbNeg_dcBus'],
                                name="id"))
    pd.testing.assert_frame_equal(expected, dc_buses, check_dtype=False, atol=1e-2)


def test_nad_parameters():
    nad_parameters = NadParameters()
    assert nad_parameters.edge_info_along_edge
    assert not nad_parameters.id_displayed
    assert 0 == nad_parameters.power_value_precision
    assert 1 == nad_parameters.angle_value_precision
    assert 0 == nad_parameters.current_value_precision
    assert 1 == nad_parameters.voltage_value_precision
    assert nad_parameters.bus_legend
    assert not nad_parameters.substation_description_displayed
    assert nad_parameters.layout_type == NadLayoutType.FORCE_LAYOUT
    assert 150000 == nad_parameters.scaling_factor
    assert 150.0 == nad_parameters.radius_factor
    assert nad_parameters.voltage_level_details
    edge_info_parameters = nad_parameters.edge_info_parameters
    assert edge_info_parameters.info_side_external == EdgeInfoType.ACTIVE_POWER
    assert edge_info_parameters.info_middle_side1 == EdgeInfoType.EMPTY
    assert edge_info_parameters.info_middle_side2 == EdgeInfoType.EMPTY
    assert edge_info_parameters.info_side_internal == EdgeInfoType.EMPTY

    edge_info_parameters = EdgeInfoParameters(info_side_external=EdgeInfoType.REACTIVE_POWER,
                                              info_middle_side1=EdgeInfoType.ACTIVE_POWER,
                                              info_middle_side2=EdgeInfoType.NAME,
                                              info_side_internal=EdgeInfoType.EMPTY)
    nad_parameters = NadParameters(id_displayed=True, edge_info_along_edge=False,
                                   power_value_precision=1, angle_value_precision=2, current_value_precision=1, voltage_value_precision=2, bus_legend=False,
                                   substation_description_displayed=True, layout_type=NadLayoutType.GEOGRAPHICAL, scaling_factor=100000, radius_factor=120.0,
                                   voltage_level_details=False, injections_added=False, edge_info_parameters=edge_info_parameters)
    assert not nad_parameters.edge_info_along_edge
    assert nad_parameters.id_displayed
    assert 1 == nad_parameters.power_value_precision
    assert 2 == nad_parameters.angle_value_precision
    assert 1 == nad_parameters.current_value_precision
    assert 2 == nad_parameters.voltage_value_precision
    assert not nad_parameters.bus_legend
    assert nad_parameters.substation_description_displayed
    assert nad_parameters.layout_type == NadLayoutType.GEOGRAPHICAL
    assert 100000 == nad_parameters.scaling_factor
    assert 120.0 == nad_parameters.radius_factor
    assert False == nad_parameters.voltage_level_details
    assert False == nad_parameters.injections_added
    assert nad_parameters.edge_info_parameters == edge_info_parameters


def test_deprecated_nad_parameters():
    with pytest.warns(DeprecationWarning, match=re.escape("Use of deprecated attribute edge_name_displayed. Use edge_info_parameters instead.")):
        NadParameters(edge_name_displayed=True)

    with pytest.warns(DeprecationWarning, match=re.escape("Use of deprecated attribute edge_name_displayed. Use edge_info_parameters instead.")):
        assert not NadParameters().edge_name_displayed

    with pytest.warns(DeprecationWarning, match=re.escape("Use of deprecated attribute edge_info_displayed. Use edge_info_parameters instead.")):
        NadParameters(edge_info_displayed=EdgeInfoType.REACTIVE_POWER)

    with pytest.warns(DeprecationWarning, match=re.escape("Use of deprecated attribute edge_info_displayed. Use edge_info_parameters instead.")):
        assert NadParameters().edge_info_displayed == EdgeInfoType.ACTIVE_POWER

def test_update_boundary_line():
    network = pp.network.create_eurostag_tutorial_example1_network()
    network.create_boundary_lines(id='boundary_line', voltage_level_id='VLGEN', bus_id='NGEN', p0=100, q0=100, r=0, x=0, g=0, b=0)
    network.update_boundary_lines(id=['boundary_line'], pairing_key=['XNODE'])
    assert 'XNODE' == network.get_boundary_lines().loc['boundary_line'].pairing_key


def test_update_name():
    n = pp.network.create_eurostag_tutorial_example1_network()
    generators = n.get_generators(attributes=['name'])
    assert '' == generators.loc['GEN', 'name']
    n.update_generators(id='GEN', name='GEN_NAME')
    generators = n.get_generators(attributes=['name'])
    assert 'GEN_NAME' == generators.loc['GEN', 'name']


def test_deprecated_loading_limits_is_fictitious():
    network = pp.network.create_eurostag_tutorial_example1_network()
    with pytest.warns(DeprecationWarning, match=re.escape("loading limits is_fictitious attribute has been renamed fictitious")):
        network.create_loading_limits(pd.DataFrame.from_records(index='element_id', data=[
            {'element_id': 'NHV1_NHV2_1',
             'name': '',
             'side': 'ONE',
             'type': 'CURRENT',
             'value': 400.0,
             'acceptable_duration': -1,
             'is_fictitious': False},
            {'element_id': 'NHV1_NHV2_1',
             'name': '60s',
             'side': 'ONE',
             'type': 'CURRENT',
             'value': 500.0,
             'acceptable_duration': 60,
             'is_fictitious': True},
        ]))
    limits = network.get_loading_limits(all_attributes=True)
    assert limits.query("element_id == 'NHV1_NHV2_1' and side == 'ONE' and acceptable_duration == 60")['fictitious'].all()


def test_deprecated_loading_limits_is_fictitious_kwargs():
    network = pp.network.create_eurostag_tutorial_example1_network()
    with pytest.warns(DeprecationWarning, match=re.escape("loading limits is_fictitious attribute has been renamed fictitious")):
        network.create_loading_limits(element_id=['NHV1_NHV2_1', 'NHV1_NHV2_1'],
                                      name=['', ''],
                                      side=['ONE', 'ONE'], type=['CURRENT', 'CURRENT'], value=[400.0, 500.0],
                                      acceptable_duration=[-1, 60], is_fictitious=[False, True])
    limits = network.get_loading_limits(all_attributes=True)
    assert limits.query("element_id == 'NHV1_NHV2_1' and side == 'ONE' and acceptable_duration == 60")['fictitious'].all()


def test_deprecated_loading_limits_element_type():
    # element type should just be ignored and not throw an exception
    network = pp.network.create_eurostag_tutorial_example1_network()
    with pytest.warns(DeprecationWarning, match=re.escape("useless loading limits element_type attribute has been removed")):
        network.create_loading_limits(pd.DataFrame.from_records(index='element_id', data=[
            {'element_id': 'NHV1_NHV2_1',
             'element_type': 'LINE',
             'name': '',
             'side': 'ONE',
             'type': 'CURRENT',
             'value': 400.0,
             'acceptable_duration': -1,
             'fictitious': False},
        ]))


def test_deprecated_loading_limits_element_type_kwargs():
    # element type should just be ignored and not throw an exception
    network = pp.network.create_eurostag_tutorial_example1_network()
    with pytest.warns(DeprecationWarning, match=re.escape("useless loading limits element_type attribute has been removed")):
        network.create_loading_limits(element_id=['NHV1_NHV2_1', 'NHV1_NHV2_1'], element_type=['LINE', 'LINE'], name=['', ''],
                                      side=['ONE', 'ONE'], type=['CURRENT', 'CURRENT'], value=[400.0, 500.0],
                                      acceptable_duration=[-1, 60], fictitious=[False, True])


def test_topology_kind_update():
    network = pp.network.create_four_substations_node_breaker_network()
    switches = network.get_switches(attributes=['voltage_level_id', 'retained'])
    switches_s1vl2 = switches[switches['voltage_level_id'] == 'S1VL2']
    switches_s1vl2['retained'] = False
    switches_s1vl2.loc['S1VL2_COUPLER', 'retained'] = True
    network.update_switches(switches_s1vl2[['retained']])
    network.update_voltage_levels(id='S1VL2', topology_kind='BUS_BREAKER')
    voltage_levels = network.get_voltage_levels(all_attributes=True)
    assert 'BUS_BREAKER' == voltage_levels.loc['S1VL2'].topology_kind
    topo = network.get_bus_breaker_topology('S1VL2')
    assert ['S1VL2_COUPLER'] == list(topo.switches.index)
    assert ['S1VL2_0', 'S1VL2_1'] == list(topo.buses.index)

    # not yet implemented to go to node/breaker topo
    with pytest.raises(PyPowsyblError) as exc_infos:
        network.update_voltage_levels(id='S1VL2', topology_kind='NODE_BREAKER')

    assert "Topology model conversion from bus/breaker to node/breaker not yet supported" == str(exc_infos.value)


def test_connect_disconnect_with_empty_bus():
    network = pp.network.create_eurostag_tutorial_example1_with_more_generators_network()
    network.update_generators(id=['GEN', 'GEN2'], connected=[False, True], bus_breaker_bus_id=['', 'NGEN'])
    generators = network.get_generators(attributes=['connected', 'bus_breaker_bus_id'])
    expected_generators = pd.DataFrame(index=pd.Series(name='id', data=['GEN', 'GEN2']),
                            columns=['connected', 'bus_breaker_bus_id'],
                            data=[[False, 'NGEN'],
                                  [True, 'NGEN']])
    pd.testing.assert_frame_equal(expected_generators, generators, check_dtype=False)


def test_enconding_issue():
    network = pp.network.create_empty("test")
    network.create_substations(id='Bürs')
    substations = network.get_substations(attributes=[])
    assert ['Bürs'] == substations.index.tolist()
    assert '<iidm:substation id="Bürs"/>' in network.save_to_string(parameters={'iidm.export.xml.indent': 'false'})


def test_is_loadable():
    assert pp.network.is_loadable(DATA_DIR.joinpath('ieee14.dgs'))
    assert pp.network.is_loadable(DATA_DIR.joinpath('19700101_0000_FO4_UX1.uct'))
    assert pp.network.is_loadable(DATA_DIR.joinpath('CGMES_Full.zip'))
    with tempfile.TemporaryDirectory() as tmp_dir_name:
        file = pathlib.Path(tmp_dir_name) / 'foo.xiidm'
        file.touch()
        assert not pp.network.is_loadable(file)


def test_alpha_rho_transfo2():
    network = pp.network.create_micro_grid_be_network()
    transfo2 = network.get_2_windings_transformers(attributes=['rho', 'alpha'])
    expected_transfo2 = pd.DataFrame(index=pd.Series(name='id',
                                                     data=['a708c3bc-465d-4fe7-b6ef-6fa6408a62b0', 'b94318f6-6d24-4f56-96b9-df2531ad6543', 'e482b89a-fa84-4ea9-8e70-a83d44790957']),
                                     columns=['rho', 'alpha'],
                                     data=[[0.274807, 2.147585],
                                           [0.519481, 0.0],
                                           [0.092873, 0.0]])
    pd.testing.assert_frame_equal(expected_transfo2, transfo2, check_dtype=False, atol=1e-6)


def test_alpha_rho_transfo3():
    network = pp.network.create_micro_grid_be_network()
    transfo3 = network.get_3_windings_transformers(attributes=['rho1', 'alpha1', 'rho2', 'alpha2', 'rho3', 'alpha3'])
    expected_transfo3 = pd.DataFrame(index=pd.Series(name='id',
                                                     data=['84ed55f4-61f5-4d9d-8755-bba7b877a246']),
                                     columns=['rho1', 'alpha1', 'rho2', 'alpha2', 'rho3', 'alpha3'],
                                     data=[[1.0, 0.0, 1.818182, 0.0, 19.047619, 0.0]])
    pd.testing.assert_frame_equal(expected_transfo3, transfo3, check_dtype=False, atol=1e-6)


def test_q_min_max_at_target_p():
    network  = pp.network.create_four_substations_node_breaker_network()
    pp.loadflow.run_ac(network)
    attributes = ['min_q', 'max_q', 'min_q_at_p', 'max_q_at_p', 'min_q_at_target_p', 'max_q_at_target_p']
    generators = network.get_generators(attributes=attributes).tail(1)
    expected_generators = pd.DataFrame(index=pd.Series(name='id', data=['GTH2']),
                                       columns=attributes,
                                       data=[[nan, nan, -172.607678, 185.036696, -172.594302, 185.097207]])
    pd.testing.assert_frame_equal(expected_generators, generators, check_dtype=False)
    vscs = network.get_vsc_converter_stations(attributes=attributes).tail(1)
    expected_vscs = pd.DataFrame(index=pd.Series(name='id', data=['VSC2']),
                                 columns=attributes,
                                 data=[[-400.0, 500.0, -400.0, 500.0, -400.0, 500.0]])
    pd.testing.assert_frame_equal(expected_vscs, vscs, check_dtype=False)

    network_with_batteries = pp.network.load(TEST_DIR.joinpath('battery.xiidm'))
    batteries = network_with_batteries.get_batteries(attributes=attributes).head(1)
    expected_batteries = pd.DataFrame(index=pd.Series(name='id', data=['BAT']),
                                      columns=attributes,
                                      data=[[-9999.99, 9999.99, -9999.99, 9999.99, -9999.99, 9999.99]])
    pd.testing.assert_frame_equal(expected_batteries, batteries, check_dtype=False)


def test_rxbg_at_current_tap_transfo2():
    network = pp.network.create_micro_grid_be_network()
    transfo2 = network.get_2_windings_transformers(attributes=['r_at_current_tap', 'x_at_current_tap', 'g_at_current_tap', 'b_at_current_tap'])
    expected_transfo2 = pd.DataFrame(index=pd.Series(name='id',
                                                     data=['a708c3bc-465d-4fe7-b6ef-6fa6408a62b0',
                                                           'b94318f6-6d24-4f56-96b9-df2531ad6543',
                                                           'e482b89a-fa84-4ea9-8e70-a83d44790957']),
                                     columns=['r_at_current_tap', 'x_at_current_tap', 'g_at_current_tap', 'b_at_current_tap'],
                                     data=[[0.204769, 1.097992, 0.0, 0.0],
                                           [0.2057, 2.78472, 0.0, 0.0],
                                           [0.000903, 0.050402, 0.002009, -0.009626]])
    pd.testing.assert_frame_equal(expected_transfo2, transfo2, check_dtype=False, atol=1e-6)


def test_rxbg_at_current_tap_transfo3():
    network = pp.network.create_micro_grid_be_network()
    transfo3 = network.get_3_windings_transformers(attributes=['r1_at_current_tap', 'x1_at_current_tap', 'g1_at_current_tap', 'b1_at_current_tap',
                                                               'r2_at_current_tap', 'x2_at_current_tap', 'g2_at_current_tap', 'b2_at_current_tap',
                                                               'r3_at_current_tap', 'x3_at_current_tap', 'g3_at_current_tap', 'b3_at_current_tap'])
    expected_transfo3 = pd.DataFrame(index=pd.Series(name='id',
                                                     data=['84ed55f4-61f5-4d9d-8755-bba7b877a246']),
                                     columns=['r1_at_current_tap', 'x1_at_current_tap', 'g1_at_current_tap', 'b1_at_current_tap',
                                              'r2_at_current_tap', 'x2_at_current_tap', 'g2_at_current_tap', 'b2_at_current_tap',
                                              'r3_at_current_tap', 'x3_at_current_tap', 'g3_at_current_tap', 'b3_at_current_tap'],
                                     data=[[0.898462, 17.204128, 0.0, 0.000002,
                                            1.07077, 19.6664, 0.0, 0.0,
                                            4.837007, 21.760726, 0.0, 0.0]])
    pd.testing.assert_frame_equal(expected_transfo3, transfo3, check_dtype=False, atol=1e-6)


def test_regulated_bus_id():
    n = pp.network.create_four_substations_node_breaker_network()
    gens = n.get_generators(attributes=['regulated_bus_id', 'regulated_bus_breaker_bus_id'])
    assert 'S1VL2_0' == gens['regulated_bus_id']['GH1']
    assert 'S1VL2_7' == gens['regulated_bus_breaker_bus_id']['GH1']

def test_apply_solved_values():
    n = pp.network.create_eurostag_tutorial_example1_network()
    pp.loadflow.run_ac(n)
    assert 607.0 == n.get_generators().loc["GEN", "target_p"]
    assert pytest.approx(-302.78, abs=1e-2) == n.get_generators().loc["GEN", "p"]
    n.apply_solved_tap_position_and_section_count_values()
    assert 607.0 == n.get_generators().loc["GEN", "target_p"]
    n.apply_solved_values()
    assert pytest.approx(302.78, abs=1e-2) == n.get_generators().loc["GEN", "target_p"]

def test_create_dc_detailed_network():
    n = pp.network.create_dc_detailed_lcc_bipole_ground_return_network()
    assert 'LccBipoleGroundReturn+FR+GB' == n.id
    n = pp.network.create_dc_detailed_lcc_bipole_ground_return_negative_pole_outage_network()
    assert 'LccBipoleGroundReturnNegativePoleOutage+FR+GB' == n.id
    n = pp.network.create_dc_detailed_lcc_bipole_ground_return_with_dc_line_segments_network()
    assert 'LccBipoleGroundReturnWithDcLineSegments+FR+GB' == n.id
    n = pp.network.create_dc_detailed_lcc_bipole_metallic_return_network()
    assert 'LccMonopoleMetallicReturn+FR+GB' == n.id
    n = pp.network.create_dc_detailed_vsc_symmetrical_monopole_network()
    assert 'VscSymmetricalMonopole+FR+GB' == n.id
    n = pp.network.create_dc_detailed_vsc_asymmetrical_monopole_network()
    assert 'VscAsymmetricalMonopole+FR+GB' == n.id
    n2 = pp.network.create_dc_detailed_dc_switch_2_nodes()
    assert 'Simple2NodesDcSwitch' == n2.id

def test_column_deprecation_mechanism():
    n = pp.network.create_eurostag_tutorial_example1_with_tie_lines_and_areas()
    with pytest.warns(DeprecationWarning, match=re.escape('Column "dangling_line1_id" of TIE_LINE is deprecated')):
        n.get_tie_lines()
    with pytest.warns(DeprecationWarning, match=re.escape('Column "dangling_line1_id" of TIE_LINE is deprecated')):
        n.get_tie_lines(all_attributes=True)
    # no warning if no deprecated column is called
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        n.get_tie_lines(attributes=["name", "boundary_line1_id", "pairing_key"])

    n.remove_elements("NHV1_NHV2_1")
    with pytest.warns(DeprecationWarning, match=re.escape('Column "dangling_line1_id" is deprecated')):
        n.create_tie_lines(id="NHV1_NHV2_1", dangling_line1_id="NHV1_XNODE1", dangling_line2_id="XNODE1_NHV2")
    # no warning when calling with the up-to-date column name
    n.remove_elements("NHV1_NHV2_1")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        n.create_tie_lines(id="NHV1_NHV2_1", boundary_line1_id="NHV1_XNODE1", boundary_line2_id="XNODE1_NHV2")


@pytest.mark.parametrize('create_network', [pp.network.create_ac_dc_monopolar_network,
                                            pp.network.create_ac_dc_bipolar_network,
                                            pp.network.create_ac_dc_bipolar_network_with_metallic_return,
                                            pp.network.create_ac_dc_back_to_back_network])
def test_ac_dc_network_with_multi_thread_access_keeps_a_working_variant_per_thread(create_network):
    """Another thread switches to variant 'v'. With multi-thread access, the working variant is per thread, so the
    main thread stays on the initial variant; without it, the switch would be seen by every thread."""
    network = create_network(allow_variant_multi_thread_access=True)
    initial_variant_id = network.get_working_variant_id()
    network.clone_variant(initial_variant_id, 'v')

    thread = threading.Thread(target=network.set_working_variant, args=('v',))
    thread.start()
    thread.join()

    assert network.get_working_variant_id() == initial_variant_id


if __name__ == '__main__':
    unittest.main()
