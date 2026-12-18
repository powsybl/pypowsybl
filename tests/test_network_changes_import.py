#
# Copyright (c) 2026, Elia Group (http://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import io
import re
import zipfile

import pytest

import pypowsybl as pp
from pypowsybl import PyPowsyblError
from pypowsybl.network import CgmesChangeExportKind

DIFFERENCE = CgmesChangeExportKind.DIFFERENCE
IGNORE = {'iidm.import.cgmes.difference-conflict-behavior': 'IGNORE'}


@pytest.fixture(scope='module')
def cgmes_model():
    """
    A CGMES model built in code: the export of a factory network.
    """
    network = pp.network.create_four_substations_node_breaker_network()
    return network.save_to_binary_buffer('CGMES').getvalue()


def load(cgmes_model):
    return pp.network.load_from_binary_buffer(io.BytesIO(cgmes_model))


def ssh_model(network):
    """
    The SSH model of the network, from the cgmesMetadataModels extension.
    """
    models = network.get_extensions('cgmesMetadataModels')
    return models[models.cgmes_subset == 'STEADY_STATE_HYPOTHESIS']


def ssh_data(network):
    """
    The SSH data that the tests change, and the SSH model of the network.
    """
    return {'loads': network.get_loads()[['p0', 'q0']],
            'generators': network.get_generators()[['target_p', 'target_v', 'target_q']],
            'switches': network.get_switches()[['open']],
            'ssh_model': ssh_model(network)}


def assert_same_ssh_data(actual, expected):
    for name, dataframe in expected.items():
        assert actual[name].equals(dataframe), name


def difference_of_changes(sender, supersedes=None):
    """
    Changes the sender, and gives the difference of the changes.
    """
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
        sender.update_generators(id='GH1', target_p=150.0)
        sender.update_switches(id='S1VL2_LD2_BREAKER', open=True)
    return sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE,
                                 supersedes={'SSH': [ssh_model(sender).index[0]]} if supersedes is None else supersedes)


def update_from_file(receiver, difference, tmp_path, parameters=None):
    path = tmp_path / 'difference_SSH.xml'
    path.write_text(difference, encoding='utf-8')
    receiver.update_from_file(path, parameters=parameters)


def update_from_binary_buffer(receiver, difference, tmp_path, parameters=None):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as zip_file:
        zip_file.writestr('difference_SSH.xml', difference)
    receiver.update_from_binary_buffer(buffer, parameters=parameters)


def update_from_string(receiver, difference, tmp_path, parameters=None):  # pylint: disable=unused-argument
    receiver.update_from_string('difference_SSH.xml', difference, parameters=parameters)


UPDATES = [update_from_file, update_from_binary_buffer, update_from_string]


@pytest.mark.parametrize('update', UPDATES)
def test_round_trip_from_sender_to_receiver(cgmes_model, tmp_path, update):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    difference = difference_of_changes(sender)
    update(receiver, difference, tmp_path)
    assert receiver.get_loads().loc['LD1', 'p0'] == 90.0
    assert receiver.get_generators().loc['GH1', 'target_p'] == 150.0
    assert receiver.get_switches().loc['S1VL2_LD2_BREAKER', 'open']
    sent = ssh_data(sender)
    received = ssh_data(receiver)
    for name in ('loads', 'generators', 'switches'):
        assert received[name].equals(sent[name]), name


def test_round_trip_from_the_zip_of_save_to_binary_buffer(cgmes_model):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    buffer = sender.save_to_binary_buffer('CGMES', recorder=recorder, kind=DIFFERENCE,
                                          supersedes={'SSH': [ssh_model(sender).index[0]]})
    receiver.update_from_binary_buffer(buffer)
    assert receiver.get_loads().loc['LD1', 'p0'] == 90.0


def test_ssh_model_of_the_receiver_takes_the_id_and_the_version_of_the_difference(cgmes_model):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    difference = sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE,
                                       supersedes={'SSH': [ssh_model(sender).index[0]]},
                                       parameters={'iidm.export.cgmes.model-version': '5'})
    difference_id = re.search(r'<dm:DifferenceModel rdf:about="([^"]*)"', difference).group(1)
    assert ssh_model(receiver).index[0] != difference_id

    receiver.update_from_string('difference_SSH.xml', difference)
    model = ssh_model(receiver)
    assert model.index[0] == difference_id
    assert model['version'].iloc[0] == 5


def test_wrong_supersedes_raises_and_leaves_the_network_unchanged(cgmes_model):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    difference = difference_of_changes(sender, {'SSH': ['urn:uuid:00000000-0000-0000-0000-000000000000']})
    before = ssh_data(receiver)
    with pytest.raises(PyPowsyblError, match='urn:uuid:00000000-0000-0000-0000-000000000000'):
        receiver.update_from_string('difference_SSH.xml', difference)
    with pytest.raises(PyPowsyblError, match='urn:uuid:00000000-0000-0000-0000-000000000000'):
        receiver.update_from_string('difference_SSH.xml', difference, parameters=IGNORE)
    assert_same_ssh_data(ssh_data(receiver), before)


def test_conflict_raises_by_default_and_is_overwritten_with_ignore(cgmes_model):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    difference = difference_of_changes(sender)
    # The receiver changes LD1: its value is not the reverse value of the difference
    receiver.update_loads(id='LD1', p0=85.0)
    before = ssh_data(receiver)
    with pytest.raises(PyPowsyblError, match='LD1'):
        receiver.update_from_string('difference_SSH.xml', difference)
    assert_same_ssh_data(ssh_data(receiver), before)

    # With IGNORE, the forward values replace the current values of the receiver
    receiver.update_from_string('difference_SSH.xml', difference, parameters=IGNORE)
    assert receiver.get_loads().loc['LD1', 'p0'] == 90.0
    assert receiver.get_generators().loc['GH1', 'target_p'] == 150.0
    assert receiver.get_switches().loc['S1VL2_LD2_BREAKER', 'open']


def test_unsupported_change_raises_by_default_and_is_skipped_with_ignore(cgmes_model):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    # A subject that the receiver does not know
    difference = difference_of_changes(sender).replace('#_LD1', '#_UNKNOWN')
    before = ssh_data(receiver)
    with pytest.raises(PyPowsyblError, match='UNKNOWN'):
        receiver.update_from_string('difference_SSH.xml', difference)
    assert_same_ssh_data(ssh_data(receiver), before)

    receiver.update_from_string('difference_SSH.xml', difference, parameters=IGNORE)
    assert receiver.get_loads().loc['LD1', 'p0'] == 80.0
    assert receiver.get_generators().loc['GH1', 'target_p'] == 150.0
    assert receiver.get_switches().loc['S1VL2_LD2_BREAKER', 'open']


def test_failed_apply_leaves_the_network_unchanged(cgmes_model):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id=['LD1', 'LD2'], p0=[90.0, 70.0])
    difference = sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE,
                                       supersedes={'SSH': [ssh_model(sender).index[0]]})
    # A forward value that the network refuses: the apply fails after the plan
    forward = difference.index('forwardDifferences')
    ld2 = difference.index('#_LD2', forward)
    invalid = difference[:ld2] + re.sub(r'<cim:EnergyConsumer\.p>[^<]*<', '<cim:EnergyConsumer.p>NaN<',
                                        difference[ld2:], count=1)
    before = ssh_data(receiver)
    with pytest.raises(PyPowsyblError, match="the SSH update fails: Load 'LD2': p0 is invalid"):
        receiver.update_from_string('difference_SSH.xml', invalid)
    assert_same_ssh_data(ssh_data(receiver), before)
