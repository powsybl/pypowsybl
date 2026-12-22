# Copyright (c) 2026, Elia Group (https://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from typing import Dict, Optional

from pypowsybl import _pypowsybl
from pypowsybl._pypowsybl import (StateEstimationVoltageInitMode as VoltageInitMode,
                                  ZeroInjectionMode,
                                  BusInjectionPolicy,
                                  DuplicateMeasurementPolicy,
                                  UnobservablePolicy,
                                  StateEstimationComponentMode as ComponentMode)

VoltageInitMode.__module__ = __name__
VoltageInitMode.__name__ = 'VoltageInitMode'
VoltageInitMode.__qualname__ = 'VoltageInitMode'
ZeroInjectionMode.__module__ = __name__
BusInjectionPolicy.__module__ = __name__
DuplicateMeasurementPolicy.__module__ = __name__
UnobservablePolicy.__module__ = __name__
ComponentMode.__module__ = __name__
ComponentMode.__name__ = 'ComponentMode'
ComponentMode.__qualname__ = 'ComponentMode'


class Parameters:  # pylint: disable=too-few-public-methods
    """
    Parameters of a state estimation and of an observability analysis.

    The parameters are first read from your configuration file, then overridden with the constructor arguments.
    A provider may not support every value of a parameter. Please check the documentation of your provider.

    .. currentmodule:: pypowsybl.stateestimation

    Args:
        voltage_init_mode: the voltages that the estimation starts from, see :class:`VoltageInitMode`.
        zero_injection_mode: the handling of a bus that has no generator, load or other equipment that injects
            power, see :class:`ZeroInjectionMode`. The injection of such a bus is zero.
        bus_injection_policy: the handling of a bus where some of the equipment that injects power has no
            power measurement, see :class:`BusInjectionPolicy`.
        duplicate_measurement_policy: the handling of several measurements of the same quantity at the same
            place, see :class:`DuplicateMeasurementPolicy`.
        unobservable_policy: the handling of a synchronous component that the measurements do not make fully
            observable, see :class:`UnobservablePolicy`.
        component_mode: the synchronous components that are estimated, see :class:`ComponentMode`.
        relative_standard_deviation_floor: the lowest standard deviation of a measurement, as a fraction of the
            absolute value of the measurement. Zero applies no floor. A negative value raises an error.
        residual_threshold: the absolute value of the normalized residual above which the column
            ``residual_above_threshold`` of the measurement results is true. The value must be positive.
        write_results_to_network: whether the estimated voltages and flows are written to the network.
            The write first removes the voltages and the flows that are stored in the network, also when
            the estimation fails.
        provider_parameters: the parameters of the provider, as a dictionary of names and values.
            The values are strings. Use :func:`get_provider_parameters_names` to list the names.
    """

    def __init__(self,
                 voltage_init_mode: Optional[VoltageInitMode] = None,
                 zero_injection_mode: Optional[ZeroInjectionMode] = None,
                 bus_injection_policy: Optional[BusInjectionPolicy] = None,
                 duplicate_measurement_policy: Optional[DuplicateMeasurementPolicy] = None,
                 unobservable_policy: Optional[UnobservablePolicy] = None,
                 component_mode: Optional[ComponentMode] = None,
                 relative_standard_deviation_floor: Optional[float] = None,
                 residual_threshold: Optional[float] = None,
                 write_results_to_network: Optional[bool] = None,
                 provider_parameters: Optional[Dict[str, str]] = None):
        self._init_from_c(_pypowsybl.StateEstimationParameters())
        if voltage_init_mode is not None:
            self.voltage_init_mode = voltage_init_mode
        if zero_injection_mode is not None:
            self.zero_injection_mode = zero_injection_mode
        if bus_injection_policy is not None:
            self.bus_injection_policy = bus_injection_policy
        if duplicate_measurement_policy is not None:
            self.duplicate_measurement_policy = duplicate_measurement_policy
        if unobservable_policy is not None:
            self.unobservable_policy = unobservable_policy
        if component_mode is not None:
            self.component_mode = component_mode
        if relative_standard_deviation_floor is not None:
            self.relative_standard_deviation_floor = relative_standard_deviation_floor
        if residual_threshold is not None:
            self.residual_threshold = residual_threshold
        if write_results_to_network is not None:
            self.write_results_to_network = write_results_to_network
        if provider_parameters is not None:
            self.provider_parameters = provider_parameters

    def _init_from_c(self, c_parameters: _pypowsybl.StateEstimationParameters) -> None:
        self.voltage_init_mode = c_parameters.voltage_init_mode
        self.zero_injection_mode = c_parameters.zero_injection_mode
        self.bus_injection_policy = c_parameters.bus_injection_policy
        self.duplicate_measurement_policy = c_parameters.duplicate_measurement_policy
        self.unobservable_policy = c_parameters.unobservable_policy
        self.component_mode = c_parameters.component_mode
        self.relative_standard_deviation_floor = c_parameters.relative_standard_deviation_floor
        self.residual_threshold = c_parameters.residual_threshold
        self.write_results_to_network = c_parameters.write_results_to_network
        self.provider_parameters = dict(
            zip(c_parameters.provider_parameters_keys, c_parameters.provider_parameters_values))

    def _to_c_parameters(self) -> _pypowsybl.StateEstimationParameters:
        c_parameters = _pypowsybl.StateEstimationParameters()
        c_parameters.voltage_init_mode = self.voltage_init_mode
        c_parameters.zero_injection_mode = self.zero_injection_mode
        c_parameters.bus_injection_policy = self.bus_injection_policy
        c_parameters.duplicate_measurement_policy = self.duplicate_measurement_policy
        c_parameters.unobservable_policy = self.unobservable_policy
        c_parameters.component_mode = self.component_mode
        c_parameters.relative_standard_deviation_floor = self.relative_standard_deviation_floor
        c_parameters.residual_threshold = self.residual_threshold
        c_parameters.write_results_to_network = self.write_results_to_network
        c_parameters.provider_parameters_keys = list(self.provider_parameters.keys())
        c_parameters.provider_parameters_values = list(self.provider_parameters.values())
        return c_parameters

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(" \
               f"voltage_init_mode={self.voltage_init_mode.name}" \
               f", zero_injection_mode={self.zero_injection_mode.name}" \
               f", bus_injection_policy={self.bus_injection_policy.name}" \
               f", duplicate_measurement_policy={self.duplicate_measurement_policy.name}" \
               f", unobservable_policy={self.unobservable_policy.name}" \
               f", component_mode={self.component_mode.name}" \
               f", relative_standard_deviation_floor={self.relative_standard_deviation_floor!r}" \
               f", residual_threshold={self.residual_threshold!r}" \
               f", write_results_to_network={self.write_results_to_network!r}" \
               f", provider_parameters={self.provider_parameters!r}" \
               f")"
