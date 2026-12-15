#
# Copyright (c) 2026, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from typing import Optional

from pypowsybl.network import Network
from pypowsybl.opf.impl.parameters import OptimalPowerFlowParameters
from pypowsybl.opf.impl.settings import WriteBack
from pypowsybl.opf.impl.solve import is_converged, solve


# pip install pyoptinterface llvmlite tccbox
#
# git clone https://github.com/coin-or-tools/ThirdParty-Mumps.git
# cd ThirdParty-Mumps
# ./get.Mumps
# ./configure --prefix $HOME/mumps
# make -j 8
# make install
#
# git clone https://github.com/coin-or/Ipopt
# cd Ipopt/
# ./configure --prefix $HOME/ipopt --with-mumps-cflags="-I$HOME/mumps/include/coin-or/mumps/" --with-mumps-lflags="-L$HOME/mumps/lib -lcoinmumps"
# make -j 8
# make install
#
# export LD_LIBRARY_PATH=$LD_LIBRARY_PATH:$HOME/mumps/lib:$HOME/ipopt/lib
#
class OptimalPowerFlow:
    def __init__(self, network: Network) -> None:
        self._network = network

    def run(self, parameters: OptimalPowerFlowParameters) -> bool:
        return is_converged(solve(self._network, parameters, WriteBack.ON_SUCCESS).status)


def run_ac(network: Network, parameters: Optional[OptimalPowerFlowParameters] = None) -> bool:
    """Run AC optimal power flow on the provided network.

    Args:
        network (Network): The network on which to solve the optimal power flow.
        parameters (OptimalPowerFlowParameters, optional): Optimization parameters and solver settings.
            Defaults to a fresh OptimalPowerFlowParameters().

    Returns:
        bool: True if the optimization terminated with an optimal or locally solved status, False otherwise.
    """
    if parameters is None:
        parameters = OptimalPowerFlowParameters()
    opf = OptimalPowerFlow(network)
    return opf.run(parameters)
