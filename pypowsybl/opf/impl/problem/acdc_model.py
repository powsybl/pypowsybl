# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from dataclasses import dataclass

from pypowsybl.opf.impl.bounds.slack_bus_angle_bounds import SlackBusAngleBounds
from pypowsybl.opf.impl.constraints.boundary_line_flow_constraints import BoundaryLineFlowConstraints
from pypowsybl.opf.impl.constraints.branch_flow_constraints import BranchFlowConstraints
from pypowsybl.opf.impl.constraints.dc_current_balance_constraints import DcCurrentBalanceConstraints
from pypowsybl.opf.impl.constraints.dc_ground_constraints import DcGroundConstraints
from pypowsybl.opf.impl.constraints.dc_line_constraints import DcLineConstraints
from pypowsybl.opf.impl.constraints.dc_switch_constraints import DcSwitchConstraints
from pypowsybl.opf.impl.constraints.hvdc_line_constraints import HvdcLineConstraints
from pypowsybl.opf.impl.constraints.power_balance_constraints import PowerBalanceConstraints
from pypowsybl.opf.impl.constraints.shunt_flow_constraints import ShuntFlowConstraints
from pypowsybl.opf.impl.constraints.static_var_compensator_reactive_limits_constraints import \
    StaticVarCompensatorReactiveLimitsConstraints
from pypowsybl.opf.impl.constraints.transformer_3w_flow_constraints import Transformer3wFlowConstraints
from pypowsybl.opf.impl.constraints.voltage_source_converter_constraints import VoltageSourceConverterConstraints
from pypowsybl.opf.impl.model.constraints import Constraints
from pypowsybl.opf.impl.model.variable_bounds import VariableBounds
from pypowsybl.opf.impl.problem.network_model import NetworkModel


@dataclass
class AcDcModel(NetworkModel):
    """Full AC/DC network equations. The setpoints of voltage source converters are not part of the model: the
    controls of the problem hold them (see ``Fixed``).

    The equations are grouped by the part of the network they describe, one method per group, and
    ``physics_equations`` gathers them. The angle reference, which fixes the voltage angle of the slack bus of each
    synchronous component, is the only structural bound.

    Attributes:
        twt_split_shunt_admittance: Whether to split the shunt admittance of transformers between both sides.
    """
    twt_split_shunt_admittance: bool = False

    def physics_equations(self) -> list[Constraints]:
        """All the equations of the model, in this order: branch flows, shunt flows, static VAR compensator limits, HVDC
        lines, AC power balance, boundary lines, three-winding transformers, DC lines, DC switches, converters, DC
        current balance and DC grounds."""
        return (self.branch_flow_equations()
                + self.shunt_flow_equations()
                + self.static_var_compensator_limit_equations()
                + self.hvdc_line_equations()
                + self.ac_power_balance_equations()
                + self.boundary_line_equations()
                + self.transformer_3w_equations()
                + self.dc_line_equations()
                + self.dc_switch_equations()
                + self.converter_equations()
                + self.dc_current_balance_equations()
                + self.dc_ground_equations())

    def structural_bounds(self) -> list[VariableBounds]:
        """The angle reference."""
        return [SlackBusAngleBounds()]

    def branch_flow_equations(self) -> list[Constraints]:
        """Power flows through lines and two-winding transformers."""
        return [BranchFlowConstraints(self.twt_split_shunt_admittance)]

    def shunt_flow_equations(self) -> list[Constraints]:
        """Active and reactive power of shunt compensators."""
        return [ShuntFlowConstraints()]

    def static_var_compensator_limit_equations(self) -> list[Constraints]:
        """Reactive power of static VAR compensators, between their susceptance limits."""
        return [StaticVarCompensatorReactiveLimitsConstraints()]

    def hvdc_line_equations(self) -> list[Constraints]:
        """Active power transfer and losses of HVDC lines between VSC converter stations."""
        return [HvdcLineConstraints()]

    def ac_power_balance_equations(self) -> list[Constraints]:
        """Active and reactive power balance at each AC bus."""
        return [PowerBalanceConstraints()]

    def boundary_line_equations(self) -> list[Constraints]:
        """Power flows through boundary lines."""
        return [BoundaryLineFlowConstraints()]

    def transformer_3w_equations(self) -> list[Constraints]:
        """Power flows through the legs of three-winding transformers."""
        return [Transformer3wFlowConstraints(self.twt_split_shunt_admittance)]

    def dc_line_equations(self) -> list[Constraints]:
        """Ohm's law along each closed DC line."""
        return [DcLineConstraints()]

    def dc_switch_equations(self) -> list[Constraints]:
        """Ohm's law across each closed DC switch."""
        return [DcSwitchConstraints()]

    def converter_equations(self) -> list[Constraints]:
        """Power balance and losses of voltage source converters."""
        return [VoltageSourceConverterConstraints()]

    def dc_current_balance_equations(self) -> list[Constraints]:
        """Current balance at each DC node."""
        return [DcCurrentBalanceConstraints()]

    def dc_ground_equations(self) -> list[Constraints]:
        """Zero voltage at the DC nodes of connected grounds."""
        return [DcGroundConstraints()]
