=======
Network
=======

.. module:: pypowsybl.network

The Network class is the representation of a power network in pypowsybl, it provides
methods to access and modify underlying network elements data.

.. autoclass:: Network

Network creation
----------------

Following methods may be used to create a new network instance:

.. autosummary::
   :toctree: api/
   :nosignatures:

   is_loadable
   load
   load_from_string
   load_from_binary_buffer
   load_from_binary_buffers
   create_empty
   create_ieee9
   create_ieee14
   create_ieee30
   create_ieee57
   create_ieee118
   create_ieee300
   create_eurostag_tutorial_example1_network
   create_eurostag_tutorial_example1_with_more_generators_network
   create_eurostag_tutorial_example1_with_power_limits_network
   create_eurostag_tutorial_example1_with_tie_lines_and_areas
   create_four_substations_node_breaker_network
   create_four_substations_node_breaker_network_with_extensions
   create_micro_grid_be_network
   create_micro_grid_nl_network
   create_metrix_tutorial_six_buses_network

   create_dc_detailed_lcc_bipole_ground_return_network
   create_dc_detailed_lcc_bipole_ground_return_negative_pole_outage_network
   create_dc_detailed_lcc_bipole_ground_return_with_dc_line_segments_network
   create_dc_detailed_lcc_bipole_metallic_return_network
   create_dc_detailed_vsc_symmetrical_monopole_network
   create_dc_detailed_vsc_asymmetrical_monopole_network
   create_dc_detailed_dc_switch_2_nodes


Network properties
------------------

.. autosummary::
   :toctree: api/
   :nosignatures:

   Network.id
   Network.name
   Network.source_format
   Network.case_date
   Network.forecast_distance
   Network.per_unit
   Network.nominal_apparent_power


Network elements access
-----------------------

All network elements are accessible as dataframes, using the following getters.

.. note::

   Once obtained, a dataframe has no more relation to the network it originated from.
   In particular, changing a dataframe will not change the underlying network.
   Also, in order to get up-to-date data, for example after a loadflow execution, you will
   need to call again the corresponding getter.

.. autosummary::
   :toctree: api/
   :nosignatures:

   Network.get_2_windings_transformers
   Network.get_3_windings_transformers
   Network.get_aliases
   Network.get_areas
   Network.get_areas_boundaries
   Network.get_areas_voltage_levels
   Network.get_batteries
   Network.get_branches
   Network.get_busbar_sections
   Network.get_buses
   Network.get_bus_breaker_view_buses
   Network.get_boundary_lines
   Network.get_dangling_lines
   Network.get_boundary_lines_generation
   Network.get_dangling_lines_generation
   Network.get_generators
   Network.get_hvdc_lines
   Network.get_identifiables
   Network.get_injections
   Network.get_lcc_converter_stations
   Network.get_lines
   Network.get_loads
   Network.get_linear_shunt_compensator_sections
   Network.get_non_linear_shunt_compensator_sections
   Network.get_loading_limits
   Network.get_operational_limits
   Network.get_voltage_angle_limits
   Network.get_phase_tap_changer_steps
   Network.get_phase_tap_changers
   Network.get_ratio_tap_changer_steps
   Network.get_ratio_tap_changers
   Network.get_reactive_capability_curve_points
   Network.get_droop_curve_segments
   Network.get_shunt_compensators
   Network.get_static_var_compensators
   Network.get_substations
   Network.get_overload_management_systems
   Network.get_overload_management_systems_trippings
   Network.get_switches
   Network.get_switch_flows
   Network.get_terminals
   Network.get_voltage_levels
   Network.get_vsc_converter_stations
   Network.get_tie_lines
   Network.get_grounds
   Network.get_sub_networks
   Network.get_sub_network
   Network.detach
   Network.get_dc_nodes
   Network.get_dc_lines
   Network.get_voltage_source_converters
   Network.get_dc_grounds
   Network.get_dc_switches
   Network.get_dc_buses

Bus/Breaker or Node/Breaker topology description of a given voltage level can be retrieved using the following getters:

.. autosummary::
   :toctree: api/
   :nosignatures:

   Network.get_bus_breaker_topology
   Network.get_node_breaker_topology

These getters return an object of the following classes:

.. autosummary::
   :nosignatures:

    BusBreakerTopology
    NodeBreakerTopology

.. include it in the toctree
.. toctree::
   :hidden:

   network/bus_breaker_topology
   network/node_breaker_topology

Network elements update
------------------------

Network elements can be modified using dataframes:

.. autosummary::
   :toctree: api/
   :nosignatures:

   Network.update_2_windings_transformers
   Network.update_3_windings_transformers
   Network.update_areas
   Network.update_batteries
   Network.update_branches
   Network.update_buses
   Network.update_busbar_sections
   Network.update_boundary_lines
   Network.update_dangling_lines
   Network.update_boundary_lines_generation
   Network.update_dangling_lines_generation
   Network.update_generators
   Network.update_grounds
   Network.update_hvdc_lines
   Network.update_injections
   Network.update_lcc_converter_stations
   Network.update_linear_shunt_compensator_sections
   Network.update_lines
   Network.update_loads
   Network.update_non_linear_shunt_compensator_sections
   Network.update_loading_limits
   Network.update_operational_limits
   Network.update_phase_tap_changers
   Network.update_phase_tap_changer_steps
   Network.update_ratio_tap_changers
   Network.update_ratio_tap_changer_steps
   Network.update_shunt_compensators
   Network.update_static_var_compensators
   Network.update_substations
   Network.update_overload_management_systems
   Network.update_overload_management_systems_trippings
   Network.update_switches
   Network.update_terminals
   Network.update_tie_lines
   Network.update_voltage_levels
   Network.update_vsc_converter_stations
   Network.update_dc_nodes
   Network.update_dc_lines
   Network.update_voltage_source_converters
   Network.update_dc_grounds
   Network.update_dc_switches
   Network.update_dc_buses
   Network.get_elements_properties
   Network.add_elements_properties
   Network.remove_elements_properties
   Network.add_aliases
   Network.remove_aliases
   Network.apply_solved_values
   Network.apply_solved_tap_position_and_section_count_values


Network elements creation and removal
-------------------------------------

Network elements can be created or removed using the following methods:

.. autosummary::
   :toctree: api/
   :nosignatures:

   Network.create_2_windings_transformers
   Network.create_3_windings_transformers
   Network.create_areas
   Network.create_areas_voltage_levels
   Network.create_areas_boundaries
   Network.create_batteries
   Network.create_busbar_sections
   Network.create_buses
   Network.create_curve_reactive_limits
   Network.create_droop_curve_segments
   Network.create_boundary_lines
   Network.create_dangling_lines
   Network.create_generators
   Network.create_grounds
   Network.create_hvdc_lines
   Network.create_internal_connections
   Network.create_lcc_converter_stations
   Network.create_lines
   Network.create_loads
   Network.create_minmax_reactive_limits
   Network.create_loading_limits
   Network.create_operational_limits
   Network.create_voltage_angle_limits
   Network.create_phase_tap_changers
   Network.create_ratio_tap_changers
   Network.create_overload_management_systems
   Network.create_shunt_compensators
   Network.create_static_var_compensators
   Network.create_substations
   Network.create_switches
   Network.create_voltage_levels
   Network.create_vsc_converter_stations
   Network.create_tie_lines
   Network.create_dc_nodes
   Network.create_dc_lines
   Network.create_voltage_source_converters
   Network.create_dc_grounds
   Network.create_dc_switches
   Network.remove_elements
   Network.remove_internal_connections


Network variants management
---------------------------

Network variants may be used to manage multiple states of the network efficiently.

.. autosummary::
   :toctree: api/
   :nosignatures:

   Network.get_working_variant_id
   Network.clone_variant
   Network.set_working_variant
   Network.remove_variant
   Network.get_variant_ids


Network event recording
-----------------------

A network event recorder records the creations, the removals and the changes of a network.

.. autosummary::
   :toctree: api/
   :nosignatures:

   Network.event_recorder
   NetworkEventRecorder
   NetworkEventRecorder.get_events
   NetworkEventRecorder.reset

The export of the recorded changes uses :meth:`Network.save`, :meth:`Network.save_to_string` and
:meth:`Network.save_to_binary_buffer` with a recorder.
The kind of export selects a partial SSH file or a difference model.
A difference model needs the argument ``supersedes``.

.. autosummary::
   :toctree: api/
   :nosignatures:

   CgmesChangeExportKind
   UnsupportedChangeBehavior

A receiver applies a difference model with :meth:`Network.update_from_file`, :meth:`Network.update_from_string`
or :meth:`Network.update_from_binary_buffer`.


Network elements extensions
---------------------------

.. autosummary::
   :toctree: api/
   :nosignatures:

   get_extensions_names
   get_extensions_information
   Network.get_extensions
   Network.create_extensions
   Network.update_extensions
   Network.remove_extensions


Miscellaneous network functions
-------------------------------

.. autosummary::
   :toctree: api/
   :nosignatures:

   Network.reduce
   Network.reduce_by_ids
   Network.reduce_by_voltage_range
   Network.reduce_by_ids_and_depths
   Network.merge
   Network.flatten
   Network.get_single_line_diagram
   Network.write_single_line_diagram_svg
   Network.get_matrix_multi_substation_single_line_diagram
   Network.write_matrix_multi_substation_single_line_diagram_svg
   Network.get_network_area_diagram
   Network.write_network_area_diagram_svg
   Network.write_network_area_diagram
   Network.get_network_area_diagram_displayed_voltage_levels
   Network.get_default_nad_profile
   Network.disconnect
   Network.connect
   Network.open_switch
   Network.close_switch
   Network.open_dc_switch
   Network.close_dc_switch
   Network.get_validation_level
   Network.validate
   Network.set_min_validation_level
   Network.get_outage_groups


I/O
---

.. autosummary::
   :toctree: api/
   :nosignatures:

   load
   load_from_string
   load_from_binary_buffer
   load_from_binary_buffers
   Network.update_from_file
   Network.update_from_string
   Network.update_from_binary_buffer
   Network.update_from_binary_buffers
   Network.dump
   Network.dump_to_string
   get_import_formats
   get_import_parameters
   get_import_post_processors
   get_export_formats
   get_export_parameters
   Network.save
   Network.save_to_string
   Network.save_to_binary_buffer


Advanced network modifications
------------------------------

.. autosummary::
   :toctree: api/
   :nosignatures:

   create_2_windings_transformer_bays
   create_line_bays
   create_load_bay
   create_battery_bay
   create_boundary_line_bay
   create_dangling_line_bay
   create_generator_bay
   create_shunt_compensator_bay
   create_static_var_compensator_bay
   create_lcc_converter_station_bay
   create_vsc_converter_station_bay
   create_line_on_line
   revert_create_line_on_line
   connect_voltage_level_on_line
   revert_connect_voltage_level_on_line
   replace_tee_point_by_voltage_level_on_line
   revert_connect_voltage_level_on_line
   create_voltage_level_topology
   create_coupling_device


Utility functions
-----------------

.. autosummary::
   :toctree: api/
   :nosignatures:

    get_connectables_order_positions
    get_unused_order_positions_before
    get_unused_order_positions_after


Scalable network modifications
------------------------------
.. module:: pypowsybl.network.scalable

These network modifications can be created to apply active power change across one or multiple injections

.. autosummary::
   :toctree: api/
   :nosignatures:

   Scalable.scale
   InjectionScalable
   StackScalable
   StackScalable.from_injections
   StackScalable.from_scalables
   ProportionalScalable
   ProportionalScalable.from_injections_and_percentages
   ProportionalScalable.from_scalables_and_percentages
   ProportionalScalable.from_injections_and_distribution_mode
   UpDownScalable
   UpDownScalable.from_injections
   UpDownScalable.from_scalables

The ``scale`` method is parametrized by a ScalingParameters object :

.. autosummary::
   :toctree: api/
   :nosignatures:

   ScalingParameters
