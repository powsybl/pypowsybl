# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from dataclasses import dataclass, field
from typing import Optional

from pypowsybl.opf.impl.model.cost_function import CostFunction
from pypowsybl.opf.impl.problem.controls import ControlTreatment
from pypowsybl.opf.impl.target import Target


@dataclass
class Limits:
    """Limits enforced by a problem, and fallbacks for limits the network does not give.

    Attributes:
        enforced: Optional limits enforced in addition to those always enforced. Only
            ``Target(ElementType.LINE, Quantity.CURRENT)``, the permanent limits of lines, can be added for now.
        reactive_bounds_reduction: Fraction by which the reactive power ranges of generators, batteries and VSC
            converter stations are narrowed.
        default_voltage_bounds: Voltage bounds (min, max) in per unit for buses whose voltage level has none.
            When None, the value of the settings is used.
    """
    enforced: set[Target] = field(default_factory=set)
    reactive_bounds_reduction: float = 0.1
    default_voltage_bounds: Optional[tuple[float, float]] = None


@dataclass
class NetworkModel:
    """Network equations of a problem. Each subclass describes one formulation, such as the full AC/DC
    equations or a linearized model."""


@dataclass
class AcDcModel(NetworkModel):
    """Full AC/DC network equations. The setpoints of voltage source converters are not part of the model: the
    controls of the problem hold them (see ``Fixed``).

    Attributes:
        twt_split_shunt_admittance: Whether to split the shunt admittance of transformers between both sides.
    """
    twt_split_shunt_admittance: bool = False


@dataclass
class OpfProblem:
    """What an optimal power flow solves: a cost function, control treatments, limits and network equations.

    Predefined problems are built by the functions of the ``catalog`` module, e.g.
    ``catalog.loadflow()``; each returns a new instance, which can be changed before running it.

    Attributes:
        cost_function: What is minimized besides the control penalties, or None.
        controls: Treatment of each control, ``Penalized``, ``Variable`` or ``Fixed`` (voltage source converters
            only), keyed by its target. A control missing from this dictionary is free, as with ``Variable``.
        limits: Optional limits enforced, and fallbacks for limits the network does not give.
        model: Network equations solved.
    """
    cost_function: Optional[CostFunction] = None
    controls: dict[Target, ControlTreatment] = field(default_factory=dict)
    limits: Limits = field(default_factory=Limits)
    model: NetworkModel = field(default_factory=AcDcModel)
