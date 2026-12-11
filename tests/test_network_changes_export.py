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
import xml.etree.ElementTree as ET

import pytest

import pypowsybl as pp
from pypowsybl import PyPowsyblError
from pypowsybl.network import CgmesChangeExportKind, UnsupportedChangeBehavior

PARTIAL = CgmesChangeExportKind.PARTIAL
DIFFERENCE = CgmesChangeExportKind.DIFFERENCE
USE_PREVIOUS_VALUES = {'iidm.import.cgmes.use-previous-values-during-update': 'true'}


@pytest.fixture(scope='module')
def cgmes_model():
    """
    A CGMES model built in code: the export of a factory network.
    """
    network = pp.network.create_four_substations_node_breaker_network()
    return network.save_to_binary_buffer('CGMES').getvalue()


def load(cgmes_model):
    return pp.network.load_from_binary_buffer(io.BytesIO(cgmes_model))


def without_creation_time(ssh):
    """
    The header contains the time of the export. Remove it to compare two exports.
    """
    return re.sub(r'<md:Model\.created>.*</md:Model\.created>', '', ssh)


def zip_entries(buffer):
    with zipfile.ZipFile(buffer) as zip_file:
        return {name: zip_file.read(name).decode('utf-8') for name in zip_file.namelist()}


def test_round_trip_from_sender_to_receiver(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
        sender.update_generators(id='GH1', target_p=150.0)
        sender.update_switches(id='S1VL2_LD2_BREAKER', open=True)
    sender.save(tmp_path / 'partial', format='CGMES', recorder=recorder, kind=PARTIAL)
    assert [f.name for f in tmp_path.iterdir()] == ['partial_SSH.xml']

    receiver.update_from_file(tmp_path / 'partial_SSH.xml', parameters=USE_PREVIOUS_VALUES)
    assert receiver.get_loads().loc['LD1', 'p0'] == 90.0
    assert receiver.get_generators().loc['GH1', 'target_p'] == 150.0
    assert receiver.get_switches().loc['S1VL2_LD2_BREAKER', 'open']
    assert receiver.get_loads()[['p0', 'q0']].equals(sender.get_loads()[['p0', 'q0']])
    assert receiver.get_generators()['target_p'].equals(sender.get_generators()['target_p'])
    assert receiver.get_switches()['open'].equals(sender.get_switches()['open'])


def test_partial_ssh_contains_the_changed_equipment_only(cgmes_model):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    ssh = sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL)
    assert '<md:FullModel' in ssh
    assert 'LD1' in ssh
    assert 'LD2' not in ssh
    assert 'GH1' not in ssh


def test_save_without_recorder_is_unchanged(tmp_path):
    network = pp.network.create_four_substations_node_breaker_network()
    network.save(tmp_path / 'positional.xiidm', 'XIIDM', {}, None)
    assert (tmp_path / 'positional.xiidm').read_text(encoding='utf-8') == network.save_to_string('XIIDM', {}, None)
    entries = zip_entries(network.save_to_binary_buffer('CGMES'))
    assert sorted(entries) == ['file_EQ.xml', 'file_SSH.xml', 'file_SV.xml', 'file_TP.xml']


def test_the_three_save_forms_give_the_same_ssh(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
        sender.update_generators(id='GH1', target_p=150.0)
    sender.save(tmp_path / 'partial', format='CGMES', recorder=recorder, kind=PARTIAL)
    from_file = (tmp_path / 'partial_SSH.xml').read_text(encoding='utf-8')
    from_string = sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL)
    entries = zip_entries(sender.save_to_binary_buffer('CGMES', recorder=recorder, kind=PARTIAL))
    assert list(entries) == ['file_SSH.xml']
    assert without_creation_time(from_string) == without_creation_time(from_file)
    assert without_creation_time(entries['file_SSH.xml']) == without_creation_time(from_file)


def test_no_profile_and_ssh_profile_give_the_same_file(cgmes_model):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    default = sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL)
    ssh = sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL,
                                parameters={'iidm.export.cgmes.profiles': 'SSH'})
    assert without_creation_time(ssh) == without_creation_time(default)


def test_unsupported_profile_raises(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    with pytest.raises(PyPowsyblError, match=r'EQ.*\[SSH\]'):
        sender.save(tmp_path / 'partial', format='CGMES', recorder=recorder, kind=PARTIAL,
                    parameters={'iidm.export.cgmes.profiles': 'EQ,SSH'})
    assert not list(tmp_path.iterdir())


def test_parameter_without_setter_raises(cgmes_model):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    with pytest.raises(PyPowsyblError, match="iidm.export.cgmes.naming-strategy.*Accepted parameters"):
        sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL,
                              parameters={'iidm.export.cgmes.naming-strategy': 'identity'})


def test_header_parameters_change_the_header(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    sender.save(tmp_path / 'partial', format='CGMES', recorder=recorder, kind=PARTIAL,
                parameters={'iidm.export.cgmes.model-version': '7',
                            'iidm.export.cgmes.model-description': 'Partial SSH',
                            'iidm.export.cgmes.modeling-authority-set': 'http://example.com/mas',
                            'iidm.export.cgmes.base-name': 'changes'})
    ssh = (tmp_path / 'changes_SSH.xml').read_text(encoding='utf-8')
    assert '<md:Model.version>7</md:Model.version>' in ssh
    assert '<md:Model.description>Partial SSH</md:Model.description>' in ssh
    assert '<md:Model.modelingAuthoritySet>http://example.com/mas</md:Model.modelingAuthoritySet>' in ssh


def test_last_value_wins(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    receiver = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
        sender.update_loads(id='LD1', p0=95.0)
    sender.save(tmp_path / 'partial', format='CGMES', recorder=recorder, kind=PARTIAL)
    receiver.update_from_file(tmp_path / 'partial_SSH.xml', parameters=USE_PREVIOUS_VALUES)
    assert receiver.get_loads().loc['LD1', 'p0'] == 95.0


def test_change_on_another_variant_is_unsupported(cgmes_model):
    sender = load(cgmes_model)
    sender.clone_variant('InitialState', 'other')
    with sender.event_recorder() as recorder:
        with sender.working_variant('other'):
            sender.update_loads(id='LD1', p0=90.0)
    with pytest.raises(PyPowsyblError):
        sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL)
    ssh = sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL,
                                unsupported_change_behavior=UnsupportedChangeBehavior.IGNORE)
    assert 'LD1' not in ssh


def test_fail_creates_no_file(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
        sender.update_lines(id='LINE_S2S3', r=1.0)
    with pytest.raises(PyPowsyblError):
        sender.save(tmp_path / 'partial', format='CGMES', recorder=recorder, kind=PARTIAL,
                    unsupported_change_behavior=UnsupportedChangeBehavior.FAIL)
    assert not list(tmp_path.iterdir())


def test_ignore_skips_the_unsupported_change(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
        sender.update_lines(id='LINE_S2S3', r=1.0)
    sender.save(tmp_path / 'partial', format='CGMES', recorder=recorder, kind=PARTIAL,
                unsupported_change_behavior=UnsupportedChangeBehavior.IGNORE)
    ssh = (tmp_path / 'partial_SSH.xml').read_text(encoding='utf-8')
    assert 'LD1' in ssh
    assert 'LINE_S2S3' not in ssh


def test_recorder_needs_cgmes_and_a_kind(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    with pytest.raises(ValueError, match='CGMES'):
        sender.save(tmp_path / 'partial.xiidm', format='XIIDM', recorder=recorder, kind=PARTIAL)
    with pytest.raises(ValueError, match='kind'):
        sender.save_to_string('CGMES', recorder=recorder)
    with pytest.raises(ValueError, match='report node'):
        sender.save_to_binary_buffer('CGMES', report_node=pp.report.ReportNode(), recorder=recorder, kind=PARTIAL)
    with pytest.raises(ValueError, match='recorder'):
        sender.save_to_string('CGMES', kind=PARTIAL)
    assert not list(tmp_path.iterdir())


def ssh_model_id(network):
    """
    The id of the SSH model of the network, from the cgmesMetadataModels extension.
    """
    models = network.get_extensions('cgmesMetadataModels')
    return models[models.cgmes_subset == 'STEADY_STATE_HYPOTHESIS'].index[0]


def without_creation_time_and_id(difference):
    """
    The header of a difference contains the time of the export and a new id. Remove them to compare two exports.
    """
    return re.sub(r'<dm:DifferenceModel rdf:about="[^"]*"', '<dm:DifferenceModel', without_creation_time(difference))


def local_name(tag):
    return tag.rsplit('}', 1)[-1]


def differences(difference):
    """
    The reverse and the forward differences: for each subject, the value of each property.
    """
    result = {}
    for element in ET.fromstring(difference).iter():
        if local_name(element.tag) in ('reverseDifferences', 'forwardDifferences'):
            result[local_name(element.tag)] = {
                description.get('{http://www.w3.org/1999/02/22-rdf-syntax-ns#}about'):
                    {local_name(p.tag): p.text or p.get('{http://www.w3.org/1999/02/22-rdf-syntax-ns#}resource') for p in description}
                for description in element}
    return result['reverseDifferences'], result['forwardDifferences']


def test_difference_gives_the_reverse_and_the_forward_of_a_change(cgmes_model):
    sender = load(cgmes_model)
    ssh_id = ssh_model_id(sender)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    difference = sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE, supersedes={'SSH': [ssh_id]})
    assert '<dm:DifferenceModel' in difference
    assert f'<md:Model.Supersedes rdf:resource="{ssh_id}"/>' in difference
    reverse, forward = differences(difference)
    assert list(reverse) == ['#_LD1']
    assert list(forward) == ['#_LD1']
    assert float(reverse['#_LD1']['EnergyConsumer.p']) == 80.0
    assert float(forward['#_LD1']['EnergyConsumer.p']) == 90.0


def test_change_and_undo_give_an_empty_difference(cgmes_model):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
        sender.update_loads(id='LD1', p0=80.0)
    difference = sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE,
                                       supersedes={'SSH': [ssh_model_id(sender)]})
    assert differences(difference) == ({}, {})


def test_difference_without_supersedes_raises_and_creates_no_file(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    with pytest.raises(PyPowsyblError, match='no superseded model'):
        sender.save(tmp_path / 'difference', format='CGMES', recorder=recorder, kind=DIFFERENCE)
    with pytest.raises(PyPowsyblError, match='no superseded model'):
        sender.save(tmp_path / 'difference', format='CGMES', recorder=recorder, kind=DIFFERENCE, supersedes={'SSH': []})
    assert not list(tmp_path.iterdir())


def test_difference_profiles(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    supersedes = {'SSH': [ssh_model_id(sender)]}
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    default = sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes)
    ssh = sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes,
                                parameters={'iidm.export.cgmes.profiles': 'SSH'})
    assert without_creation_time_and_id(ssh) == without_creation_time_and_id(default)
    with pytest.raises(PyPowsyblError, match=r'EQ.*\[SSH\]'):
        sender.save(tmp_path / 'difference', format='CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes,
                    parameters={'iidm.export.cgmes.profiles': 'EQ,SSH'})
    with pytest.raises(PyPowsyblError, match=r'EQ.*not exported.*\[SSH\]'):
        sender.save(tmp_path / 'difference', format='CGMES', recorder=recorder, kind=DIFFERENCE,
                    supersedes={'SSH': supersedes['SSH'], 'EQ': ['eqId']})
    assert not list(tmp_path.iterdir())


def test_ignore_leaves_out_the_unsupported_change_and_the_reverse_keeps_its_old_value(cgmes_model):
    sender = load(cgmes_model)
    supersedes = {'SSH': [ssh_model_id(sender)]}
    with sender.event_recorder() as recorder:
        sender.update_generators(id='GH1', target_p=0.0)
        sender.update_generators(id='GH1', min_p=-100.0, max_p=0.0)
    with pytest.raises(PyPowsyblError):
        sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes)
    ignored = sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes,
                                    unsupported_change_behavior=UnsupportedChangeBehavior.IGNORE)
    reverse, forward = differences(ignored)
    assert float(reverse['#_GH1']['RotatingMachine.p']) == -85.357
    assert float(forward['#_GH1']['RotatingMachine.p']) == 0.0

    # The difference is the same as the difference of the supported change only
    supported_only = load(cgmes_model)
    with supported_only.event_recorder() as recorder:
        supported_only.update_generators(id='GH1', target_p=0.0)
    assert differences(ignored) == differences(
        supported_only.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes))


def test_the_three_save_forms_give_the_same_difference(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    supersedes = {'SSH': [ssh_model_id(sender)]}
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
        sender.update_generators(id='GH1', target_p=150.0)
    sender.save(tmp_path / 'difference', format='CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes)
    assert [f.name for f in tmp_path.iterdir()] == ['difference_SSH.xml']
    from_file = (tmp_path / 'difference_SSH.xml').read_text(encoding='utf-8')
    from_string = sender.save_to_string('CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes)
    entries = zip_entries(sender.save_to_binary_buffer('CGMES', recorder=recorder, kind=DIFFERENCE, supersedes=supersedes))
    assert list(entries) == ['file_SSH.xml']
    assert without_creation_time_and_id(from_string) == without_creation_time_and_id(from_file)
    assert without_creation_time_and_id(entries['file_SSH.xml']) == without_creation_time_and_id(from_file)


def test_supersedes_needs_a_recorder_and_the_kind_difference(cgmes_model, tmp_path):
    sender = load(cgmes_model)
    supersedes = {'SSH': [ssh_model_id(sender)]}
    with sender.event_recorder() as recorder:
        sender.update_loads(id='LD1', p0=90.0)
    with pytest.raises(ValueError, match='supersedes needs a recorder'):
        sender.save(tmp_path / 'network', format='CGMES', supersedes=supersedes)
    with pytest.raises(ValueError, match='supersedes needs the kind CgmesChangeExportKind.DIFFERENCE'):
        sender.save_to_string('CGMES', recorder=recorder, kind=PARTIAL, supersedes=supersedes)
    assert not list(tmp_path.iterdir())
