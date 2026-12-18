#
# Copyright (c) 2026, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import logging
from typing import cast

from pypowsybl.opf.impl.model.model import Model
from pypowsybl.opf.impl.model.model_parameters import ModelParameters
from pypowsybl.opf.impl.model.variable_bounds import VariableBounds
from pypowsybl.opf.impl.model.variable_context import VariableContext
from pypowsybl.opf.impl.model.bounds import Bounds
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.util import TRACE_LEVEL, GeneratorRow

logger = logging.getLogger(__name__)

class BatteryPowerBounds(VariableBounds):
    def add(self, parameters: ModelParameters, network_cache: NetworkCache,
            variable_context: VariableContext, model: Model) -> None:
        # battery active and reactive power bounds
        for bat_num, row in enumerate(cast(list[GeneratorRow], network_cache.batteries.itertuples())):
            if row.bus_id:
                p_bounds = Bounds(row.min_p, row.max_p).mirror()
                logger.log(TRACE_LEVEL, f"Add active power bounds {p_bounds} to battery '{row.Index}' (num={bat_num})")
                bat_p_index = variable_context.bat_p_num_2_index[bat_num]
                model.set_variable_bounds(variable_context.bat_p_vars[bat_p_index], *Bounds.fix(row.Index, p_bounds.min_value, p_bounds.max_value, parameters.diagnostic_level(logging.WARNING)))

                bat_q_index = variable_context.bat_q_num_2_index[bat_num]
                if bat_q_index != -1: # valid
                    q_bounds = Bounds.get_reactive_power_bounds(row).reduce(parameters.reactive_bounds_reduction).mirror()
                    logger.log(TRACE_LEVEL, f"Add reactive power bounds {q_bounds} to battery '{row.Index}' (num={bat_num})")
                    model.set_variable_bounds(variable_context.bat_q_vars[bat_q_index], *Bounds.fix(row.Index, q_bounds.min_value, q_bounds.max_value, parameters.diagnostic_level(logging.WARNING)))
