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
    def __init__(self, name: Optional[str] = None):
        self._name = name if name is not None else type(self).__name__

    @property
    def name(self) -> str:
        return self._name

    @abstractmethod
    def create(self, network_cache: NetworkCache, variable_context: VariableContext) -> ExprBuilder:
        pass

    def priced(self) -> Optional[set[Target]]:
        """Declare what this cost function puts a value on, so that checks run before the solve can rely on it.

        For instance, a cost function that minimizes the active power of generators returns
        ``{Target(ElementType.GENERATOR, Quantity.ACTIVE_POWER)}``.

        Returns:
            The targets valued by this cost function, or None if unknown.
        """
        return None
