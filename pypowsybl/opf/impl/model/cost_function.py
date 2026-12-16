#
# Copyright (c) 2026, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from abc import ABC, abstractmethod
from typing import Optional

from pyoptinterface import ExprBuilder

from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_context import VariableContext
from pypowsybl.opf.impl.target import Target


class CostFunction(ABC):
    """What an optimal power flow minimizes, besides the control penalties of the problem.

    Subclasses implement :meth:`create`. Its arguments, the network data cache and the optimization variables, are
    internal classes: their interface may change without notice.

    A run works on a deep copy of the problem, cost function included, so an instance must support
    ``copy.deepcopy``. The run calls :meth:`create` on the copy: state stored during the call is found on
    ``result.problem.cost_function``, not on the instance passed. Avoid holding large objects, such as a
    ``Network``, which would be copied at each run; read what is needed from them when building the instance.

    Args:
        name: Name shown in the logs. Defaults to the name of the class.
    """

    def __init__(self, name: Optional[str] = None):
        self._name = name if name is not None else type(self).__name__

    @property
    def name(self) -> str:
        """Name shown in the logs."""
        return self._name

    @abstractmethod
    def create(self, network_cache: NetworkCache, variable_context: VariableContext) -> ExprBuilder:
        """Build the expression to minimize.

        Args:
            network_cache: Network data, in per unit.
            variable_context: Optimization variables of the network elements.

        Returns:
            A linear or quadratic pyoptinterface expression.
        """

    def priced(self) -> Optional[set[Target]]:
        """Declare what this cost function puts a value on.

        This declaration is reserved for checks run before the solve, which are not yet implemented.

        For instance, a cost function that minimizes the active power of generators returns
        ``{Target(ElementType.GENERATOR, Quantity.ACTIVE_POWER)}``.

        Returns:
            The targets valued by this cost function, or None if unknown.
        """
        return None
