# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Implementation of the predefined problems, exposed publicly by ``pypowsybl.opf.catalog``."""
from pypowsybl._pypowsybl import ElementType
from pypowsybl.opf.impl.acdc_network_validator import DEFAULT_CHECKS
from pypowsybl.opf.impl.costs.minimize_dc_losses import MinimizeDcLossesFunction
from pypowsybl.opf.impl.problem.controls import ControlTreatment, Fixed, Penalized, Variable
from pypowsybl.opf.impl.problem.problem import Limits, OpfProblem
from pypowsybl.opf.impl.target import Quantity, Target

_UNIT_CONTROL_TARGETS = tuple(Target(family, quantity)
                              for family in (ElementType.GENERATOR,
                                             ElementType.BATTERY,
                                             ElementType.VSC_CONVERTER_STATION)
                              for quantity in (Quantity.ACTIVE_POWER, Quantity.VOLTAGE))

_CONVERTER_SETPOINTS = tuple(Target(ElementType.VOLTAGE_SOURCE_CONVERTER, quantity)
                             for quantity in (Quantity.ACTIVE_POWER, Quantity.DC_VOLTAGE, Quantity.VOLTAGE,
                                              Quantity.REACTIVE_POWER))

# Each predefined problem reproduces exactly the objective and the limits of a mode of the legacy entry point run_ac,
# which the documentation no longer presents: loadflow() is the LOADFLOW mode, redispatching() the REDISPATCHING mode
# and dc_loss_minimization() the ACDC mode. The latter no longer carries the name of its mode because that mode did
# not treat the setpoints of voltage source converters as controls, whereas the problem declares them Fixed. The
# legacy modes held these setpoints by equalities of the model; the problems hold them by Fixed controls, which pose
# the same equalities. loadflow() thus drops the penalty of these setpoints, which the equalities made zero at the
# solution.


def _with_converter_setpoints_fixed(controls: dict[Target, ControlTreatment]) -> dict[Target, ControlTreatment]:
    return {**controls, **{target: Fixed() for target in _CONVERTER_SETPOINTS}}


def loadflow() -> OpfProblem:
    """Problem that keeps every control as close as possible to its setpoint, with a quadratic penalty on the
    deviation. The setpoints of voltage source converters are held."""
    controls: dict[Target, ControlTreatment] = {target: Penalized(quadratic=1.0) for target in _UNIT_CONTROL_TARGETS}
    return OpfProblem(controls=_with_converter_setpoints_fixed(controls), checks=dict(DEFAULT_CHECKS))


def redispatching() -> OpfProblem:
    """Problem that enforces the permanent current limits of lines, at the lowest deviation of the active power and
    voltage of generators and VSC converter stations from their setpoints. The controls of batteries are free; the
    setpoints of voltage source converters are held."""
    controls: dict[Target, ControlTreatment] = {target: Variable() for target in _UNIT_CONTROL_TARGETS}
    controls[Target(ElementType.GENERATOR, Quantity.ACTIVE_POWER)] = Penalized(linear=1.0, quadratic=1.0)
    controls[Target(ElementType.GENERATOR, Quantity.VOLTAGE)] = Penalized(quadratic=1.0)
    controls[Target(ElementType.VSC_CONVERTER_STATION, Quantity.ACTIVE_POWER)] = Penalized(linear=1.0, quadratic=1.0)
    controls[Target(ElementType.VSC_CONVERTER_STATION, Quantity.VOLTAGE)] = Penalized(quadratic=1.0)
    limits = Limits(enforced={Target(ElementType.LINE, Quantity.CURRENT)},
                    reactive_bounds_reduction=0.1,
                    default_voltage_bounds=None)
    return OpfProblem(controls=_with_converter_setpoints_fixed(controls),
                      limits=limits,
                      checks=dict(DEFAULT_CHECKS))


def dc_loss_minimization() -> OpfProblem:
    """Problem that minimizes the losses of the DC system. The setpoints of voltage source converters are held
    (``Fixed``); the other controls are free."""
    controls: dict[Target, ControlTreatment] = {target: Variable() for target in _UNIT_CONTROL_TARGETS}
    return OpfProblem(cost_function=MinimizeDcLossesFunction(),
                      controls=_with_converter_setpoints_fixed(controls),
                      checks=dict(DEFAULT_CHECKS))
