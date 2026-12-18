# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from abc import ABC, abstractmethod

from pypowsybl.opf.impl.model.constraints import Constraints
from pypowsybl.opf.impl.model.variable_bounds import VariableBounds


class NetworkModel(ABC):
    """Network equations of a problem. Each subclass describes one formulation, such as the full AC/DC
    equations or a linearized model.

    The model provides the equations of the network and its structural bounds, the bounds that are part of the
    formulation, such as the angle reference. It provides neither the limits, nor the controls, nor the numerical
    safeguards: the problem and the solve parameters add them. A subclass that does not provide both methods cannot
    be instantiated.
    """

    @abstractmethod
    def physics_equations(self) -> list[Constraints]:
        """The equations of the network."""

    @abstractmethod
    def structural_bounds(self) -> list[VariableBounds]:
        """The bounds that are part of the formulation. They are applied after the bounds of the limits and the
        numerical safeguards, so that a limit cannot loosen them."""
