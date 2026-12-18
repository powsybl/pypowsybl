# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import pyoptinterface as poi

from pypowsybl.opf.impl.model.constraints import Constraints
from pypowsybl.opf.impl.model.model import Model
from pypowsybl.opf.impl.model.model_parameters import ModelParameters
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_context import VariableContext
from pypowsybl.opf.impl.target import Quantity


class ConverterSetpointConstraints(Constraints):
    """Equalities that hold voltage source converters at their setpoints, for the quantities of ``fixed``.

    Each converter connected on its AC side is held at the setpoints its IIDM mode uses:

    - ``ACTIVE_POWER``: ``target_p`` of converters in ``P_PCC`` control mode;
    - ``DC_VOLTAGE``: ``target_v_dc`` of converters in ``V_DC`` control mode;
    - ``VOLTAGE``: ``target_v_ac`` of converters with ``voltage_regulator_on``, on the bus of their AC side;
    - ``REACTIVE_POWER``: ``target_q`` of converters without ``voltage_regulator_on``.
    """

    def __init__(self, fixed: frozenset[Quantity]) -> None:
        self._fixed = fixed

    def add(self, parameters: ModelParameters, network_cache: NetworkCache, variable_context: VariableContext,
            model: Model) -> None:
        for converter_num, converter_row in enumerate(network_cache.voltage_source_converters.itertuples(index=False)):
            bus1_id = converter_row.bus1_id
            if not bus1_id:
                continue
            voltage_regulator_on, control_mode = converter_row.voltage_regulator_on, converter_row.control_mode

            if Quantity.ACTIVE_POWER in self._fixed and control_mode == "P_PCC":
                # target_p follows the VSC AC-terminal load convention:
                # positive P_AC means the converter absorbs active power from the AC network.
                conv_p_var = variable_context.conv_p_vars[converter_num]
                model.add_linear_constraint(conv_p_var - converter_row.target_p, poi.Eq, 0.0)

            if Quantity.DC_VOLTAGE in self._fixed and control_mode == "V_DC":
                v1_var = variable_context.v_dc_vars[network_cache.dc_nodes.index.get_loc(converter_row.dc_node1_id)]
                v2_var = variable_context.v_dc_vars[network_cache.dc_nodes.index.get_loc(converter_row.dc_node2_id)]
                model.add_linear_constraint(v1_var - v2_var - converter_row.target_v_dc, poi.Eq, 0.0)

            if voltage_regulator_on:
                if Quantity.VOLTAGE in self._fixed:
                    bus1_v_var = variable_context.v_vars[network_cache.buses.index.get_loc(bus1_id)]
                    model.add_linear_constraint(bus1_v_var - converter_row.target_v_ac, poi.Eq, 0.0)
            elif Quantity.REACTIVE_POWER in self._fixed:
                conv_q_var = variable_context.conv_q_vars[converter_num]
                model.add_linear_constraint(conv_q_var - converter_row.target_q, poi.Eq, 0.0)
