# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any, Optional


class WriteBack(Enum):
    """When the solution of a run is written back to the network."""
    ON_SUCCESS = "ON_SUCCESS"
    NEVER = "NEVER"


@dataclass(frozen=True)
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
        TypeError: if settings is not a Settings instance, if a keyword is not an attribute of Settings, or if the
            call passes both settings and keywords, or neither.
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
