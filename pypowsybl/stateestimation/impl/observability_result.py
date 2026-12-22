# Copyright (c) 2026, Elia Group (https://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from enum import Enum

import pandas as pd
from pypowsybl import _pypowsybl
from pypowsybl.utils import create_data_frame_from_series_array


class ObservabilityStatus(Enum):
    """
    The status of an observability analysis.

    - COMPLETED: the analysis ran. A network without an observable island also gives this status.
    - FAILED: the analysis could not run. The dataframes of the result then have no meaning.
    """
    COMPLETED = 'COMPLETED'
    FAILED = 'FAILED'


class ObservabilityResult:
    """
    The result of an observability analysis.
    """

    def __init__(self, handle: _pypowsybl.JavaHandle):
        self._handle = handle

    @property
    def status(self) -> ObservabilityStatus:
        """
        The status of the analysis, see :class:`ObservabilityStatus`.
        """
        return ObservabilityStatus(_pypowsybl.get_observability_result_status(self._handle))

    @property
    def status_text(self) -> str:
        """
        The reason for a status other than COMPLETED. The text is empty when the provider has nothing to add.
        """
        return _pypowsybl.get_observability_result_status_text(self._handle)

    @property
    def islands(self) -> pd.DataFrame:
        """
        The island of each bus of the synchronous components that the parameter ``component_mode`` selects.
        This dataframe is indexed by ``bus_id``, the identifier of the bus in the bus view. The columns are:

        - **island_num**: a number that identifies the island in this result
        - **status**: OBSERVABLE, NON_OBSERVABLE or BORDER

        The statuses of an island are:

        - OBSERVABLE: the measurements determine the state of every bus of the island
        - NON_OBSERVABLE: the measurements do not determine the state of the island
        - BORDER: the island is between an observable island and an island that is not observable
        """
        return create_data_frame_from_series_array(_pypowsybl.get_observability_islands(self._handle))

    @property
    def elements(self) -> pd.DataFrame:
        """
        The observability of each piece of equipment. This dataframe is indexed by ``element_id``, the identifier
        of the equipment. The column is:

        - **observable**: whether the equipment is in an observable island. A branch between two islands is
          not observable.
        """
        return create_data_frame_from_series_array(_pypowsybl.get_observability_elements(self._handle))

    @property
    def redundancies(self) -> pd.DataFrame:
        """
        The redundancy of each measured quantity that the analysis used.

        This dataframe has an index of three levels:

        - ``element_id``: the identifier of the equipment
        - ``quantity``: ACTIVE_POWER, REACTIVE_POWER or VOLTAGE
        - ``side``: the side of the branch, or an empty string for a quantity that has no side. A voltage
          has no side.

        The column is:

        - **redundancy**: REDUNDANT, CRITICAL or UNKNOWN

        The values of the redundancy are:

        - REDUNDANT: the observable island stays observable without the measurement of this quantity
        - CRITICAL: the observable island does not stay observable without the measurement of this quantity
        - UNKNOWN: the analysis did not compute the redundancy
        """
        return create_data_frame_from_series_array(_pypowsybl.get_observability_redundancies(self._handle))

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(status={self.status.name})"
