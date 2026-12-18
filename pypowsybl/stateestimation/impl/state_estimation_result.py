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


class StateEstimationStatus(Enum):
    """
    The status of a state estimation over all the synchronous components that the parameter
    ``component_mode`` selects.

    - FULLY_ESTIMATED: every component has the status ESTIMATED.
    - PARTIALLY_ESTIMATED: at least one component has the status ESTIMATED, and at least one has another status.
    - FAILED: no component has the status ESTIMATED.

    A component can have the status ESTIMATED when only its observable islands are estimated. The status of
    the estimation is then FULLY_ESTIMATED, although some buses have no estimate.
    """
    FULLY_ESTIMATED = 'FULLY_ESTIMATED'
    PARTIALLY_ESTIMATED = 'PARTIALLY_ESTIMATED'
    FAILED = 'FAILED'


class StateEstimationResult:
    """
    The result of a state estimation.

    This object does not hold the estimated voltages and flows. To get them, run the estimation with
    ``write_results_to_network=True`` and read them from the network. This object holds the results that the
    network cannot hold: the statuses, the measurement results and the accuracies.
    """

    def __init__(self, handle: _pypowsybl.JavaHandle):
        self._handle = handle

    @property
    def status(self) -> StateEstimationStatus:
        """
        The status over all the synchronous components that the parameter ``component_mode`` selects,
        see :class:`StateEstimationStatus`.
        """
        return StateEstimationStatus(_pypowsybl.get_state_estimation_result_status(self._handle))

    @property
    def component_results(self) -> pd.DataFrame:
        """
        The result of each synchronous component. This dataframe is indexed by ``num``, the position of the
        component in the result. ``num`` is not a component number of the network. The first reference bus
        identifies the component. The columns are:

        - **status**: ESTIMATED, UNOBSERVABLE, DID_NOT_CONVERGE or FAILED
        - **status_text**: a text from the provider that explains the status. It gives the reason for a status
          other than ESTIMATED. For an ESTIMATED component that is not fully observable, the OpenLoadFlow
          provider gives the number of observable buses, observable islands and unobservable branches.
          The text is empty when the provider has nothing to add.
        - **iteration_count**: the number of iterations of the solver
        - **reference_bus_ids**: the identifiers of the reference buses, separated by commas. The voltage angle
          of a reference bus is fixed, and the angles of the other buses of its island are relative to it.
          A component that is estimated as several observable islands has one reference bus per island.
        - **objective_function_value**: the weighted sum of the squared residuals
        """
        return create_data_frame_from_series_array(_pypowsybl.get_state_estimation_component_results(self._handle))

    @property
    def measurement_results(self) -> pd.DataFrame:
        """
        The result of each measurement that the estimation used. This dataframe is indexed by the identifier of
        the measurement. A measurement without an identifier has no row. The dataframe has no column for the
        equipment, so the rows can be told apart only when the identifiers are unique in the network.
        The columns are:

        - **measured_value**: the value that the estimation used for the measurement. With the OpenLoadFlow
          provider, measurements of the same quantity that were merged all have the merged value, and power
          measurements that were summed into a bus injection all have the sum. The other columns then also
          describe the merged or summed quantity.
        - **estimated_value**: the value of the same quantity in the estimated state
        - **residual**: the measured value minus the estimated value
        - **normalized_residual**: the residual divided by the standard deviation of the residual. This is not
          the standard deviation of the measurement.
        - **residual_above_threshold**: whether the absolute value of the normalized residual is above the
          parameter ``residual_threshold``
        """
        return create_data_frame_from_series_array(_pypowsybl.get_state_estimation_measurement_results(self._handle))

    @property
    def quantity_accuracies(self) -> pd.DataFrame:
        """
        The accuracy of the estimated quantities. This dataframe has an index of three levels: the identifier
        of the bus, the injection or the branch, then the quantity, then the side. The side is an empty string
        for a quantity that has no side. The column is:

        - **standard_deviation**: the standard deviation of the estimate of the quantity, in kV, MW or MVar

        The OpenLoadFlow provider returns the voltage magnitude of each estimated bus only.
        """
        return create_data_frame_from_series_array(_pypowsybl.get_state_estimation_quantity_accuracies(self._handle))

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(status={self.status.name})"
