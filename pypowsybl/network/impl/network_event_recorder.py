#
# Copyright (c) 2026, Elia Group (http://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from __future__ import annotations

from enum import Enum
from typing import Optional, Type, Literal, TYPE_CHECKING

from pandas import DataFrame

import pypowsybl._pypowsybl as _pp
from .util import create_data_frame_from_series_array

if TYPE_CHECKING:
    from .network import Network


class CgmesChangeExportKind(Enum):
    """
    The kind of CGMES export of the changes of a :class:`NetworkEventRecorder`.
    """

    #: A partial SSH file: a full model with the SSH data of the changed equipment only.
    PARTIAL = 'PARTIAL'
    #: A difference model: the SSH data of the changed equipment before and after the changes.
    DIFFERENCE = 'DIFFERENCE'


class UnsupportedChangeBehavior(Enum):
    """
    What to do with a recorded change that the CGMES export cannot write.

    This enum mirrors the Java enum ``SshExportedIdentifiables.UnsupportedChangeBehavior`` of powsybl-core.
    """

    #: Raise an error at the first unsupported change.
    FAIL = 'FAIL'
    #: Log a warning for each unsupported change, and leave it out of the export.
    IGNORE = 'IGNORE'


class NetworkEventRecorder:
    """
    Records the events of a network: the creations, the removals and the changes.

    This class mirrors the Java class ``NetworkEventRecorder`` of powsybl-core.
    The recorder and its events stay in the JVM.

    Get a recorder with :meth:`Network.event_recorder`, and use it in a ``with`` block.
    The recorder records the events of the network in the block only.
    The recorder keeps its events after the block.

    .. code-block:: python

        with network.event_recorder() as recorder:
            network.update_loads(id='LOAD', p0=610.0)
        events = recorder.get_events()
    """

    def __init__(self, network: Network):
        self._network = network
        self._handle = _pp.create_network_event_recorder()
        self._listened_network_handle: Optional[_pp.JavaHandle] = None

    def __enter__(self) -> NetworkEventRecorder:
        # Keep the handle of the network that gets the listener,
        # because flatten, detach and merge change the handle of the Python network.
        self._listened_network_handle = self._network._handle  # pylint: disable=protected-access
        _pp.add_network_listener(self._listened_network_handle, self._handle)
        return self

    def __exit__(self, exc_type: Optional[Type[BaseException]],
                 exc_value: Optional[BaseException],
                 traceback: Optional[object]) -> Literal[False]:
        if self._listened_network_handle is not None:
            _pp.remove_network_listener(self._listened_network_handle, self._handle)
            self._listened_network_handle = None
        return False

    def get_events(self) -> DataFrame:
        """
        Get the recorded events, in the order of their occurrence.

        Returns:
            A dataframe with one row for each event.

        Notes:
            The dataframe has these columns:

              - **type**: the event type: ``CREATION``, ``REMOVAL``, ``UPDATE``, ``PROPERTIES_UPDATE``,
                ``EXTENSION_CREATION``, ``EXTENSION_REMOVAL``, ``EXTENSION_UPDATE`` or ``VARIANT``
              - **id**: the ID of the network element. No value for ``VARIANT``
              - **extension_name**: the name of the extension, for the ``EXTENSION_*`` types
              - **attribute**: the changed attribute for ``UPDATE`` and ``EXTENSION_UPDATE``,
                the property key for ``PROPERTIES_UPDATE``, as ``properties[<key>]``
              - **variant_id**: the variant of the change for ``UPDATE`` and ``EXTENSION_UPDATE``,
                the source variant for ``VARIANT``
              - **target_variant_id**: the target variant for ``VARIANT``
              - **old_value**: the value before the change, as a string
              - **new_value**: the value after the change, as a string
              - **update_type**: ``ADDED``, ``REPLACED`` or ``REMOVED`` for ``PROPERTIES_UPDATE``,
                ``CREATED``, ``OVERWRITTEN`` or ``REMOVED`` for ``VARIANT``
              - **after**: ``True`` for the event after a removal, ``False`` for the event before it.
                ``False`` for the other types

            The index is the position of the event in the record.

        Examples:

            .. code-block:: python

                net = pp.network.create_four_substations_node_breaker_network()
                with net.event_recorder() as recorder:
                    net.update_loads(id='LD1', p0=90.0)
                recorder.get_events()

            will output something like:

            ===== ====== === ============== ========= ============ ================= ========= ========= =========== =====
            index type   id  extension_name attribute variant_id   target_variant_id old_value new_value update_type after
            ===== ====== === ============== ========= ============ ================= ========= ========= =========== =====
            0     UPDATE LD1 None           p0        InitialState None              80.0      90.0      None        False
            ===== ====== === ============== ========= ============ ================= ========= ========= =========== =====
        """
        return create_data_frame_from_series_array(_pp.get_network_events(self._handle))

    def reset(self) -> None:
        """
        Remove all the recorded events.
        """
        _pp.reset_network_event_recorder(self._handle)
