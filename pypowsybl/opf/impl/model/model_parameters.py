#
# Copyright (c) 2026, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import logging
from enum import Enum

from pypowsybl.opf.impl.model.bounds import Bounds
from pypowsybl.opf.impl.settings import Verbosity


class SolverType(Enum):
    """Solver types supported by the OPF implementation.

    Members:
        IPOPT
        KNITRO
    """
    IPOPT = "IPOPT"
    KNITRO = "KNITRO"


class ModelParameters:
    def __init__(self,
                 reactive_bounds_reduction: float,
                 default_voltage_bounds: Bounds,
                 solver_type: SolverType,
                 solver_options: dict[str, object],
                 verbosity: Verbosity = Verbosity.NORMAL) -> None:
        self._reactive_bounds_reduction = reactive_bounds_reduction
        self._default_voltage_bounds = default_voltage_bounds
        self._solver_type = solver_type
        self._solver_options = solver_options
        self._verbosity = verbosity

    @property
    def reactive_bounds_reduction(self) -> float:
        return self._reactive_bounds_reduction

    @property
    def default_voltage_bounds(self) -> Bounds:
        return self._default_voltage_bounds

    @property
    def solver_type(self) -> SolverType:
        return self._solver_type

    @property
    def solver_options(self) -> dict[str, object]:
        return self._solver_options

    @property
    def verbosity(self) -> Verbosity:
        return self._verbosity

    def diagnostic_level(self, level: int) -> int:
        """Return the level at which a component logs a diagnostic of the given level.

        The level is unchanged in normal verbosity. In silent verbosity, what is below ERROR drops to DEBUG.
        """
        if self._verbosity == Verbosity.SILENT and level < logging.ERROR:
            return logging.DEBUG
        return level
