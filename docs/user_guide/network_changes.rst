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
