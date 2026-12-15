# Copyright (c) 2024, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from warnings import warn
from typing import Optional

from pypowsybl import _pypowsybl
from pypowsybl.network import Network
from .crac import Crac
from .glsk import Glsk
from .parameters import Parameters as RaoParameters
from .rao_result import RaoResult


class Rao:
    """
    Allows to run a remedial action optimisation on a network
    """

    def __init__(self, handle: _pypowsybl.JavaHandle):
        self._handle = handle

    def run(self, crac: Crac, network: Network, parameters: Optional[RaoParameters] = None, rao_provider: str = "SearchTreeRao", loop_flow_glsk: Optional[Glsk] = None) -> RaoResult:
        """
        Run a rao from a set of input buffers
        """
        if rao_provider is None or rao_provider != "OpenRAO":
            warn("Since v1.18.0, rao_provider is deprecated in OpenRAO is now the only provider.", DeprecationWarning)

        if parameters is None:
            parameters = RaoParameters()

        if loop_flow_glsk is not None:
            _pypowsybl.set_loopflow_glsk(self._handle, loop_flow_glsk._handle)

        rao_result = _pypowsybl.run_rao(network=network._handle, crac=crac._handle, rao_context=self._handle, parameters=parameters._to_c_parameters())
        return RaoResult(rao_result, crac._handle)

    def run_voltage_monitoring(self,  crac: Crac, network: Network, rao_result: RaoResult, parameters: Optional[RaoParameters] = None, provider_str: str = '', monitoring_glsk: Optional[Glsk] = None) -> RaoResult:
        if parameters is None:
            parameters = RaoParameters()

        if monitoring_glsk is not None:
            _pypowsybl.set_monitoring_glsk(self._handle, monitoring_glsk._handle)

        result_handle = _pypowsybl.run_voltage_monitoring(network._handle, rao_result._handle_result, crac._handle, self._handle, parameters._to_c_parameters(), provider_str)
        return RaoResult(result_handle, crac._handle)

    def run_angle_monitoring(self, crac: Crac, network: Network,  rao_result: RaoResult, parameters: Optional[RaoParameters] = None, provider_str: str = '', monitoring_glsk: Optional[Glsk] = None) -> RaoResult:
        if parameters is None:
            parameters = RaoParameters()

        if monitoring_glsk is not None:
            _pypowsybl.set_monitoring_glsk(self._handle, monitoring_glsk._handle)

        result_handle = _pypowsybl.run_angle_monitoring(network._handle, rao_result._handle_result, crac._handle, self._handle, parameters._to_c_parameters(), provider_str)
        return RaoResult(result_handle, crac._handle)
