# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from dataclasses import dataclass
from typing import Union


@dataclass
class Penalized:
    """Control held near its setpoint by a penalty ``linear * delta + quadratic * delta**2`` in the objective.

    The linear term is signed. ``delta`` is the deviation from the setpoint, per family:

    - generators and batteries: ``delta = p + target_p``, the variable ``p`` being in load sign convention;
    - VSC converter stations and voltage source converters: ``delta = p - target_p``;
    - voltage: ``delta = v_bus - target_v``.

    Elements that carry a control:

    - active power: connected generators and batteries, rectifier VSC converter stations, voltage source
      converters in ``P_PCC`` control mode;
    - voltage: connected elements with ``voltage_regulator_on``, on the bus they are connected to (AC side for
      voltage source converters).
    """
    linear: float = 0.0
    quadratic: float = 0.0


@dataclass
class Variable:
    """Control free to move within its limits, with no penalty."""


ControlTreatment = Union[Penalized, Variable]
