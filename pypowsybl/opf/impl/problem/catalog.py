# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Ready-made problems. Each function assembles and returns a new ``OpfProblem``."""
from pypowsybl._pypowsybl import ElementType
from pypowsybl.opf.impl.costs.minimize_dc_losses import MinimizeDcLossesFunction
from pypowsybl.opf.impl.problem.controls import ControlTreatment, Penalized, Variable
from pypowsybl.opf.impl.problem.problem import Limits, OpfProblem
from pypowsybl.opf.impl.target import Quantity, Target

_CONTROL_TARGETS = [Target(family, quantity)
                    for family in (ElementType.GENERATOR,
                                   ElementType.BATTERY,
                                   ElementType.VSC_CONVERTER_STATION,
                                   ElementType.VOLTAGE_SOURCE_CONVERTER)
                    for quantity in (Quantity.ACTIVE_POWER, Quantity.VOLTAGE)]


def loadflow() -> OpfProblem:
    """Problem of the LOADFLOW mode: all controls held near their setpoints by a quadratic penalty."""
    return OpfProblem(controls={target: Penalized(quadratic=1.0) for target in _CONTROL_TARGETS})


def redispatching() -> OpfProblem:
    """Problem of the REDISPATCHING mode: generators and VSC converter stations penalized, line current
    limits enforced."""
    controls: dict[Target, ControlTreatment] = {target: Variable() for target in _CONTROL_TARGETS}
    for family in (ElementType.GENERATOR, ElementType.VSC_CONVERTER_STATION):
        controls[Target(family, Quantity.ACTIVE_POWER)] = Penalized(linear=1.0, quadratic=1.0)
        controls[Target(family, Quantity.VOLTAGE)] = Penalized(quadratic=1.0)
    return OpfProblem(controls=controls,
                      limits=Limits(enforced={Target(ElementType.LINE, Quantity.CURRENT)}))


def acdc() -> OpfProblem:
    """Problem of the ACDC mode: minimal DC losses, all controls free."""
    return OpfProblem(cost_function=MinimizeDcLossesFunction(),
                      controls={target: Variable() for target in _CONTROL_TARGETS})
