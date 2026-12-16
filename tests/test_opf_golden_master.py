# Copyright (c) 2026, SuperGrid Institute (http://www.supergrid-institute.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
"""Golden master of the OPF solutions, used as a non-regression net during the OPF API refactoring.

Each case runs the OPF, through run_ac and through run() on the matching predefined problem, then compares the
network state written back (per unit) and the objective value with a recorded file, within absolute tolerances. The
tolerances are above the solver noise across platforms and well below the effect of a wiring error (missing penalty
or limit, parameter not passed on, fallback ignored).

The recorded files come from the legacy formulation of each mode, before the refactoring. Regenerating them records
the current formulation, through run() on the predefined problems.

To regenerate the recorded files, from the ``tests`` directory::

    python test_opf_golden_master.py
"""
import json
import math
import pathlib
import platform
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd
import pytest

import pypowsybl as pp
from pypowsybl.network import Network
from pypowsybl.opf import OptimalPowerFlowParameters, OptimalPowerFlowMode
from pypowsybl.opf.impl.problem import AcDcModel, OpfProblem, predefined_problems
from pypowsybl.opf.impl.run import run
from test_opf_acdc_reference_cases import create_back_to_back_dc_network

if platform.system() == 'Darwin' and platform.machine() == 'x86_64':
    pytest.skip("No version compatible with x86_64 macOS.", allow_module_level=True)

GOLDEN_MASTER_DIR = pathlib.Path(__file__).parent.parent / 'data' / 'opf_golden_master'
TOLERANCE = 1e-3
# The objective is a sum of squared deviations, flat at the optimum: its solver noise is below 2e-8 (Ipopt tol 1e-8
# versus 1e-10), while a 1 % error on a penalty weight moves it by about 1e-3.
OBJECTIVE_TOLERANCE = 1e-6

# Network state compared after the run, per element table: the attributes written back by the OPF.
COMPARED_ATTRIBUTES: dict[str, list[str]] = {
    'buses': ['v_mag', 'v_angle'],
    'generators': ['target_p', 'target_v', 'p', 'q'],
    'batteries': ['target_p', 'p', 'q'],
    'vsc_converter_stations': ['target_v', 'p', 'q'],
    'voltage_source_converters': ['p_ac', 'q_ac', 'p_dc1', 'p_dc2', 'target_p', 'target_v_dc', 'target_v_ac'],
    'dc_nodes': ['v'],
}


def create_ieee14_with_current_limit() -> Network:
    """ieee14 with a permanent current limit on L7-9-1, overloaded before redispatching."""
    network = pp.network.create_ieee14()
    network.create_loading_limits(pd.DataFrame.from_records(index='element_id', data=[
        {'element_id': 'L7-9-1', 'name': 'permanent', 'side': 'ONE',
         'type': 'CURRENT', 'value': 1000, 'acceptable_duration': np.inf,
         'fictitious': False, 'group_name': 'GROUP1'},
    ]))
    network.update_lines(id=['L7-9-1'], selected_limits_group_1=['GROUP1'])
    return network


def create_ieee14_sensitive_to_parameters() -> Network:
    """ieee14 with the L7-9-1 limit, where the custom redispatching parameters all change the solution.

    The transformers get a shunt susceptance, so that twt_split_shunt_admittance matters, and the reactive load at
    bus 14 pulls its voltage down to the 0.9 lower bound.
    """
    network = create_ieee14_with_current_limit()
    network.per_unit = True
    network.update_2_windings_transformers(id=['T4-7-1', 'T4-9-1', 'T5-6-1'], b=[0.05] * 3)
    network.per_unit = False
    network.update_loads(id=['B14-L'], q0=[35.0])
    return network


def create_ac_dc_bipolar_with_voltage_regulator_on() -> Network:
    network = pp.network.create_ac_dc_bipolar_network()
    network.update_voltage_source_converters(id='conv23', target_v_ac=400.0)
    network.update_voltage_source_converters(id='conv23', voltage_regulator_on=True)
    return network


def custom_redispatching_parameters() -> OptimalPowerFlowParameters:
    return OptimalPowerFlowParameters(mode=OptimalPowerFlowMode.REDISPATCHING,
                                      reactive_bounds_reduction=0.2,
                                      twt_split_shunt_admittance=True,
                                      default_voltage_bounds=(0.9, 1.1))


def custom_redispatching_problem() -> OpfProblem:
    problem = predefined_problems.redispatching()
    problem.limits.reactive_bounds_reduction = 0.2
    problem.limits.default_voltage_bounds = (0.9, 1.1)
    problem.model = AcDcModel(twt_split_shunt_admittance=True)
    return problem


@dataclass(frozen=True)
class Case:
    name: str
    create_network: Callable[[], Network]
    create_parameters: Callable[[], OptimalPowerFlowParameters]
    create_problem: Callable[[], OpfProblem]


def _mode(mode: OptimalPowerFlowMode) -> Callable[[], OptimalPowerFlowParameters]:
    return lambda: OptimalPowerFlowParameters(mode=mode)


LOADFLOW = (_mode(OptimalPowerFlowMode.LOADFLOW), predefined_problems.loadflow)
REDISPATCHING = (_mode(OptimalPowerFlowMode.REDISPATCHING), predefined_problems.redispatching)
ACDC = (_mode(OptimalPowerFlowMode.ACDC), predefined_problems.acdc)
CUSTOM_REDISPATCHING = (custom_redispatching_parameters, custom_redispatching_problem)

CASES = [
    Case('loadflow_ieee14', pp.network.create_ieee14, *LOADFLOW),
    Case('loadflow_ieee118', pp.network.create_ieee118, *LOADFLOW),
    Case('loadflow_metrix_six_buses', pp.network.create_metrix_tutorial_six_buses_network, *LOADFLOW),
    Case('loadflow_micro_grid_be', pp.network.create_micro_grid_be_network, *LOADFLOW),
    Case('loadflow_ac_dc_bipolar_voltage_regulator_on', create_ac_dc_bipolar_with_voltage_regulator_on, *LOADFLOW),
    Case('redispatching_ieee14_current_limit', create_ieee14_with_current_limit, *REDISPATCHING),
    Case('redispatching_metrix_six_buses', pp.network.create_metrix_tutorial_six_buses_network, *REDISPATCHING),
    Case('acdc_ac_dc_bipolar', pp.network.create_ac_dc_bipolar_network, *ACDC),
    Case('acdc_back_to_back', create_back_to_back_dc_network, *ACDC),
    Case('parameters_ieee14', create_ieee14_sensitive_to_parameters, *CUSTOM_REDISPATCHING),
]


def _to_json_value(value: float) -> float | None:
    return None if math.isnan(value) else float(value)


def network_state(network: Network) -> dict[str, dict[str, dict[str, float | None]]]:
    """Per unit values of the compared attributes: table -> attribute -> element id -> value (None for NaN)."""
    old_per_unit = network.per_unit
    network.per_unit = True
    try:
        state = {}
        for table, attributes in COMPARED_ATTRIBUTES.items():
            df = getattr(network, f'get_{table}')(attributes=attributes)
            if len(df):
                state[table] = {attribute: {str(element_id): _to_json_value(value)
                                            for element_id, value in df[attribute].items()}
                                for attribute in attributes}
        return state
    finally:
        network.per_unit = old_per_unit


def run_case(case: Case) -> dict:
    network = case.create_network()
    converged = pp.opf.run_ac(network, case.create_parameters())
    return {'converged': converged, 'state': network_state(network)}


def golden_master_file(case: Case) -> pathlib.Path:
    return GOLDEN_MASTER_DIR / f'{case.name}.json'


def compare_states(expected: dict, actual: dict, tolerance: float) -> tuple[list[str], float]:
    """Return the differences beyond the tolerance, and the largest absolute deviation found."""
    differences = []
    max_deviation = 0.0
    if expected.keys() != actual.keys():
        differences.append(f'tables: expected {sorted(expected)}, got {sorted(actual)}')
    for table in expected.keys() & actual.keys():
        for attribute, expected_values in expected[table].items():
            actual_values = actual[table].get(attribute, {})
            if expected_values.keys() != actual_values.keys():
                differences.append(f'{table}.{attribute}: element ids differ')
                continue
            for element_id, expected_value in expected_values.items():
                actual_value = actual_values[element_id]
                if expected_value is None or actual_value is None:
                    if expected_value is not actual_value:
                        differences.append(f'{table}.{attribute}[{element_id}]: '
                                           f'expected {expected_value}, got {actual_value}')
                    continue
                deviation = abs(actual_value - expected_value)
                max_deviation = max(max_deviation, deviation)
                if deviation > tolerance:
                    differences.append(f'{table}.{attribute}[{element_id}]: '
                                       f'expected {expected_value}, got {actual_value}')
    return differences, max_deviation


def assert_state_reproduced(case: Case, expected: dict, actual: dict) -> None:
    differences, max_deviation = compare_states(expected, actual, TOLERANCE)
    # Shown with pytest -rP: the deviation observed on each platform, to tighten the tolerance if the margin allows.
    print(f'{case.name} on {platform.system()} {platform.machine()}: max deviation {max_deviation:.3g}')
    assert not differences, '\n'.join(differences)


@pytest.mark.parametrize('case', CASES, ids=[case.name for case in CASES])
def test_run_ac_reproduces_the_golden_master(case: Case):
    expected = json.loads(golden_master_file(case).read_text())

    actual = run_case(case)

    assert actual['converged'] == expected['converged']
    assert_state_reproduced(case, expected['state'], actual['state'])


@pytest.mark.parametrize('case', CASES, ids=[case.name for case in CASES])
def test_run_on_the_predefined_problem_reproduces_the_golden_master(case: Case):
    expected = json.loads(golden_master_file(case).read_text())
    network = case.create_network()

    result = run(network, case.create_problem())

    assert result.converged == expected['converged']
    print(f'{case.name}: objective deviation {abs(result.objective - expected["objective"]):.3g}')
    assert result.objective == pytest.approx(expected['objective'], abs=OBJECTIVE_TOLERANCE)
    assert_state_reproduced(case, expected['state'], network_state(network))


def record_case(case: Case) -> dict:
    network = case.create_network()
    result = run(network, case.create_problem())
    return {'converged': result.converged, 'objective': result.objective, 'state': network_state(network)}


def regenerate() -> None:
    GOLDEN_MASTER_DIR.mkdir(parents=True, exist_ok=True)
    for case in CASES:
        result = record_case(case)
        golden_master_file(case).write_text(json.dumps(result, indent=1, sort_keys=True) + '\n')
        print(f'{case.name}: converged={result["converged"]}')


if __name__ == '__main__':
    regenerate()
