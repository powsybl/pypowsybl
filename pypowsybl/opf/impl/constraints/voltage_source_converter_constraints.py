# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import pyoptinterface as poi
from pyoptinterface import nl

from pypowsybl.opf.impl.model.constraints import Constraints
from pypowsybl.opf.impl.model.model import Model
from pypowsybl.opf.impl.model.model_parameters import ModelParameters
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_context import VariableContext

class VoltageSourceConverterConstraints(Constraints):
    """Losses and power balance of voltage source converters. Their setpoints are parts of the
    controls of the problem."""

    def add(self, parameters: ModelParameters, network_cache: NetworkCache, variable_context: VariableContext,
            model: Model) -> None:
        for converter_num, converter_row in enumerate(network_cache.voltage_source_converters.itertuples(index=False)):
            with nl.graph():
                dc_node1_id, dc_node2_id = converter_row.dc_node1_id, converter_row.dc_node2_id
                idle_loss, switching_loss, resistive_loss = (converter_row.idle_loss, converter_row.switching_loss,
                                                             converter_row.resistive_loss)

                dc_node1_num = network_cache.dc_nodes.index.get_loc(dc_node1_id)
                dc_node2_num = network_cache.dc_nodes.index.get_loc(dc_node2_id)
                # TODO: raises KeyError '' for a converter disconnected on the AC side (empty bus1_id), which the
                # check CONVERTERS_CONNECTED_ON_AC_SIDE rejects before the solve. The lookup is kept so that, without
                # the check, such a converter fails instead of being solved without its AC side.
                network_cache.buses.index.get_loc(converter_row.bus1_id)
                v1_var = variable_context.v_dc_vars[dc_node1_num]
                v2_var = variable_context.v_dc_vars[dc_node2_num]

                conv_p_var = variable_context.conv_p_vars[converter_num]
                conv_i_var = variable_context.conv_i_vars[converter_num]

                # Converter losses are modeled from the DC current magnitude:
                i_dc_var = nl.abs(conv_i_var)
                p_loss = idle_loss + switching_loss*i_dc_var + resistive_loss*nl.pow(i_dc_var,2)
                # Power balance: P_AC + P_DC = P_loss with P_DC = I * (V(dc_node1) - V(dc_node2)) and I oriented from dc_node1 to dc_node2.
                # Thus rectifier: P_AC > 0, P_DC < 0; inverter: P_AC < 0, P_DC > 0.
                conv_p_dc_eq = conv_p_var + conv_i_var * (v1_var - v2_var) - p_loss
                model.add_nl_constraint(conv_p_dc_eq, poi.Eq, 0.0)
