# Copyright (c) 2026, Elia Group (https://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from typing import List
from pypowsybl import _pypowsybl


def set_default_provider(provider: str) -> None:
    """
    Set the default state estimation provider.

    Args:
        provider: name of the default state estimation provider to set
    """
    _pypowsybl.set_default_state_estimation_provider(provider)


def get_default_provider() -> str:
    """
    Get the current default state estimation provider.

    Returns:
        the name of the current default state estimation provider
    """
    return _pypowsybl.get_default_state_estimation_provider()


def get_provider_names() -> List[str]:
    """
    Get list of supported provider names.

    Returns:
        the list of supported provider names
    """
    return _pypowsybl.get_state_estimation_provider_names()


def get_provider_parameters_names(provider: str = '') -> List[str]:
    """
    Get list of parameters for the specified state estimation provider.

    Args:
        provider: the provider, if not specified the provider will be the default one.

    Returns:
        the list of provider's parameters
    """
    return _pypowsybl.get_state_estimation_provider_parameters_names(provider)
