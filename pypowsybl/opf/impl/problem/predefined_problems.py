# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Implementation of the predefined problems, exposed publicly by ``pypowsybl.opf.catalog``."""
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

# Each predefined problem reproduces exactly the objective and the limits of a mode of the legacy entry point run_ac,
# which the documentation no longer presents: loadflow() is the LOADFLOW mode, redispatching() the REDISPATCHING mode
# and acdc() the ACDC mode.


def loadflow() -> OpfProblem:
    """Problem that keeps every control as close as possible to its setpoint, with a quadratic penalty on the
    deviation."""
    return OpfProblem(controls={target: Penalized(quadratic=1.0) for target in _CONTROL_TARGETS})


def redispatching() -> OpfProblem:
    """Problem that enforces the permanent current limits of lines, at the lowest deviation of the active power and
    voltage of generators and VSC converter stations from their setpoints. The controls of batteries and voltage
    source converters are free."""
    controls: dict[Target, ControlTreatment] = {target: Variable() for target in _CONTROL_TARGETS}
    for family in (ElementType.GENERATOR, ElementType.VSC_CONVERTER_STATION):
        controls[Target(family, Quantity.ACTIVE_POWER)] = Penalized(linear=1.0, quadratic=1.0)
        controls[Target(family, Quantity.VOLTAGE)] = Penalized(quadratic=1.0)
    return OpfProblem(controls=controls,
                      limits=Limits(enforced={Target(ElementType.LINE, Quantity.CURRENT)}))


def acdc() -> OpfProblem:
    """Problem that minimizes the losses of the DC system, all controls free."""
    return OpfProblem(cost_function=MinimizeDcLossesFunction(),
                      controls={target: Variable() for target in _CONTROL_TARGETS})
