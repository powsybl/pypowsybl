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

import pandas as pd
import pytest

import pypowsybl as pp
from pypowsybl import PyPowsyblError
from pypowsybl.network import CgmesChangeExportKind, UnsupportedChangeBehavior

PARTIAL = CgmesChangeExportKind.PARTIAL
DIFFERENCE = CgmesChangeExportKind.DIFFERENCE
USE_PREVIOUS_VALUES = {'iidm.import.cgmes.use-previous-values-during-update': 'true'}
COLUMNS = ['subject', 'predicate', 'object', 'resource']


@pytest.fixture(scope='module')
def cgmes_model():
    """
    A CGMES model built in code: the export of a factory network.
    """
    network = pp.network.create_four_substations_node_breaker_network()
    return network.save_to_binary_buffer('CGMES').getvalue()


def load(cgmes_model):
    return pp.network.load_from_binary_buffer(io.BytesIO(cgmes_model))


def statements(*rows):
    return pd.DataFrame(list(rows), columns=COLUMNS)


def partial_statements():
    """
    The statements of the partial SSH of two changes: the active power of the load LD1 is 90 MW,
    and the breaker S1VL2_LD2_BREAKER is open. All the SSH properties of each changed object.
    """
    return statements(
        ('_LD1', 'rdf:type', 'EnergyConsumer', True),
        ('_LD1', 'EnergyConsumer.p', '90', False),
        ('_LD1', 'EnergyConsumer.q', '10', False),
        ('_LD1_EC_T_1', 'rdf:type', 'Terminal', True),
        ('_LD1_EC_T_1', 'ACDCTerminal.connected', 'true', False),
        ('_S1VL2_LD2_BREAKER', 'rdf:type', 'Breaker', True),
        ('_S1VL2_LD2_BREAKER', 'Switch.open', 'true', False),
        ('_S1VL2_LD2_BREAKER_SW_T_1', 'rdf:type', 'Terminal', True),
        ('_S1VL2_LD2_BREAKER_SW_T_1', 'ACDCTerminal.connected', 'true', False),
        ('_S1VL2_LD2_BREAKER_SW_T_2', 'rdf:type', 'Terminal', True),
        ('_S1VL2_LD2_BREAKER_SW_T_2', 'ACDCTerminal.connected', 'true', False))


def reverse_statements():
    """
    The changed properties only, before the changes, with no class.
    """
    return statements(
        ('_LD1', 'EnergyConsumer.p', '80', False),
        ('_S1VL2_LD2_BREAKER', 'Switch.open', 'false', False))


def forward_statements():
    """
    The changed properties only, after the changes, with no class.
    """
    return statements(
        ('_LD1', 'EnergyConsumer.p', '90', False),
        ('_S1VL2_LD2_BREAKER', 'Switch.open', 'true', False))


def record_the_same_changes(network):
    with network.event_recorder() as recorder:
        network.update_loads(id='LD1', p0=90.0)
        network.update_switches(id='S1VL2_LD2_BREAKER', open=True)
    return recorder


def ssh_model_id(network):
    models = network.get_extensions('cgmesMetadataModels')
    return models[models.cgmes_subset == 'STEADY_STATE_HYPOTHESIS'].index[0]


def without_creation_time(ssh):
    return re.sub(r'<md:Model\.created>.*</md:Model\.created>', '', ssh)


def without_creation_time_and_id(difference):
    return re.sub(r'<dm:DifferenceModel rdf:about="[^"]*"', '<dm:DifferenceModel', without_creation_time(difference))


def zip_entries(buffer):
    with zipfile.ZipFile(buffer) as zip_file:
        return {name: zip_file.read(name).decode('utf-8') for name in zip_file.namelist()}


def test_partial_ssh_of_statements_is_the_partial_ssh_of_the_recorder(cgmes_model):
    sender = load(cgmes_model)
    from_statements = sender.save_to_string('CGMES', kind=PARTIAL, statements=partial_statements())
    recorder = record_the_same_changes(sender)
    from_recorder = sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL)
    assert without_creation_time(from_statements) == without_creation_time(from_recorder)


def test_receiver_applies_the_partial_ssh_of_statements(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    sender.save(tmp_path / 'partial', format='CGMES', kind=PARTIAL, statements=partial_statements())
    assert [f.name for f in tmp_path.iterdir()] == ['partial_SSH.xml']
    receiver.update_from_file(tmp_path / 'partial_SSH.xml', parameters=USE_PREVIOUS_VALUES)
    assert receiver.get_loads().loc['LD1', 'p0'] == 90.0
    assert receiver.get_switches().loc['S1VL2_LD2_BREAKER', 'open']


def test_the_three_save_forms_give_the_same_partial_ssh_of_statements(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    sender.save(tmp_path / 'partial', format='CGMES', kind=PARTIAL, statements=partial_statements())
    from_file = (tmp_path / 'partial_SSH.xml').read_text(encoding='utf-8')
    from_string = sender.save_to_string('CGMES', kind=PARTIAL, statements=partial_statements())
    entries = zip_entries(sender.save_to_binary_buffer('CGMES', kind=PARTIAL, statements=partial_statements()))
    assert list(entries) == ['file_SSH.xml']
    assert without_creation_time(from_string) == without_creation_time(from_file)
    assert without_creation_time(entries['file_SSH.xml']) == without_creation_time(from_file)


def test_partial_ssh_of_statements_contains_the_given_properties_only(cgmes_model):
    sender = load(cgmes_model)
    ssh = sender.save_to_string('CGMES', kind=PARTIAL, statements=statements(
        ('_LD1', 'rdf:type', 'EnergyConsumer', True),
        ('_LD1', 'EnergyConsumer.p', '90', False)))
    assert '<cim:EnergyConsumer.p>90</cim:EnergyConsumer.p>' in ssh
    assert 'EnergyConsumer.q' not in ssh
    assert 'Terminal' not in ssh


def test_subject_without_class_raises_and_creates_no_file(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    with pytest.raises(PyPowsyblError, match='_LD1'):
        sender.save(tmp_path / 'partial', format='CGMES', kind=PARTIAL,
                    statements=statements(('_LD1', 'EnergyConsumer.p', '90', False)))
    assert not list(tmp_path.iterdir())


def test_difference_of_statements_is_the_difference_of_the_recorder(cgmes_model):
    sender = load(cgmes_model)
    supersedes = {'SSH': [ssh_model_id(sender)]}
    from_statements = sender.save_to_string('CGMES', kind=DIFFERENCE, supersedes=supersedes,
                                            reverse_statements=reverse_statements(),
                                            forward_statements=forward_statements())
    recorder = record_the_same_changes(sender)
    from_recorder = sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes)
    assert without_creation_time_and_id(from_statements) == without_creation_time_and_id(from_recorder)


def test_receiver_applies_the_difference_of_statements(cgmes_model):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    difference = sender.save_to_string('CGMES', kind=DIFFERENCE, supersedes={'SSH': [ssh_model_id(sender)]},
                                       reverse_statements=reverse_statements(),
                                       forward_statements=forward_statements())
    receiver.update_from_string('difference_SSH.xml', difference)
    assert receiver.get_loads().loc['LD1', 'p0'] == 90.0
    assert receiver.get_switches().loc['S1VL2_LD2_BREAKER', 'open']


def test_unsupported_subject_of_a_difference(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    supersedes = {'SSH': [ssh_model_id(sender)]}
    reverse = pd.concat([reverse_statements(), statements(('_UNKNOWN', 'EnergyConsumer.p', '1', False))])
    forward = pd.concat([forward_statements(), statements(('_UNKNOWN', 'EnergyConsumer.p', '2', False))])
    with pytest.raises(PyPowsyblError, match='_UNKNOWN'):
        sender.save(tmp_path / 'difference', format='CGMES', kind=DIFFERENCE, supersedes=supersedes,
                    reverse_statements=reverse, forward_statements=forward)
    assert not list(tmp_path.iterdir())
    ignored = sender.save_to_string('CGMES', kind=DIFFERENCE, supersedes=supersedes,
                                    reverse_statements=reverse, forward_statements=forward,
                                    unsupported_change_behavior=UnsupportedChangeBehavior.IGNORE)
    supported_only = sender.save_to_string('CGMES', kind=DIFFERENCE, supersedes=supersedes,
                                           reverse_statements=reverse_statements(),
                                           forward_statements=forward_statements())
    assert without_creation_time_and_id(ignored) == without_creation_time_and_id(supported_only)


def test_recorder_and_statements_together_raise(cgmes_model):
    sender = load(cgmes_model)
    recorder = record_the_same_changes(sender)
    with pytest.raises(PyPowsyblError, match='more than one input'):
        sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL, statements=partial_statements())


def test_statements_need_cgmes_and_their_kind(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    with pytest.raises(ValueError, match='CGMES'):
        sender.save(tmp_path / 'partial.xiidm', format='XIIDM', kind=PARTIAL, statements=partial_statements())
    with pytest.raises(ValueError, match='needs a kind'):
        sender.save_to_string('CGMES', statements=partial_statements())
    with pytest.raises(ValueError, match='statements needs the kind CgmesChangeExportKind.PARTIAL'):
        sender.save_to_string('CGMES', kind=DIFFERENCE, statements=partial_statements())
    with pytest.raises(ValueError, match='need the kind CgmesChangeExportKind.DIFFERENCE'):
        sender.save_to_string('CGMES', kind=PARTIAL, reverse_statements=reverse_statements(),
                              forward_statements=forward_statements())
    with pytest.raises(ValueError, match='must be given together'):
        sender.save_to_binary_buffer('CGMES', kind=DIFFERENCE, reverse_statements=reverse_statements())
    with pytest.raises(ValueError, match='kind needs a recorder or statements'):
        sender.save_to_string('CGMES', kind=PARTIAL)
    assert not list(tmp_path.iterdir())
