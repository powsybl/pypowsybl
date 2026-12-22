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
    The status of a state estimation. It summarizes the statuses of the synchronous components that the
    parameter ``component_mode`` selects.

    - FULLY_ESTIMATED: every component has the status ESTIMATED.
    - PARTIALLY_ESTIMATED: at least one component has the status ESTIMATED, and at least one has another status.
    - FAILED: no component has the status ESTIMATED.

    A component that is not fully observable can have the status ESTIMATED. Some of its buses then have no
    estimate, also when the status of the estimation is FULLY_ESTIMATED.
    """
    FULLY_ESTIMATED = 'FULLY_ESTIMATED'
    PARTIALLY_ESTIMATED = 'PARTIALLY_ESTIMATED'
    FAILED = 'FAILED'


class StateEstimationResult:
    """
    The result of a state estimation: the statuses, the bus results, the measurement results and the accuracies.

    The estimated flows are not part of this object. To get them, run the estimation with
    ``write_results_to_network=True`` and read them from the network.
    """

    def __init__(self, handle: _pypowsybl.JavaHandle):
        self._handle = handle

    @property
    def status(self) -> StateEstimationStatus:
        """
        The status of the estimation, see :class:`StateEstimationStatus`.
        """
        return StateEstimationStatus(_pypowsybl.get_state_estimation_result_status(self._handle))

    @property
    def component_results(self) -> pd.DataFrame:
        """
        The result of each synchronous component. This dataframe is indexed by ``num``, the position of the
        component in this result. ``num`` is not a component number of the network. To find the component in
        the network, look up the first reference bus. The columns are:

        - **status**: ESTIMATED, UNOBSERVABLE, DID_NOT_CONVERGE or FAILED
        - **status_text**: a text from the provider that explains the status. The text can be empty.
        - **iteration_count**: the number of iterations of the solver
        - **reference_bus_ids**: the identifiers of the reference buses, separated by commas. A component that
          is estimated as several observable islands has one reference bus per estimated island.
        - **objective_function_value**: the weighted sum of the squared residuals

        The statuses of a component are:

        - ESTIMATED: the estimation converged, on the whole component or on its observable islands
        - UNOBSERVABLE: the measurements do not determine the state of the component
        - DID_NOT_CONVERGE: the solver reached its maximum number of iterations before it converged
        - FAILED: the estimation could not be computed, for example for a numerical reason
        """
        return create_data_frame_from_series_array(_pypowsybl.get_state_estimation_component_results(self._handle))

    @property
    def bus_results(self) -> pd.DataFrame:
        """
        The result of each estimated bus. This dataframe is indexed by ``bus_id``, the identifier of the bus in
        the bus view. A bus without an estimate has no row. The columns are:

        - **voltage_level_id**: the identifier of the voltage level of the bus
        - **v_mag**: the estimated voltage magnitude, in kV
        - **v_angle**: the estimated voltage angle, in degrees
        - **p**: the active power that the equipment connected to the bus consumes, in MW. The value is
          negative for a bus with more generation than load.
        - **q**: the reactive power that the equipment connected to the bus consumes, in MVar

        The powers are ``NaN`` when the provider does not compute them.
        """
        return create_data_frame_from_series_array(_pypowsybl.get_state_estimation_bus_results(self._handle))

    @property
    def measurement_results(self) -> pd.DataFrame:
        """
        The result of each measurement that the estimation used. This dataframe is indexed by
        ``measurement_id``, the identifier of the measurement. A measurement without an identifier has no row.
        The columns are:

        - **measured_value**: the value that the estimation used for the measurement, in the unit of the
          measurement (kV, MW, MVar or A)
        - **estimated_value**: the value of the same quantity in the estimated state, in the same unit
        - **residual**: the measured value minus the estimated value
        - **normalized_residual**: the residual divided by the standard deviation of the residual. The standard
          deviation of the residual is not the standard deviation of the measurement.
        - **residual_above_threshold**: whether the absolute value of the normalized residual is above the
          parameter ``residual_threshold``

        A provider can merge or sum measurements. The rows of these measurements then all contain the values
        of the merged or summed measurement.
        """
        return create_data_frame_from_series_array(_pypowsybl.get_state_estimation_measurement_results(self._handle))

    @property
    def quantity_accuracies(self) -> pd.DataFrame:
        """
        The accuracy of the estimated quantities.

        This dataframe has an index of three levels:

        - ``element_id``: the identifier of the bus, the injection or the branch
        - ``quantity``: VOLTAGE, ACTIVE_POWER or REACTIVE_POWER
        - ``side``: the side of the branch, or an empty string for a quantity that has no side

        The column is:

        - **standard_deviation**: the standard deviation of the estimate of the quantity, in kV, MW or MVar

        A provider can return the accuracy of some of the estimated quantities only. The dataframe is empty
        when the provider computes no accuracy.
        """
        return create_data_frame_from_series_array(_pypowsybl.get_state_estimation_quantity_accuracies(self._handle))

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(status={self.status.name})"
