Exchanging network changes
==========================

.. testsetup:: *

    import pypowsybl as pp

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
