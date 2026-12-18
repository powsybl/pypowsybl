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
    - voltage: ``delta = v_bus - target_v``;
    - DC voltage of voltage source converters: ``delta = v1 - v2 - target_v_dc``, ``v1`` and ``v2`` being the
      voltages of the DC nodes 1 and 2 of the converter;
    - reactive power of voltage source converters: ``delta = q - target_q``.

    Elements that carry a control:

    - active power: connected generators and batteries, rectifier VSC converter stations, voltage source
      converters in ``P_PCC`` control mode;
    - voltage: connected elements with ``voltage_regulator_on``, on the bus they are connected to (AC side for
      voltage source converters);
    - DC voltage: voltage source converters in ``V_DC`` control mode;
    - reactive power: voltage source converters without ``voltage_regulator_on``.

    Voltage source converters carry a control only when connected on their AC side.
    """
    linear: float = 0.0
    quadratic: float = 0.0


@dataclass
class Variable:
    """Control free to move within its limits, with no penalty."""


@dataclass
class Fixed:
    """Control held at its setpoint by an equality constraint.

    Accepted on voltage source converters only. The equality applies to the converters whose IIDM mode uses the
    setpoint of the control; a control that does not match the mode of a converter leaves it unchanged:

    ============================================ ================= ==================
    IIDM mode of the converter                   Setpoint          Quantity
    ============================================ ================= ==================
    ``control_mode == 'P_PCC'``                  ``target_p``      ``ACTIVE_POWER``
    ``control_mode == 'V_DC'``                   ``target_v_dc``   ``DC_VOLTAGE``
    ``voltage_regulator_on``                     ``target_v_ac``   ``VOLTAGE``
    ``voltage_regulator_on`` false               ``target_q``      ``REACTIVE_POWER``
    ============================================ ================= ==================
    """


ControlTreatment = Union[Penalized, Variable, Fixed]
