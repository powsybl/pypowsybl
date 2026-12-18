#
# Copyright (c) 2026, Elia Group (http://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import pickle

import pypowsybl as pp
from pypowsybl.network import NetworkEventRecorder


def updates(recorder):
    events = recorder.get_events()
    return events[events['type'] == 'UPDATE']


def test_records_each_update_call():
    network = pp.network.create_four_substations_node_breaker_network()
    with network.event_recorder() as recorder:
        network.update_switches(id='S1VL2_LD2_BREAKER', open=True)
        network.update_generators(id='GH1', target_p=150.0)
        network.update_loads(id='LD1', p0=90.0)
    assert isinstance(recorder, NetworkEventRecorder)
    events = recorder.get_events()
    assert list(events.columns) == ['type', 'id', 'extension_name', 'attribute', 'variant_id', 'target_variant_id',
                                    'old_value', 'new_value', 'update_type', 'after']
    assert events.index.name == 'index'
    assert len(events) == 3
    assert list(events['type']) == ['UPDATE', 'UPDATE', 'UPDATE']
    assert list(events['id']) == ['S1VL2_LD2_BREAKER', 'GH1', 'LD1']
    assert list(events['attribute']) == ['open', 'targetP', 'p0']
    assert list(events['variant_id']) == ['InitialState', 'InitialState', 'InitialState']
    assert list(events['old_value']) == ['false', '85.357', '80.0']
    assert list(events['new_value']) == ['true', '150.0', '90.0']


def test_one_row_for_each_change():
    network = pp.network.create_four_substations_node_breaker_network()
    with network.event_recorder() as recorder:
        network.update_loads(id=['LD1', 'LD2'], p0=[90.0, 70.0], q0=[11.0, 12.0])
    events = recorder.get_events()
    assert len(events) == 4
    assert sorted(zip(events['id'], events['attribute'])) == [('LD1', 'p0'), ('LD1', 'q0'),
                                                               ('LD2', 'p0'), ('LD2', 'q0')]


def test_no_event_after_the_block():
    network = pp.network.create_four_substations_node_breaker_network()
    with network.event_recorder() as recorder:
        network.update_loads(id='LD1', p0=90.0)
    network.update_loads(id='LD1', p0=95.0)
    events = recorder.get_events()
    assert len(events) == 1
    assert events['new_value'].iloc[0] == '90.0'


def test_no_event_before_the_block():
    network = pp.network.create_four_substations_node_breaker_network()
    recorder = network.event_recorder()
    network.update_loads(id='LD1', p0=90.0)
    assert recorder.get_events().empty
    with recorder:
        network.update_loads(id='LD1', p0=95.0)
    assert list(recorder.get_events()['new_value']) == ['95.0']


def test_listener_removed_when_the_block_raises():
    network = pp.network.create_four_substations_node_breaker_network()
    try:
        with network.event_recorder() as recorder:
            network.update_loads(id='LD1', p0=90.0)
            raise ValueError('stop')
    except ValueError:
        pass
    network.update_loads(id='LD1', p0=95.0)
    assert len(recorder.get_events()) == 1


def test_reset():
    network = pp.network.create_four_substations_node_breaker_network()
    with network.event_recorder() as recorder:
        network.update_loads(id='LD1', p0=90.0)
        recorder.reset()
        assert recorder.get_events().empty
        network.update_loads(id='LD1', p0=95.0)
    assert list(recorder.get_events()['new_value']) == ['95.0']
    recorder.reset()
    assert recorder.get_events().empty


def test_other_event_types():
    network = pp.network.create_four_substations_node_breaker_network()
    with network.event_recorder() as recorder:
        network.add_elements_properties(id='LD1', owner='TSO')
        network.clone_variant('InitialState', 'Variant')
        network.remove_elements('LD1')
    events = recorder.get_events()
    properties = events[events['type'] == 'PROPERTIES_UPDATE']
    assert list(properties['id']) == ['LD1']
    assert list(properties['attribute']) == ['properties[owner]']
    assert list(properties['new_value']) == ['TSO']
    assert list(properties['update_type']) == ['ADDED']
    variants = events[events['type'] == 'VARIANT']
    assert variants['id'].isna().all()
    assert list(variants['variant_id']) == ['InitialState']
    assert list(variants['target_variant_id']) == ['Variant']
    assert list(variants['update_type']) == ['CREATED']
    removals = events[events['type'] == 'REMOVAL']
    assert list(removals['id']) == ['LD1', 'LD1']
    assert list(removals['after']) == [False, True]


def merged_network():
    network = pp.network.create_eurostag_tutorial_example1_network()
    network.merge(pp.network.create_four_substations_node_breaker_network())
    return network


def test_recording_continues_after_flatten():
    network = merged_network()
    with network.event_recorder() as recorder:
        network.flatten()
        network.update_loads(id='LD1', p0=90.0)
    assert list(updates(recorder)['id']) == ['LD1']


def test_detached_network_has_no_listener():
    network = merged_network()
    with network.event_recorder() as recorder:
        sub_network = network.get_sub_network('fourSubstations')
        sub_network.detach()
        sub_network.update_loads(id='LD1', p0=90.0)
        network.update_loads(id='LOAD', p0=610.0)
    assert list(updates(recorder)['id']) == ['LOAD']


def test_merged_network_has_no_listener():
    network = pp.network.create_eurostag_tutorial_example1_network()
    with network.event_recorder() as recorder:
        network.merge(pp.network.create_four_substations_node_breaker_network())
        network.update_loads(id='LOAD', p0=610.0)
    assert updates(recorder).empty


def test_unpickled_network_has_no_listener():
    network = pp.network.create_four_substations_node_breaker_network()
    with network.event_recorder() as recorder:
        copy = pickle.loads(pickle.dumps(network))
        copy.update_loads(id='LD1', p0=90.0)
        network.update_loads(id='LD1', p0=95.0)
    assert list(updates(recorder)['new_value']) == ['95.0']
