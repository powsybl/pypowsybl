# Copyright (c) 2023, RTE (http://www.rte-france.com)
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
#
from pypowsybl._pypowsybl import ValidationLevel
from pypowsybl._pypowsybl import ElementType
from .impl.network import (
    Network,
)
from .impl.network_event_recorder import NetworkEventRecorder, CgmesChangeExportKind, UnsupportedChangeBehavior

from .impl.svg import Svg
from .impl.bus_breaker_topology import BusBreakerTopology
from .impl.node_breaker_topology import NodeBreakerTopology
from .impl.sld_parameters import SldParameters, ThreeWindingsTransformerFeederInfoMode
from .impl.nad_parameters import NadLayoutType, EdgeInfoType
from .impl.nad_parameters import NadParameters
from .impl.edge_info_parameters import EdgeInfoParameters
from .impl.nad_profile import NadProfile
from .impl.sld_profile import SldProfile
from .impl.layout_parameters import LayoutParameters
from .impl.network_creation_util import (
    create_empty,
    create_ieee9,
    create_ieee14,
    create_ieee30,
    create_ieee57,
    create_ieee118,
    create_ieee300,
    create_eurostag_tutorial_example1_network,
    create_eurostag_tutorial_example1_with_more_generators_network,
    create_eurostag_tutorial_example1_with_power_limits_network,
    create_eurostag_tutorial_example1_with_tie_lines_and_areas,
    create_four_substations_node_breaker_network_with_extensions,
    create_four_substations_node_breaker_network,
    create_micro_grid_be_network,
    create_micro_grid_nl_network,
    create_metrix_tutorial_six_buses_network,
    is_loadable,
    load,
    load_from_string,
    load_from_binary_buffer,
    load_from_binary_buffers,
    _create_network,
    create_dc_detailed_lcc_bipole_ground_return_network,
    create_dc_detailed_lcc_bipole_ground_return_negative_pole_outage_network,
    create_dc_detailed_lcc_bipole_ground_return_with_dc_line_segments_network,
    create_dc_detailed_lcc_bipole_metallic_return_network,
    create_dc_detailed_vsc_symmetrical_monopole_network,
    create_dc_detailed_vsc_asymmetrical_monopole_network,
    create_dc_detailed_dc_switch_2_nodes,
    create_ac_dc_monopolar_network,
    create_ac_dc_bipolar_network,
    create_ac_dc_bipolar_network_with_metallic_return
)
from .impl.util import (
    get_extensions_names,
    get_single_line_diagram_component_library_names,
    get_import_formats,
    get_import_supported_extensions,
    get_export_formats,
    get_import_post_processors,
    get_import_parameters,
    get_export_parameters,
    get_extensions_information
)
from .impl.network_element_modification_util import (
    create_line_on_line,
    revert_create_line_on_line,
    connect_voltage_level_on_line,
    revert_connect_voltage_level_on_line,
    create_load_bay,
    create_battery_bay,
    create_generator_bay,
    create_boundary_line_bay,
    create_dangling_line_bay,
    create_shunt_compensator_bay,
    create_static_var_compensator_bay,
    create_lcc_converter_station_bay,
    create_vsc_converter_station_bay,
    replace_tee_point_by_voltage_level_on_line,
    create_voltage_level_topology,
    create_coupling_device,
    get_unused_order_positions_after,
    remove_voltage_levels,
    remove_hvdc_lines,
    get_connectables_order_positions,
    get_unused_order_positions_before,
    create_line_bays,
    create_2_windings_transformer_bays,
    remove_feeder_bays,
    replace_3_windings_transformers_with_3_2_windings_transformers,
    replace_3_2_windings_transformers_with_3_windings_transformers
)
from .impl.pandapower_converter import convert_from_pandapower
from .scalable import *
