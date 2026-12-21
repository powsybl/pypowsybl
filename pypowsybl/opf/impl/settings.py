# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import logging
import math
from dataclasses import dataclass, replace
from enum import Enum
from numbers import Real
from typing import Any, Optional


class WriteBack(Enum):
    """When the solution of a run is written back to the network."""
    ON_SUCCESS = "ON_SUCCESS"
    NEVER = "NEVER"


class Verbosity(Enum):
    """How much a run writes on its output and in the logs.

    Members:
        NORMAL: the solver prints its progress and the framework logs as usual.
        SILENT: the solver prints nothing (except the message Ipopt prints for an option it does not know), component
        warnings drop to DEBUG, errors and INFO logs remain.
    """
    NORMAL = "NORMAL"
    SILENT = "SILENT"


def diagnostic_level(verbosity: Verbosity, level: int) -> int:
    """Return the level at which a component logs a diagnostic of the given level.

    The level is unchanged in normal verbosity. In silent verbosity, a level below ERROR drops to DEBUG.
    """
    if verbosity == Verbosity.SILENT and level < logging.ERROR:
        return logging.DEBUG
    return level


@dataclass(frozen=True)
class Settings:
    """How the framework acts, and fallbacks for missing network data.

    Attributes:
        write_back: When the solution is written back to the network.
        verbosity: How much the run writes: ``Verbosity.NORMAL`` (the default), or ``Verbosity.SILENT`` for no output
            from the solver; the warnings of the framework's components then drop to the DEBUG level, while their
            errors and the INFO logs remain.
        default_voltage_bounds: Voltage bounds (min, max) in per unit for buses whose voltage level has none,
            unless the problem sets them.

    Raises:
        TypeError: if write_back is not a WriteBack member, if verbosity is not a Verbosity member, or if
            default_voltage_bounds is not a pair.
        ValueError: if a bound of default_voltage_bounds is not finite.
    """
    write_back: WriteBack = WriteBack.ON_SUCCESS
    verbosity: Verbosity = Verbosity.NORMAL
    default_voltage_bounds: tuple[float, float] = (0.8, 1.1)

    def __post_init__(self) -> None:
        if not isinstance(self.write_back, WriteBack):
            raise TypeError(f"write_back must be a WriteBack member, got {self.write_back!r}")
        if not isinstance(self.verbosity, Verbosity):
            raise TypeError(f"verbosity must be a Verbosity member, got {self.verbosity!r}")
        bounds = self.default_voltage_bounds
        if not (isinstance(bounds, (tuple, list)) and len(bounds) == 2
                and all(isinstance(bound, Real) and not isinstance(bound, bool) for bound in bounds)):
            raise TypeError("default_voltage_bounds must be a tuple or a list of two numbers (min, max), "
                            f"got {bounds!r}")
        if not all(math.isfinite(bound) for bound in bounds):
            raise ValueError(f"default_voltage_bounds must be finite, got {bounds!r}")
        # A tuple keeps the settings immutable and hashable. The dataclass is frozen, hence object.__setattr__.
        object.__setattr__(self, 'default_voltage_bounds', tuple(bounds))


# Global settings, used by runs that are given no settings.
_global_settings = Settings()


def get_settings() -> Settings:
    """Return the global settings, used by runs that are given no settings."""
    return _global_settings


def set_settings(settings: Optional[Settings] = None, **changes: Any) -> None:
    """Set the global settings, used by runs that are given no settings.

    Either replace them all with a Settings instance, or change only the values named as keywords, starting from the
    current global settings:

    - ``set_settings(Settings(write_back=WriteBack.NEVER))``: every other value is back to its default;
    - ``set_settings(write_back=WriteBack.NEVER)``: every other value is kept.

    To restore the default values, call ``set_settings(Settings())``.

    Args:
        settings: The new global settings.
        changes: Values to change in the current global settings, named as the attributes of Settings.

    Raises:
        TypeError: if settings is not a Settings instance, if a keyword is not an attribute of Settings or has a
            value of the wrong type, or if the call passes both settings and keywords, or neither.
        ValueError: if a keyword gives a non-finite voltage bound.

    On error, the global settings are left unchanged.
    """
    global _global_settings  # pylint: disable=global-statement
    if settings is not None and changes:
        raise TypeError("Pass either a Settings instance or keywords, not both")
    if settings is None and not changes:
        raise TypeError("Pass a Settings instance or keywords; to restore the defaults, pass Settings()")
    if settings is None:
        _global_settings = replace(_global_settings, **changes)
        return
    if not isinstance(settings, Settings):
        raise TypeError(f"Expected a Settings instance, got {settings!r}")
    _global_settings = settings
