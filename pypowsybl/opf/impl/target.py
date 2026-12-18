# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from dataclasses import dataclass
from enum import Enum

from pypowsybl._pypowsybl import ElementType


class Quantity(Enum):
    """Physical quantity of an element family, used to key controls and limits."""
    ACTIVE_POWER = "ACTIVE_POWER"
    REACTIVE_POWER = "REACTIVE_POWER"
    VOLTAGE = "VOLTAGE"
    DC_VOLTAGE = "DC_VOLTAGE"
    CURRENT = "CURRENT"


@dataclass(frozen=True)
class Target:
    """Key of a control or a limit rule: an element family and a quantity.

    A target is only a key. In the limits of a problem it means "bounds enforced"; in its controls it carries
    the treatment of the control.
    """
    family: ElementType
    quantity: Quantity
