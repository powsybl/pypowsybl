Exchanging network changes
==========================

.. testsetup:: *

    import io
    import pypowsybl as pp
    from pypowsybl.network import CgmesChangeExportKind, UnsupportedChangeBehavior

Recording the changes
---------------------

A network event recorder records the events of a network: the creations, the removals and the changes
of the network elements. The recorder mirrors the Java class ``NetworkEventRecorder`` of powsybl-core.

Get a recorder with :meth:`Network.event_recorder <pypowsybl.network.Network.event_recorder>`,
and use it in a ``with`` block:

- At the start of the block, the recorder becomes a listener of the network.
- At the end of the block, the recorder stops to be a listener. This occurs also when the block raises an error.
- The recorder keeps its events after the block.

.. doctest::
    :options: +NORMALIZE_WHITESPACE

    >>> network = pp.network.create_four_substations_node_breaker_network()
    >>> with network.event_recorder() as recorder:
    ...     network.update_switches(id='S1VL2_LD2_BREAKER', open=True)
    ...     network.update_generators(id='GH1', target_p=150.0)
    ...     network.update_loads(id='LD1', p0=90.0)
    >>> events = recorder.get_events()
    >>> events[['type', 'id', 'attribute', 'old_value', 'new_value']]
             type                 id attribute old_value new_value
    index
    0      UPDATE  S1VL2_LD2_BREAKER      open     false      true
    1      UPDATE                GH1   targetP    85.357     150.0
    2      UPDATE                LD1        p0      80.0      90.0

:meth:`NetworkEventRecorder.get_events <pypowsybl.network.NetworkEventRecorder.get_events>`
gives one row for each event, in the order of their occurrence.
An ``update_*`` call gives one event for each changed attribute of each element.
The attribute names and the values come from powsybl-core: they are the names of the IIDM attributes,
and the values are strings.

A change out of the ``with`` block gives no event:

.. doctest::

    >>> network.update_loads(id='LD1', p0=95.0)
    >>> len(recorder.get_events())
    3

:meth:`NetworkEventRecorder.reset <pypowsybl.network.NetworkEventRecorder.reset>` removes all the events:

.. doctest::

    >>> recorder.reset()
    >>> recorder.get_events().empty
    True

Effect of the methods that change the Java network
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The recorder listens to the Java network that the Python network has at the start of the ``with`` block.
Some methods give a new Java network to the Python network:

- :meth:`Network.flatten <pypowsybl.network.Network.flatten>` keeps the same Java network.
  The recording continues.
- :meth:`Network.detach <pypowsybl.network.Network.detach>` gives a new Java network to the detached sub network.
  The detached network has no listener. Its changes give no event.
- :meth:`Network.merge <pypowsybl.network.Network.merge>` gives a new Java network.
  The merged network has no listener. Its changes give no event.
- Pickle gives a new Java network. The unpickled network has no listener.

To record the changes of the new network, use a new ``with`` block on it.

.. _network-changes-export:

Exporting a partial SSH file
----------------------------

A partial SSH file contains the SSH data of the changed equipment only.
A receiver that has loaded the same CGMES model applies it, and it does not have to read the full network again.

To export the changes of a recorder, give the recorder to :meth:`Network.save <pypowsybl.network.Network.save>`,
:meth:`Network.save_to_string <pypowsybl.network.Network.save_to_string>` or
:meth:`Network.save_to_binary_buffer <pypowsybl.network.Network.save_to_binary_buffer>`, with the format ``CGMES``
and the kind ``CgmesChangeExportKind.PARTIAL``. The export uses the CGMES export of powsybl-core:
``SshExportedIdentifiables.fromEvents``, ``CgmesExportContext.setSshExportedIdentifiables``
and ``SteadyStateHypothesisExport.write``.

In this example, the sender and the receiver load the same CGMES model:

.. doctest::

    >>> model = pp.network.create_four_substations_node_breaker_network().save_to_binary_buffer('CGMES').getvalue()
    >>> sender = pp.network.load_from_binary_buffer(io.BytesIO(model))
    >>> receiver = pp.network.load_from_binary_buffer(io.BytesIO(model))
    >>> with sender.event_recorder() as recorder:
    ...     sender.update_loads(id='LD1', p0=90.0)
    ...     sender.update_generators(id='GH1', target_p=150.0)
    >>> sender.save('/tmp/partial', format='CGMES', recorder=recorder, kind=CgmesChangeExportKind.PARTIAL,
    ...             unsupported_change_behavior=UnsupportedChangeBehavior.FAIL,
    ...             parameters={'iidm.export.cgmes.model-description': 'Partial SSH'})

The export writes the file ``/tmp/partial_SSH.xml``.
The receiver applies it with :meth:`Network.update_from_file <pypowsybl.network.Network.update_from_file>`.
The import parameter ``iidm.import.cgmes.use-previous-values-during-update`` keeps the current values
of the receiver for all the data that the partial SSH file does not contain:

.. doctest::

    >>> receiver.update_from_file('/tmp/partial_SSH.xml',
    ...                           parameters={'iidm.import.cgmes.use-previous-values-during-update': 'true'})
    >>> float(receiver.get_loads().loc['LD1', 'p0'])
    90.0
    >>> float(receiver.get_generators().loc['GH1', 'target_p'])
    150.0

To write the partial SSH into an open text file, use :meth:`Network.save_to_string <pypowsybl.network.Network.save_to_string>`:

.. code-block:: python

    with open('partial.ssh', 'w', encoding='utf-8') as f:
        f.write(sender.save_to_string('CGMES', recorder=recorder, kind=CgmesChangeExportKind.PARTIAL))

Content of the file:

- The file has the header of a full SSH file (``md:FullModel``).
- Each changed equipment writes all its SSH data, with the values of the network at the export.
  If a value changes more than once, the file contains the last value.
- If no equipment has changed, the file contains only the header.

Unsupported changes
^^^^^^^^^^^^^^^^^^^

A partial SSH file contains only the changes of SSH data. The other changes are unsupported,
for example the creation or the removal of an element, a change of equipment data such as the resistance of a line,
or a change of a property. The CGMES export documentation of powsybl-core gives the list of the supported changes.

The exported variant is the working variant of the network. A change recorded on another variant is unsupported.

``unsupported_change_behavior`` tells what to do with an unsupported change:

- ``UnsupportedChangeBehavior.FAIL`` (default): raise an error at the first unsupported change.
  The export creates no file.
- ``UnsupportedChangeBehavior.IGNORE``: log a warning for each unsupported change, and leave it out of the export.

Export parameters and profiles
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

With a recorder, the export accepts only these export parameters of the CGMES format:

- ``iidm.export.cgmes.model-version``, ``iidm.export.cgmes.model-description`` and
  ``iidm.export.cgmes.modeling-authority-set``: the values of the header.
- ``iidm.export.cgmes.base-name``: the base name of the files. By default, the base name comes from the file
  given to ``save``, as in the export of the network.
- ``iidm.export.cgmes.profiles``: the exported profiles.

Another parameter raises an error. The other values of the header come from the ``cgmesMetadataModels`` extension
of the network, as in the export of the network.

The export writes one file for each profile, with the name ``<base name>_<profile>.xml``.
Without ``iidm.export.cgmes.profiles``, the export writes all the supported profiles.
Today, the only supported profile is ``SSH``. Another profile raises an error.
A later version can support more profiles. Thus, a script that must always give the same files
gives ``'iidm.export.cgmes.profiles': 'SSH'``.
:meth:`Network.save_to_string <pypowsybl.network.Network.save_to_string>` accepts one file only, thus one profile only.

Other limits:

- A report node is not supported with a recorder.
- :meth:`Network.save_to_binary_buffer <pypowsybl.network.Network.save_to_binary_buffer>` gives a zip file,
  as for the export of the network.

.. _network-changes-difference-export:

Exporting a difference model
----------------------------

A difference model (IEC 61970-552) contains the changes of the SSH data of the changed equipment.
For each changed CGMES object, it gives the SSH data before the changes (the reverse differences)
and after the changes (the forward differences).
A receiver that has the SSH data before the changes applies the difference.

The export of a difference uses the same methods as the export of a partial SSH file, with the kind
``CgmesChangeExportKind.DIFFERENCE``. It uses the CGMES export of powsybl-core:
``CgmesExportContext.setSshDifferenceEvents``, ``CgmesExport.initializeModelForExport``,
``CgmesMetadataModel.addSupersedes`` and ``SteadyStateHypothesisExport.write``.

A receiver applies a difference only on the model that it supersedes.
Thus the export needs the argument ``supersedes``: the ids of the superseded models, for each profile.
In this example, the difference supersedes the SSH model that the sender has loaded:

.. doctest::

    >>> sender = pp.network.load_from_binary_buffer(io.BytesIO(model))
    >>> models = sender.get_extensions('cgmesMetadataModels')
    >>> ssh_id = models[models.cgmes_subset == 'STEADY_STATE_HYPOTHESIS'].index[0]
    >>> with sender.event_recorder() as recorder:
    ...     sender.update_loads(id='LD1', p0=90.0)
    >>> sender.save('/tmp/difference', format='CGMES', recorder=recorder, kind=CgmesChangeExportKind.DIFFERENCE,
    ...             supersedes={'SSH': [ssh_id]},
    ...             parameters={'iidm.export.cgmes.model-description': 'SSH difference'})

The export writes the file ``/tmp/difference_SSH.xml``. It contains a ``dm:DifferenceModel``:

.. code-block:: xml

    <dm:DifferenceModel rdf:about="urn:uuid:...">
        ...
        <md:Model.Supersedes rdf:resource="urn:uuid:..."/>
        ...
        <dm:reverseDifferences rdf:parseType="Statements">
            <rdf:Description rdf:about="#_LD1">
                <cim:EnergyConsumer.p>80</cim:EnergyConsumer.p>
                ...
            </rdf:Description>
        </dm:reverseDifferences>
        <dm:forwardDifferences rdf:parseType="Statements">
            <rdf:Description rdf:about="#_LD1">
                <cim:EnergyConsumer.p>90</cim:EnergyConsumer.p>
                ...
            </rdf:Description>
        </dm:forwardDifferences>
    </dm:DifferenceModel>

Content of the file:

- The changed equipment is the same as in a partial SSH file.
- The forward difference of each changed CGMES object contains the values of the network at the export.
- The reverse difference contains the values before the changes. Each value is the old value of its first event,
  or its value in the network if it has no event.
- An object that is equal before and after the changes is not in the difference.
  Thus a change and its undo give an empty difference.

The header of the difference:

- The export gives a new id to the difference.
- ``Supersedes`` contains the ids of ``supersedes`` for the profile of the file.
- The other values come from the export parameters and from the ``cgmesMetadataModels`` extension,
  as for a partial SSH file. See :ref:`the export parameters <network-changes-export>`.

The argument ``supersedes``:

- It is required with ``CgmesChangeExportKind.DIFFERENCE``. Without an id for a profile, the export raises an error
  and creates no file.
- Each key is an exported profile. A key of a profile that is not exported raises an error.
- With another kind, or without a recorder or statements, ``supersedes`` raises an error.

Unsupported changes in a difference
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

A difference supports the same changes as a partial SSH file, and ``unsupported_change_behavior`` has the same effect.
With ``UnsupportedChangeBehavior.IGNORE``, an ignored change is not in the difference,
but the reverse difference still uses its old value.
For example, if you change the minimum active power and the target active power of a generator,
the difference contains the change of the target active power only.
The reverse difference contains the SSH data of the generator before all the changes:
an SSH value that depends on the minimum active power, such as the operating mode, keeps its old value.

A difference also cannot contain an equipment in these cases:

- An old value that the equipment needs is unknown.
- The changes add or remove a CGMES object of the equipment. For example, a change of the maximum active power
  makes a condenser a generator, thus its generating unit exists only after the changes.

``unsupported_change_behavior`` also applies to these cases.
The CGMES export documentation of powsybl-core, section "SSH difference export", gives the details.

Profiles
^^^^^^^^

The export parameters and the profiles are the same as for a partial SSH file:
one file ``<base name>_<profile>.xml`` for each profile. Today, the only supported profile is ``SSH``.
A later version can support more profiles. Then, an export without ``iidm.export.cgmes.profiles``
writes more files, and needs ``supersedes`` for each of these profiles.
Thus, a script that must always give the same files gives ``'iidm.export.cgmes.profiles': 'SSH'``.

.. _network-changes-statements:

Exporting the changes of another tool
-------------------------------------

Another tool can give its changes as CGMES statements, in place of a recorder.
Each statement is a row of a dataframe with these columns, the fields of the Java record ``CgmesStatement`` of powsybl-core:

- ``subject``: the ``rdf:ID`` of the CGMES object, for example ``_LD1``.
- ``predicate``: ``rdf:type`` for the class of the object, otherwise the name of the property, for example ``EnergyConsumer.p``.
- ``object``: the value as it is written in the file: the class name, the text of a literal, or the IRI of a resource.
- ``resource``: ``True`` if the object is a resource (the class, an enumeration value or a reference),
  ``False`` if it is a literal.

The export keeps the order of the rows. The other arguments and the export parameters are the same as with a recorder.
A recorder and statements together raise an error: the export accepts only one input of the changes.

Partial SSH file from statements
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Give the statements in the argument ``statements``, with the kind ``CgmesChangeExportKind.PARTIAL``.
The export uses ``CgmesExportContext.setSshStatements`` of powsybl-core:

- Each subject must have one ``rdf:type`` row, which gives its class. Otherwise, the export raises an error.
- The file contains only the given properties, with no data of the network.
  Thus, give all the SSH properties of each object, as the export of a recorder does.
  The update of the receiver reads some properties together, for example ``p`` and ``q``,
  and ignores the two values if one of them is missing.

.. doctest::

    >>> import pandas as pd
    >>> sender = pp.network.load_from_binary_buffer(io.BytesIO(model))
    >>> receiver = pp.network.load_from_binary_buffer(io.BytesIO(model))
    >>> statements = pd.DataFrame([('_LD1', 'rdf:type', 'EnergyConsumer', True),
    ...                            ('_LD1', 'EnergyConsumer.p', '90', False),
    ...                            ('_LD1', 'EnergyConsumer.q', '10', False)],
    ...                           columns=['subject', 'predicate', 'object', 'resource'])
    >>> sender.save('/tmp/statements', format='CGMES', kind=CgmesChangeExportKind.PARTIAL, statements=statements)
    >>> receiver.update_from_file('/tmp/statements_SSH.xml',
    ...                           parameters={'iidm.import.cgmes.use-previous-values-during-update': 'true'})
    >>> float(receiver.get_loads().loc['LD1', 'p0'])
    90.0

Difference model from statements
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Give the statements before the changes in ``reverse_statements``, and the statements after the changes
in ``forward_statements``, with the kind ``CgmesChangeExportKind.DIFFERENCE`` and ``supersedes``.
The export uses ``CgmesExportContext.setSshDifferenceStatements`` of powsybl-core:

- The statements need no ``rdf:type`` row. The class of each subject comes from the network.
- A property that the statements do not give gets the value of the network on the two sides.
  Thus, the statements can give the changed properties only.
- Each forward value must have its reverse value, and each reverse value its forward value.
- An object that is the same before and after the changes is not in the difference.
- The difference supports only the objects and the properties that the export of a recorder writes.
  ``unsupported_change_behavior`` applies to the other content, for example a subject that the network does not know:
  ``FAIL`` raises an error, and ``IGNORE`` leaves the subject out of the difference.

.. doctest::

    >>> sender = pp.network.load_from_binary_buffer(io.BytesIO(model))
    >>> receiver = pp.network.load_from_binary_buffer(io.BytesIO(model))
    >>> reverse = pd.DataFrame([('_LD1', 'EnergyConsumer.p', '80', False)],
    ...                        columns=['subject', 'predicate', 'object', 'resource'])
    >>> forward = pd.DataFrame([('_LD1', 'EnergyConsumer.p', '90', False)],
    ...                        columns=['subject', 'predicate', 'object', 'resource'])
    >>> difference = sender.save_to_string('CGMES', kind=CgmesChangeExportKind.DIFFERENCE,
    ...                                    reverse_statements=reverse, forward_statements=forward,
    ...                                    supersedes={'SSH': [ssh_id]})
    >>> receiver.update_from_string('difference_SSH.xml', difference)
    >>> float(receiver.get_loads().loc['LD1', 'p0'])
    90.0

.. _network-changes-difference-import:

Applying a difference model
---------------------------

A receiver applies a difference model with the update methods of the network:

- :meth:`Network.update_from_file <pypowsybl.network.Network.update_from_file>`: the XML file of the difference.
- :meth:`Network.update_from_string <pypowsybl.network.Network.update_from_string>`: the name and the content
  of the XML file.
- :meth:`Network.update_from_binary_buffer <pypowsybl.network.Network.update_from_binary_buffer>`: a zip file
  with the XML file of the difference only, as :meth:`Network.save_to_binary_buffer <pypowsybl.network.Network.save_to_binary_buffer>` gives.

These methods call ``Network.update`` of powsybl-core. The CGMES import of powsybl-core finds the difference model,
reads it, and applies it to the network.

In this example, the receiver has loaded the same CGMES model as the sender,
and applies the difference of :ref:`the difference export <network-changes-difference-export>`:

.. doctest::

    >>> receiver = pp.network.load_from_binary_buffer(io.BytesIO(model))
    >>> receiver.update_from_file('/tmp/difference_SSH.xml')
    >>> float(receiver.get_loads().loc['LD1', 'p0'])
    90.0

The same difference as a string:

.. doctest::

    >>> receiver = pp.network.load_from_binary_buffer(io.BytesIO(model))
    >>> with open('/tmp/difference_SSH.xml', encoding='utf-8') as f:
    ...     receiver.update_from_string('difference_SSH.xml', f.read())
    >>> float(receiver.get_loads().loc['LD1', 'p0'])
    90.0

The checks of the update:

- The data source must contain the file of one difference model only.
  A difference with other CGMES files, two differences, or a difference in a zip inside the zip raise an error.
- ``Supersedes`` of the difference must contain the id of the SSH model of the network.
  Otherwise, the update raises an error.
- Each reverse value of the difference must be equal to the value of the network.
  Otherwise, the change is a conflict: the network is not in the state of the sender before the changes.
- The difference must contain only the content that the difference export writes.
  Other content is unsupported, for example a subject that the network does not know.

The import parameter ``iidm.import.cgmes.difference-conflict-behavior`` tells what to do with a conflict
and with unsupported content:

- ``FAIL`` (default): raise an error. The network does not change.
- ``IGNORE``: log a warning for each one. For a conflict, the update writes the forward values
  over the current values of the network. For unsupported content, the update skips the subject
  and applies the other subjects.

The parameter does not apply to the other checks. For example, a wrong ``Supersedes`` always raises an error.
The CGMES import documentation of powsybl-core, section "Difference model update", gives the details.

.. code-block:: python

    receiver.update_from_file('difference_SSH.xml',
                              parameters={'iidm.import.cgmes.difference-conflict-behavior': 'IGNORE'})

If the update raises an error, the network does not change: the update applies all the changes, or none.

After the update, the SSH model of the network in the ``cgmesMetadataModels`` extension takes the id and the version
of the difference. Thus the next difference to apply on this network must supersede the id of this difference:

.. doctest::

    >>> import re
    >>> with open('/tmp/difference_SSH.xml', encoding='utf-8') as f:
    ...     difference_id = re.search(r'<dm:DifferenceModel rdf:about="([^"]*)"', f.read()).group(1)
    >>> models = receiver.get_extensions('cgmesMetadataModels')
    >>> models[models.cgmes_subset == 'STEADY_STATE_HYPOTHESIS'].index[0] == difference_id
    True
