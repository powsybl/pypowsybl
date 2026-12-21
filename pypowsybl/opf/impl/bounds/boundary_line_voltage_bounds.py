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
from pypowsybl.opf.impl.util import TRACE_LEVEL, BoundaryLineRow

logger = logging.getLogger(__name__)


class BoundaryLineVoltageBounds(VariableBounds):
    def add(self, parameters: ModelParameters, network_cache: NetworkCache,
            variable_context: VariableContext, model: Model) -> None:
        for bl_num, row in enumerate(cast(list[BoundaryLineRow], network_cache.boundary_lines.itertuples())):
            if row.bus_id:
                v_bounds = Bounds.get_voltage_bounds(None, None, parameters.default_voltage_bounds)
                logger.log(TRACE_LEVEL, f"Add voltage magnitude bounds {v_bounds} to boundary line bus '{row.Index}' (num={bl_num})'")
                bl_index = variable_context.bl_num_2_index[bl_num]
                model.set_variable_bounds(variable_context.bl_v_vars[bl_index],
                                          *Bounds.fix(row.Index, v_bounds.min_value, v_bounds.max_value, parameters.diagnostic_level(logging.WARNING)))
                model.set_variable_start(variable_context.bl_v_vars[bl_index], 1.0)
