#
# Copyright (c) 2026, Elia Group (http://www.eliagroup.eu)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
#
# SPDX-License-Identifier: MPL-2.0
#
"""
Scenarios of the PGO training workload, one per typical use of pypowsybl.

The scenarios run one after the other, in one process that writes one profile. (parallel runs don't seem to work well). 
The amount of work of each scenario sets how hot its code is in the final build, relative to the other scenarios: 
keep them in proportion to how much time users spend in each use case. 

The main training grid is the RELICAP common grid model (CGM): eight node/breaker CGMES 2.4 models of
synthetic TSOs (Belgovia, Britheim, Espheim, Galia, Nordheim, Svedala and two HVDC links), merged on a
common boundary. powsybl-core publishes it in its powsybl-cgmes-conformity artifact, a
dependency of the pypowsybl Java build, so the prepare step reads it from that jar.

Only realistic, successful calls belong here: error paths and exotic options would teach the compiler
that rare code is hot.
"""
import io
import json
import os
import re
import shutil
import zipfile
from pathlib import Path
from typing import Callable, Dict, List

import numpy as np
import pandas as pd

import pypowsybl as pp
import pypowsybl.loadflow as lf
from pypowsybl.network import Network

DATA_DIR = Path(__file__).resolve().parents[2] / 'data'
RAO_DIR = DATA_DIR / 'rao'

# Amount of work of each scenario: the repetition counts below are multiples of it, so that the scenarios
# keep their proportions. The workload takes about 40 s with an instrumented build.
SCALE = 1

# Written by the prepare step, read by the other scenarios: the RELICAP CGM as a CGMES zip, the training
# grid derived from it (countries, solved state) as XIIDM, a CRAC and RAO parameters for it.
RELICAP_CGM = 'relicap_cgm.zip'
TRAINING_GRID = 'training_grid.xiidm'
TRAINING_CRAC = 'training_crac.json'
TRAINING_RAO_PARAMETERS = 'training_rao_parameters.json'

# Bundled node/breaker CGMES test cases
CGMES_CASES = ['CGMES_Full.zip', 'MicroGridTestConfiguration_T4_BE_BB_Complete_v2.zip']

# The RELICAP CGM in the powsybl-cgmes-conformity jar: the EQ and SSH files of each IGM, and the merged
# common data and boundary, as in powsybl-core's ReliCapGridCatalog.nineRealms()
RELICAP_GRID = 'relicap-grid/Grid/'
RELICAP_IGM_FILE = re.compile(r'relicap-grid/Grid/IGM_[^/]+/20220615T2230Z_(?:_|2D_)([^/]+)_(EQ|SSH)_1\.xml')
RELICAP_BOUNDARY = RELICAP_GRID + 'CommonAndBoundaryData/CommonData_and_Boundary_merged.xml'
# The realms have no country: give each one a country, for country zones (sensitivities, GLSK). The HVDC
# link models get the country of their first end.
REALM_COUNTRIES = {'Belgovia': 'BE', 'Britheim': 'GB', 'Espheim': 'DK', 'Galia': 'FR', 'Nordheim': 'NO',
                   'Svedala': 'SE', 'HVDC-Espheim-Svedala': 'DK', 'HVDC-Nordheim-Galia': 'NO'}
CONFORMITY_ARTIFACT = Path('com', 'powsybl', 'powsybl-cgmes-conformity')


class Context:
    def __init__(self, grids_dir: Path, work_dir: Path):
        self.grids_dir = grids_dir
        self.work_dir = work_dir

    def training_grid(self) -> Network:
        return pp.network.load(self.grids_dir / TRAINING_GRID)


def _find_conformity_jar() -> Path:
    """
    The powsybl-cgmes-conformity jar most recently resolved in the Maven local repository (by the Java build):
    $MAVEN_REPO_LOCAL, then ~/.m2/repository.
    """
    repositories = [Path(os.environ['MAVEN_REPO_LOCAL'])] if os.environ.get('MAVEN_REPO_LOCAL') else []
    repositories.append(Path.home() / '.m2' / 'repository')
    jars = [jar for repository in repositories
            for jar in (repository / CONFORMITY_ARTIFACT).glob('*/powsybl-cgmes-conformity-*.jar')
            if not jar.name.endswith(('-sources.jar', '-javadoc.jar', '-tests.jar'))]
    if not jars:
        raise RuntimeError(f'powsybl-cgmes-conformity jar not found in {[str(r) for r in repositories]}: build the '
                           f'Java project first, it resolves the jar in the Maven local repository')
    return max(jars, key=lambda jar: jar.stat().st_mtime)


def _check_converged(results: List[lf.ComponentResult]) -> None:
    if results[0].status != lf.ComponentStatus.CONVERGED:
        raise RuntimeError(f'load flow did not converge: {results[0].status}')


def _ac_parameter_sets() -> List[lf.Parameters]:
    """A few common load flow configurations: defaults, distributed slack on loads, transformer voltage control."""
    return [
        lf.Parameters(),
        lf.Parameters(balance_type=lf.BalanceType.PROPORTIONAL_TO_LOAD, distributed_slack=True),
        lf.Parameters(transformer_voltage_control_on=True, use_reactive_limits=True,
                      voltage_init_mode=lf.VoltageInitMode.DC_VALUES),
    ]


# ---------------------------------------------------------------------------------------------------------------
# prepare: extracts the RELICAP CGM, derives the training grid from it, writes a CRAC for it
# ---------------------------------------------------------------------------------------------------------------
def _extract_relicap_cgm(jar: Path, target: Path) -> Dict[str, str]:
    """
    Writes the RELICAP CGM files of the conformity jar to the target zip. Returns the realm of each IGM,
    by the id of its EQ model, which is the id of its subnetwork once imported.
    """
    realms = {}
    with zipfile.ZipFile(jar) as src, zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as dst:
        for name in src.namelist():
            match = RELICAP_IGM_FILE.fullmatch(name)
            if match or name == RELICAP_BOUNDARY:
                data = src.read(name)
                dst.writestr(name.rsplit('/', 1)[-1], data)
                if match and match.group(2) == 'EQ':
                    model_id = re.search(rb'<md:FullModel rdf:about="([^"]+)"', data).group(1).decode()
                    realms[model_id] = match.group(1)
    if len(realms) != len(REALM_COUNTRIES):
        raise RuntimeError(f'expected the {len(REALM_COUNTRIES)} IGMs of the RELICAP CGM in {jar}, found {realms}')
    return realms


def _create_training_grid(cgm: Path, realms: Dict[str, str]) -> Network:
    """The RELICAP CGM, with countries, reactive limits covering its solved state, after an AC load flow."""
    net = pp.network.load(cgm)
    for subnetwork_id, realm in realms.items():
        substations = net.get_sub_network(subnetwork_id).get_substations(attributes=[]).index
        net.update_substations(pd.DataFrame(index=substations, data={'country': REALM_COUNTRIES[realm]}))

    # with their reactive limits, some generators cannot hold the SSH voltage targets: the load flow then
    # switches buses between PV and PQ until it gives up. Widen the limits of these generators only.
    _check_converged(lf.run_ac(net, lf.Parameters(use_reactive_limits=False)))
    gens = net.get_generators(attributes=['min_q', 'max_q', 'q', 'reactive_limits_kind'])
    q = -gens['q'].fillna(0)
    beyond = gens[(gens['reactive_limits_kind'] == 'MIN_MAX') & ((q < gens['min_q']) | (q > gens['max_q']))]
    q = q[beyond.index]
    net.create_minmax_reactive_limits(pd.DataFrame(index=beyond.index, data={
        'min_q': np.minimum(beyond['min_q'], q - 0.2 * q.abs() - 10),
        'max_q': np.maximum(beyond['max_q'], q + 0.2 * q.abs() + 10)}))
    _check_converged(lf.run_ac(net))
    return net


def _create_training_crac(net: Network, contingency_count: int = 12, cnec_count: int = 30,
                          topological_action_count: int = 12) -> Dict:
    """
    A CRAC (JSON format) for the training grid, as used in capacity calculation and operational security
    processes: N-1 contingencies, flow CNECs on the most loaded branches (preventive, outage and curative),
    coupler opening topological actions near these branches, PST range actions and a redispatching action.
    The network must have run a load flow.
    """
    limits = net.get_operational_limits().reset_index()
    permanent = limits[(limits['name'] == 'permanent_limit') & (limits['side'] == 'ONE')] \
        .drop_duplicates('element_id').set_index('element_id')['value']
    branches = net.get_branches(attributes=['i1', 'voltage_level1_id'])
    lines = net.get_lines(attributes=[]).index
    candidates = branches.index.intersection(lines.union(net.get_2_windings_transformers(attributes=[]).index))
    loading = (branches.loc[candidates, 'i1'].abs() / permanent.reindex(candidates)).dropna() \
        .sort_values(ascending=False)
    monitored = list(loading.index[:cnec_count])
    contingencies = [b for b in loading.index if b in lines and b not in monitored][:contingency_count]

    instants = [{'id': 'preventive', 'kind': 'PREVENTIVE'}, {'id': 'outage', 'kind': 'OUTAGE'},
                {'id': 'curative', 'kind': 'CURATIVE'}]
    cnecs = []
    for b in monitored:
        threshold = float(permanent[b])
        cnecs.append({'id': f'{b} - preventive', 'name': b, 'networkElementId': b, 'operator': None,
                      'instant': 'preventive', 'optimized': True, 'monitored': False, 'reliabilityMargin': 0.0,
                      'thresholds': [{'unit': 'ampere', 'min': -threshold, 'max': threshold, 'side': 1}]})
        for co in contingencies:
            for instant, factor in (('outage', 1.2), ('curative', 1.0)):
                cnecs.append({'id': f'{b} - {co} - {instant}', 'name': b, 'networkElementId': b, 'operator': None,
                              'instant': instant, 'contingencyId': co, 'optimized': True, 'monitored': False,
                              'reliabilityMargin': 0.0,
                              'thresholds': [{'unit': 'ampere', 'min': -factor * threshold, 'max': factor * threshold,
                                              'side': 1}]})

    # topological actions: open the bus couplers of the voltage levels of the monitored branches
    switches = net.get_switches(attributes=['kind', 'open', 'voltage_level_id'])
    vls = set(branches.loc[monitored, 'voltage_level1_id'])
    couplers = switches[(switches['kind'] == 'BREAKER') & ~switches['open'] & switches['voltage_level_id'].isin(vls)]
    couplers = couplers.groupby('voltage_level_id').head(1).index[:topological_action_count]
    available = [{'instant': 'preventive'}, {'instant': 'curative'}]
    network_actions = [{'id': f'open {c}', 'name': f'open {c}', 'operator': None, 'onInstantUsageRules': available,
                        'switchActions': [{'networkElementId': c, 'actionType': 'open'}]} for c in couplers]

    psts = net.get_phase_tap_changers(attributes=['low_tap', 'high_tap', 'tap'])
    pst_range_actions = [{'id': f'pst {p}', 'name': f'pst {p}', 'operator': None, 'onInstantUsageRules': available,
                          'networkElementId': p,
                          'ranges': [{'min': int(row.low_tap), 'max': int(row.high_tap), 'rangeType': 'absolute'}]}
                         for p, row in psts.iterrows()]

    # redispatching on the largest generators (one injection per action: the setpoint must match the key)
    gens = net.get_generators(attributes=['target_p', 'max_p']).sort_values('max_p', ascending=False).head(4)
    injection_range_actions = [{'id': f'redispatch {g}', 'name': f'redispatch {g}', 'operator': None,
                                'onInstantUsageRules': [{'instant': 'preventive'}],
                                'networkElementIdsAndKeys': {g: 1.0},
                                'ranges': [{'min': float(row.target_p - 100), 'max': float(row.target_p + 100),
                                            'rangeType': 'absolute'}]}
                               for g, row in gens.iterrows()]

    return {'type': 'CRAC', 'version': '2.12', 'info': 'PGO training workload', 'id': 'pgo-training-crac',
            'name': 'pgo-training-crac', 'instants': instants, 'ra-usage-limits-per-instant': [],
            'contingencies': [{'id': co, 'networkElementsIds': [co]} for co in contingencies],
            'flowCnecs': cnecs, 'angleCnecs': [], 'voltageCnecs': [], 'pstRangeActions': pst_range_actions,
            'hvdcRangeActions': [], 'injectionRangeActions': injection_range_actions,
            'counterTradeRangeActions': [], 'networkActions': network_actions}


def _training_rao_parameters() -> Dict:
    """The bundled RAO parameters (search tree, DC sensitivities, CBC), without loop flows, with curative optimisation."""
    params = json.loads((RAO_DIR / 'rao_parameters.json').read_text())
    params.pop('loop-flow-parameters', None)
    search_tree = params['extensions']['open-rao-search-tree-parameters']
    search_tree.pop('loop-flow-parameters', None)
    search_tree['objective-function']['curative-min-obj-improvement'] = 0.0
    search_tree['topological-actions-optimization']['max-preventive-search-tree-depth'] = 2
    search_tree['topological-actions-optimization']['max-curative-search-tree-depth'] = 1
    return params


def prepare(ctx: Context) -> None:
    ctx.grids_dir.mkdir(parents=True, exist_ok=True)
    jar = _find_conformity_jar()
    print(f'RELICAP CGM read from {jar}', flush=True)
    realms = _extract_relicap_cgm(jar, ctx.grids_dir / RELICAP_CGM)
    net = _create_training_grid(ctx.grids_dir / RELICAP_CGM, realms)
    net.save(ctx.grids_dir / TRAINING_GRID, format='XIIDM')
    (ctx.grids_dir / TRAINING_CRAC).write_text(json.dumps(_create_training_crac(net)))
    (ctx.grids_dir / TRAINING_RAO_PARAMETERS).write_text(json.dumps(_training_rao_parameters()))


# ---------------------------------------------------------------------------------------------------------------
# parsing: grid files import and export, CGMES first
# ---------------------------------------------------------------------------------------------------------------
def _export_cgmes(net: Network, target: Path) -> Path:
    """Exports net as a zipped CGMES file set, as exchanged between TSOs."""
    tmp = target.parent / (target.stem + '_files')
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    # SV injections for the load flow slack mismatch are not imported back on node/breaker voltage levels
    net.save(tmp / 'grid', format='CGMES', parameters={'iidm.export.cgmes.export-sv-injections-for-slacks': 'false'})
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(tmp.iterdir()):
            zf.write(f, f.name)
    shutil.rmtree(tmp)
    return target


def parsing(ctx: Context) -> None:
    net = ctx.training_grid()
    out = ctx.work_dir / 'parsing'
    out.mkdir(parents=True, exist_ok=True)

    cgmes = _export_cgmes(net, out / 'training_grid_cgmes.zip')
    exported = {}
    for fmt, ext in (('XIIDM', 'xiidm'), ('BIIDM', 'biidm'), ('JIIDM', 'jiidm')):
        exported[fmt] = out / f'training_grid.{ext}'
        net.save(exported[fmt], format=fmt)

    for _ in range(2 * SCALE):
        # CGMES is the production exchange format: largest share of the parsing work. The CGM merges its IGMs
        # on import; the training grid's own export is a single model, with a solved state.
        pp.network.load(ctx.grids_dir / RELICAP_CGM)
        n = pp.network.load(cgmes)
        _check_converged(lf.run_ac(n))
        for case in CGMES_CASES:
            pp.network.load(DATA_DIR / case)
        buffers = [io.BytesIO((DATA_DIR / name).read_bytes()) for name in ('CGMES_Partial.zip', 'Boundary.zip')]
        pp.network.load_from_binary_buffers(buffers)

    for _ in range(SCALE):
        for path in exported.values():
            pp.network.load(path)
        # in-memory round trip, as used by services
        buffer = net.save_to_binary_buffer(format='XIIDM')
        pp.network.load_from_binary_buffer(buffer)
        pp.network.load_from_string('grid.xiidm', net.save_to_string(format='XIIDM'))
        # export after a load flow, the usual way results are handed over (from the IIDM grid: powsybl cannot
        # export again the tie lines of a CGMES export it imported)
        solved = pp.network.load(exported['XIIDM'])
        _check_converged(lf.run_ac(solved))
        _export_cgmes(solved, out / 'export_cgmes.zip')
        solved.save(out / 'export.xiidm', format='XIIDM')

    # bus/breaker formats, small share
    for uct in sorted(DATA_DIR.glob('*.uct')):
        pp.network.load(uct)
    ucte = pp.network.load(RAO_DIR / 'rao_network.uct')
    _check_converged(lf.run_ac(ucte))
    ucte.save(out / 'export.uct', format='UCTE')
    # MATPOWER and PSS/E, as used in research (IEEE 118 is left for benchmarks)
    for _ in range(SCALE):
        for create in (pp.network.create_ieee30, pp.network.create_ieee57, pp.network.create_ieee300):
            ieee = create()
            for fmt, ext in (('MATPOWER', 'mat'), ('PSS/E', 'raw')):
                ieee.save(out / f'ieee.{ext}', format=fmt)
                _check_converged(lf.run_ac(pp.network.load(out / f'ieee.{ext}')))


# ---------------------------------------------------------------------------------------------------------------
# inspection: dataframes, updates, variants, what-if load flows, diagrams
# ---------------------------------------------------------------------------------------------------------------
def _read_all_dataframes(net: Network, all_attributes: bool) -> None:
    getters = [net.get_substations, net.get_voltage_levels, net.get_buses, net.get_bus_breaker_view_buses,
               net.get_busbar_sections, net.get_switches, net.get_lines, net.get_2_windings_transformers,
               net.get_3_windings_transformers, net.get_generators, net.get_loads, net.get_shunt_compensators,
               net.get_static_var_compensators, net.get_batteries, net.get_hvdc_lines,
               net.get_vsc_converter_stations, net.get_lcc_converter_stations, net.get_ratio_tap_changers,
               net.get_phase_tap_changers, net.get_branches, net.get_injections, net.get_terminals,
               net.get_identifiables]
    for getter in getters:
        getter(all_attributes=all_attributes)
    net.get_operational_limits()
    net.get_ratio_tap_changer_steps()
    net.get_linear_shunt_compensator_sections()
    net.get_reactive_capability_curve_points()


def inspection(ctx: Context) -> None:
    net = ctx.training_grid()
    lf.run_ac(net)
    vls = net.get_voltage_levels().index
    gens = net.get_generators(attributes=['target_p', 'max_p'])
    loads = net.get_loads(attributes=['p0', 'q0'])
    couplers = net.get_switches(attributes=['kind', 'open'])
    couplers = couplers[(couplers['kind'] == 'BREAKER') & ~couplers['open']].index[:50]
    ratio_taps = net.get_ratio_tap_changers(attributes=['side', 'tap', 'high_tap'])
    ratio_taps = ratio_taps[ratio_taps['side'] == '']  # only those of 2 windings transformers can be updated
    phase_taps = net.get_phase_tap_changers(attributes=['tap', 'high_tap'])
    boundary_lines = net.get_boundary_lines(attributes=['p0', 'q0', 'paired'])
    boundary_lines = boundary_lines[~boundary_lines['paired']]  # the setpoints of tie line halves are not used

    for _ in range(40 * SCALE):
        _read_all_dataframes(net, all_attributes=False)
    for _ in range(8 * SCALE):
        _read_all_dataframes(net, all_attributes=True)
        net.get_extensions('position')
        net.get_extensions('busbarSectionPosition')
        for vl in vls[:60]:
            net.get_node_breaker_topology(vl)
        for vl in vls[:20]:
            net.get_bus_breaker_topology(vl)

    # what-if studies: change injections, transformer taps and topology in variants, run load flows, read results
    for i in range(20 * SCALE):
        variant = f'what_if_{i}'
        net.clone_variant('InitialState', variant)
        net.set_working_variant(variant)
        scale = 0.9 + 0.05 * (i % 5)
        net.update_generators(pd.DataFrame(index=gens.index, data={
            'target_p': np.minimum(gens['target_p'] * scale, gens['max_p'])}))
        net.update_loads(pd.DataFrame(index=loads.index, data={'p0': loads['p0'] * scale}))
        net.update_boundary_lines(boundary_lines[['p0', 'q0']] * scale)
        for taps, update in ((ratio_taps, net.update_ratio_tap_changers), (phase_taps, net.update_phase_tap_changers)):
            update(pd.DataFrame(index=taps.index, data={'tap': (taps['tap'] + i % 3).clip(upper=taps['high_tap'])}))
        opened = couplers[i % 10::10]
        net.update_switches(pd.DataFrame(index=opened, data={'open': True}))
        lf.run_ac(net, _ac_parameter_sets()[i % 3])
        net.get_buses()
        net.get_branches()
        net.get_generators()
        net.update_switches(pd.DataFrame(index=opened, data={'open': False}))
        net.set_working_variant('InitialState')
        net.remove_variant(variant)

    # diagrams, mostly single line diagrams of node/breaker voltage levels
    for vl in vls[:25 * SCALE]:
        net.get_single_line_diagram(vl)
    net.get_network_area_diagram(list(vls[:5]), depth=2)


# ---------------------------------------------------------------------------------------------------------------
# security: load flows and security analysis with operator strategies
# ---------------------------------------------------------------------------------------------------------------
def _n1_contingencies(net: Network) -> Dict[str, List[str]]:
    lines = list(net.get_lines().index)
    twts = list(net.get_2_windings_transformers().index)
    tie_lines = list(net.get_tie_lines().index)
    gens = net.get_generators(attributes=['max_p']).sort_values('max_p', ascending=False).index[:20]
    bbs = list(net.get_busbar_sections().index[::10])
    return {'branches': lines + twts + tie_lines, 'generators': list(gens), 'busbar_sections': bbs}


def _read_security_results(result: 'pp.security.SecurityAnalysisResult') -> None:
    """Reads all the results: violations and statuses, and the dense pre/post contingency results."""
    _ = result.pre_contingency_result, result.post_contingency_results, result.operator_strategy_results
    _ = result.limit_violations, result.branch_results, result.bus_results, result.three_windings_transformer_results


def security(ctx: Context) -> None:
    net = ctx.training_grid()
    for params in _ac_parameter_sets():
        _check_converged(lf.run_ac(net, params))
    lf.run_dc(net)

    contingencies = _n1_contingencies(net)
    branches = contingencies['branches']
    voltage_levels = list(net.get_voltage_levels(attributes=[]).index)
    # each run gets every other branch contingency, rotating over the list, and other load flow parameters
    parameter_sets = _ac_parameter_sets()
    for run in range(4 * SCALE + 1):
        sa = pp.security.create_analysis()
        run_branches = branches[run % 2::2]
        sa.add_single_element_contingencies(run_branches)
        sa.add_single_element_contingencies(contingencies['generators'])
        sa.add_single_element_contingencies(contingencies['busbar_sections'])
        # dense results: flows of all branches and voltages of all buses, before and after each contingency
        sa.add_monitored_elements(branch_ids=branches, voltage_level_ids=voltage_levels)

        # curative actions on the first contingencies: generator redispatch, coupler opening, tap change
        gens = contingencies['generators']
        sa.add_generator_active_power_action('redispatch_up', gens[0], True, 50.0)
        sa.add_generator_active_power_action('redispatch_down', gens[1], True, -50.0)
        coupler = net.get_switches(attributes=['kind', 'open'])
        coupler = coupler[(coupler['kind'] == 'BREAKER') & ~coupler['open']].index[0]
        sa.add_switch_action('open_coupler', coupler, True)
        rtc = net.get_ratio_tap_changers().index[0]
        sa.add_ratio_tap_changer_position_action('tap_up', rtc, True, 2)
        for i, contingency in enumerate(run_branches[run // 2:run // 2 + 20]):
            sa.add_operator_strategy(f'strategy_{i}', contingency, [['redispatch_up', 'redispatch_down'],
                                                                     ['open_coupler'], ['tap_up']][i % 3])

        _read_security_results(sa.run_ac(net, parameter_sets[run % len(parameter_sets)]))

    sa = pp.security.create_analysis()
    sa.add_single_element_contingencies(branches)
    sa.add_monitored_elements(branch_ids=branches)
    _read_security_results(sa.run_dc(net))


# ---------------------------------------------------------------------------------------------------------------
# sensitivity: PTDF-like DC sensitivities with contingencies, small AC sensitivity
# ---------------------------------------------------------------------------------------------------------------
def sensitivity(ctx: Context) -> None:
    net = ctx.training_grid()
    lf.run_ac(net)
    branches = list(net.get_lines().index) + list(net.get_2_windings_transformers().index)
    gens = list(net.get_generators().index)
    psts = list(net.get_phase_tap_changers().index)
    zones = [pp.sensitivity.create_country_zone(net, country) for country in
             net.get_substations()['country'].unique()]

    for run in range(8 * SCALE):
        dc = pp.sensitivity.create_dc_analysis()
        if len(zones) > 1:
            dc.set_zones(zones)
            dc.add_branch_flow_factor_matrix(branches, [z.id for z in zones], 'zones')
        dc.add_branch_flow_factor_matrix(branches, gens[:40] + psts, 'injections')
        dc.add_single_element_contingencies(branches[run::8 * SCALE][:60])
        result = dc.run(net)
        result.get_sensitivity_matrix('injections')
        result.get_reference_matrix('injections')

    for run in range(2 * SCALE):
        ac = pp.sensitivity.create_ac_analysis()
        ac.add_branch_flow_factor_matrix(branches[:200], gens[:20], 'ac_flows')
        ac.set_bus_voltage_factor_matrix(list(net.get_buses().index[:50]), gens[:10])
        ac.add_single_element_contingencies(branches[run * 10:(run + 1) * 10])
        result = ac.run(net)
        result.get_sensitivity_matrix('ac_flows')
        result.get_bus_voltages_sensitivity_matrix()

    # flow decomposition of the cross-border flows (needs countries, which the prepare step sets)
    for run in range(max(1, SCALE // 2)):
        fd = pp.flowdecomposition.create_decomposition()
        contingencies = branches[run::2 * SCALE][:10]
        fd.add_single_element_contingencies(contingencies)
        fd.add_monitored_elements(branches[:100], contingencies)
        fd.add_interconnections_as_monitored_elements()
        # without slack distribution: its DC load flow cannot distribute the RELICAP slack mismatch
        fd.run(net, load_flow_parameters=lf.Parameters(distributed_slack=False))


# ---------------------------------------------------------------------------------------------------------------
# rao: remedial action optimisation on the node/breaker training grid, and on the bundled (UCTE) cases
# ---------------------------------------------------------------------------------------------------------------
def _read_rao_results(result: 'pp.rao.RaoResult') -> None:
    result.get_flow_cnec_results()
    result.get_remedial_action_results()
    result.get_network_action_results()
    result.get_pst_range_action_results()
    result.get_cost_results()
    result.to_json()


def rao(ctx: Context) -> None:
    from pypowsybl.rao import Crac, Glsk, Parameters as RaoParameters  # pylint: disable=import-outside-toplevel
    crac_json = (ctx.grids_dir / TRAINING_CRAC).read_bytes()
    params_json = (ctx.grids_dir / TRAINING_RAO_PARAMETERS).read_bytes()
    for run in range(2 * SCALE):
        # a RAO run leaves variants behind: start from a fresh network each time
        network = ctx.training_grid()
        crac = Crac.from_buffer_source(network, io.BytesIO(crac_json), TRAINING_CRAC)
        crac.get_flow_cnecs()
        crac.get_network_actions()
        provider = 'SearchTreeRao' if run % 2 == 0 else 'FastRao'
        result = pp.rao.create_rao().run(crac, network, RaoParameters.from_buffer_source(io.BytesIO(params_json)),
                                         rao_provider=provider)
        _read_rao_results(result)

    # bundled cases: loop flows with a GLSK, curative actions, costly optimisation
    network = pp.network.load(RAO_DIR / 'rao_network.uct')
    crac = Crac.from_file_source(network, RAO_DIR / 'rao_crac.json')
    result = pp.rao.create_rao().run(crac, network, RaoParameters.from_file_source(RAO_DIR / 'rao_parameters.json'),
                                     loop_flow_glsk=Glsk.from_file_source(RAO_DIR / 'rao_glsk.xml'))
    _read_rao_results(result)
    network = pp.network.load(RAO_DIR / '12_node_network.uct')
    crac = Crac.from_file_source(network, RAO_DIR / 'N-1_case_crac_curative.json')
    _read_rao_results(pp.rao.create_rao().run(
        crac, network, RaoParameters.from_file_source(RAO_DIR / 'rao_parameters_with_curative.json')))
    network = pp.network.load(RAO_DIR / '2nodes.uct')
    crac = Crac.from_file_source(network, RAO_DIR / 'crac-simple-rd-mw.json')
    _read_rao_results(pp.rao.create_rao().run(
        crac, network, RaoParameters.from_file_source(RAO_DIR / 'rao-parameters-costly-mw.json')))


SCENARIOS: Dict[str, Callable[[Context], None]] = {
    'parsing': parsing,
    'inspection': inspection,
    'security': security,
    'sensitivity': sensitivity,
    'rao': rao,
}
