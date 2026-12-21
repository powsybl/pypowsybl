# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Setpoints of voltage source converters held according to their IIDM mode."""
import platform

import pytest

import pypowsybl as pp
from pypowsybl.opf import catalog

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

# Power balances solved by Ipopt hold to about 1e-8 MW.
P_TOLERANCE_MW = 1e-6


def test_the_v_dc_converter_balances_the_dc_system_whatever_its_target_p():
    """The converters of the back-to-back network share their DC nodes and have no losses: convA (V_DC) draws from
    the AC side exactly what convB (P_PCC) delivers to it. Had its target_p of 10 MW been held, as that of convB is,
    the DC system could not balance."""
    network = pp.network.create_ac_dc_back_to_back_network()
    network.update_voltage_source_converters(id='convA', target_p=10.0)
    p_pcc_target_p_mw = network.get_voltage_source_converters().loc['convB', 'target_p']

    result = pp.opf.run(network, catalog.loadflow())

    assert result.converged
    converters = network.get_voltage_source_converters()
    assert converters.loc['convB', 'p_ac'] == pytest.approx(p_pcc_target_p_mw, abs=P_TOLERANCE_MW)
    assert converters.loc['convA', 'p_ac'] == pytest.approx(-p_pcc_target_p_mw, abs=P_TOLERANCE_MW)
