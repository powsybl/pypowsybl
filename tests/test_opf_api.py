# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
import platform

import pyoptinterface as poi
import pytest
from pyoptinterface import ExprBuilder

import pypowsybl as pp
from pypowsybl.network import ElementType
from pypowsybl.opf import OptimalPowerFlowMode, OptimalPowerFlowParameters
from pypowsybl.opf.impl.model.cost_function import CostFunction
from pypowsybl.opf.impl.model.network_cache import NetworkCache
from pypowsybl.opf.impl.model.variable_context import VariableContext
from pypowsybl.opf.impl.problem import Penalized, Variable, catalog
from pypowsybl.opf.impl.run import run
from pypowsybl.opf.impl.settings import Settings, WriteBack
from pypowsybl.opf.impl.target import Quantity, Target

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

not_implemented = pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="run() is not implemented yet")

GEN_P = Target(ElementType.GENERATOR, Quantity.ACTIVE_POWER)
GEN_V = Target(ElementType.GENERATOR, Quantity.VOLTAGE)
BAT_P = Target(ElementType.BATTERY, Quantity.ACTIVE_POWER)


class MinimizeTotalGeneration(CostFunction):
    def create(self, network_cache: NetworkCache, variable_context: VariableContext) -> ExprBuilder:
        cost = poi.ExprBuilder()
        for gen_num, row in enumerate(network_cache.generators.itertuples(index=False)):
            if row.bus_id:
                cost -= variable_context.gen_p_vars[gen_num]
        return cost

    def priced(self) -> set[Target]:
        return {GEN_P}


@pytest.mark.parametrize('factory', [catalog.loadflow, catalog.redispatching, catalog.acdc])
def test_ready_made_problem_is_a_new_instance(factory):
    """Each call to a ready-made factory returns an independent instance: mutating one problem does not
    alter the next one built.
    """
    reference = factory()
    problem = factory()
    assert problem is not reference
    problem.controls[GEN_V] = Penalized(quadratic=5)
    problem.controls[BAT_P] = Penalized(linear=5)
    problem.limits.enforced.add(Target(ElementType.LINE, Quantity.VOLTAGE))
    problem.limits.reactive_bounds_reduction = 0.3
    problem.model.twt_split_shunt_admittance = True
    other = factory()
    assert other.controls == reference.controls
    assert other.limits == reference.limits
    assert other.model == reference.model


@not_implemented
def test_example_1_loadflow():
    """Example 1: running the loadflow problem on the IEEE 14 network converges (expected failure until
    run() is implemented).
    """
    result = run(pp.network.create_ieee14(), catalog.loadflow())
    assert result.converged


@not_implemented
def test_example_3_acdc_without_write_back():
    """Example 3: running the AC/DC problem with write-back disabled converges (expected failure until
    run() is implemented).
    """
    result = run(pp.network.create_ac_dc_bipolar_network(), catalog.acdc(),
                 settings=Settings(write_back=WriteBack.NEVER))
    assert result.converged


def test_example_4_legacy_call():
    """Example 4: the legacy pp.opf.run_ac entry point still converges with redispatching mode and custom
    parameters.
    """
    network = pp.network.create_ieee14()
    converged = pp.opf.run_ac(network, OptimalPowerFlowParameters(
        mode=OptimalPowerFlowMode.REDISPATCHING, reactive_bounds_reduction=0.2,
        twt_split_shunt_admittance=True, default_voltage_bounds=(0.9, 1.1)))
    assert converged


@not_implemented
def test_example_5_user_cost_function_run():
    """Example 5: running a problem with a user-defined cost function converges (expected failure until
    run() is implemented).
    """
    problem = catalog.loadflow()
    problem.cost_function = MinimizeTotalGeneration()
    problem.controls[GEN_P] = Variable()
    result = run(pp.network.create_ieee14(), problem)
    assert result.converged
