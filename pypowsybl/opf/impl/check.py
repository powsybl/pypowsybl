# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Optional

from pypowsybl.network import Network

if TYPE_CHECKING:
    from pypowsybl.opf.impl.problem.problem import OpfProblem


@dataclass(frozen=True)
class Check:
    """Check of the network, run before the solve.

    The function returns nothing and raises a :class:`NetworkCheckError` when the network does not meet the condition
    checked. The run raises it again with the check attached, so that its message starts with the title. Any other
    exception raised by the function goes through unchanged. The problem passed to the function is the one the run
    works on.

    The checks are deep copied with the problem at each run.

    Attributes:
        title: Name of the condition checked, shown at the start of the error message.
        function: Function that checks the network and the problem.
    """
    title: str
    function: Callable[[Network, 'OpfProblem'], None]


class NetworkCheckError(Exception):
    """Raised by the function of a check when the network does not meet its condition.

    The run raises it again with the check that failed.

    Args:
        detail: Why the network does not meet the condition.
        check: The check that failed, set by the run.

    Attributes:
        detail: Message of the check, without its title.
        check: The check that failed, equal (``==``) to the one put in the problem. ``None`` until the run sets it.
    """

    def __init__(self, detail: str, check: Optional[Check] = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.check = check

    def __str__(self) -> str:
        return f'{self.check.title}: {self.detail}' if self.check is not None else self.detail
