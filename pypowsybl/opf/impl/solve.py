#
# Copyright (c) 2026, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import logging
import time
from typing import NamedTuple

import pyoptinterface as poi
from pypowsybl._pypowsybl import ElementType

from pypowsybl.network import Network
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.opf_model import OpfModel
from pypowsybl.opf.impl.network_statistics import NetworkStatistics
from pypowsybl.opf.impl.acdc_network_validator import validate_acdc_network
from pypowsybl.opf.impl.settings import WriteBack
from pypowsybl.opf.impl.translator import Translation
logger = logging.getLogger(__name__)


class SolveOutcome(NamedTuple):
    """Outcome of a solve: the solver termination status and the objective value at the end of the solve."""
    status: poi.TerminationStatusCode
    objective: float


def is_converged(status: poi.TerminationStatusCode) -> bool:
    return status in (poi.TerminationStatusCode.OPTIMAL, poi.TerminationStatusCode.LOCALLY_SOLVED)


def solve(network: Network, translation: Translation, write_back: WriteBack) -> SolveOutcome:
    """Build the optimization model of a translated problem, solve it, and write the solution back to the
    network as the write back rule says."""
    validate_acdc_network(network)

    with NetworkCache(network) as network_cache:
        model_parameters = translation.model_parameters
        opf_model = OpfModel.build(network_cache, model_parameters, translation.variable_bounds,
                                   translation.constraints, translation.cost_function)

        network_stats = NetworkStatistics(network_cache)
        network_stats.add(ElementType.GENERATOR, 'target_v')
        network_stats.add(ElementType.BATTERY, 'target_v')
        network_stats.add(ElementType.VSC_CONVERTER_STATION, 'target_v')
        network_stats.add(ElementType.GENERATOR, 'target_p')
        network_stats.add(ElementType.BATTERY, 'target_p')
        network_stats.add(ElementType.VSC_CONVERTER_STATION, 'target_p')

        logger.info(f"Starting optimization with {model_parameters.solver_type.name}...")
        start = time.perf_counter()

        opf_model.model.set_model_attribute(poi.ModelAttribute.Silent, False)
        opf_model.model.optimize()
        status = opf_model.model.get_model_attribute(poi.ModelAttribute.TerminationStatus)

        logger.info(f"Optimization ends with status {status.name} in {time.perf_counter() - start:.3f} seconds.")

        # for debugging
        opf_model.analyze_violations(model_parameters)

        objective = opf_model.model.get_model_attribute(poi.ModelAttribute.ObjectiveValue)
        converged = is_converged(status)
        if converged and write_back == WriteBack.ON_SUCCESS:
            opf_model.update_network()

        network_stats.print()

        return SolveOutcome(status, objective)
