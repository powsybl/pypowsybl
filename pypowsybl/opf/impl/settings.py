# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from dataclasses import dataclass
from enum import Enum


class WriteBack(Enum):
    """When the solution of a run is written back to the network."""
    ON_SUCCESS = "ON_SUCCESS"
    NEVER = "NEVER"


@dataclass
class Settings:
    """How the framework acts, and fallbacks for missing network data.

    Attributes:
        write_back: When the solution is written back to the network.
        default_voltage_bounds: Voltage bounds (min, max) in per unit for buses whose voltage level has none,
            unless the problem sets them.
    """
    write_back: WriteBack = WriteBack.ON_SUCCESS
    default_voltage_bounds: tuple[float, float] = (0.8, 1.1)


# Global settings, used by runs that are given no settings.
settings = Settings()
