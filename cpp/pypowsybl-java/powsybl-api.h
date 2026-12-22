/**
 * Copyright (c) 2021-2022, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */

typedef struct exception_handler_struct {
    char* message;
} exception_handler;

/**
 * Weakly typed array of data.
 */
typedef struct array_struct {
    void* ptr;
    int length;
} array;

typedef struct string_map_struct {
    int length;
    char** keys;
    char** values;
} string_map;

typedef struct string_array_map_struct {
    int length;
    char** keys;
    array* values;
} string_array_map;

typedef struct network_metadata_struct {
    char* id;
    char* name;
    double case_date; //seconds since epoch
    char* source_format;
    int forecast_distance;
} network_metadata;

typedef struct slack_bus_result_struct {
    char* id;
    double active_power_mismatch;
} slack_bus_result;

typedef struct loadflow_component_result_struct {
    int connected_component_num;
    int synchronous_component_num;
    int status;
    char* status_text;
    int iteration_count;
    char* reference_bus_id;
    array slack_bus_results;
    double distributed_active_power;
} loadflow_component_result;

typedef struct provider_parameters_struct {
    char** provider_parameters_keys;
    int provider_parameters_keys_count;
    char** provider_parameters_values;
    int provider_parameters_values_count;
} provider_parameters;

typedef struct loadflow_parameters_struct {
    struct provider_parameters_struct provider_parameters;
    int voltage_init_mode;
    unsigned char transformer_voltage_control_on;
    unsigned char use_reactive_limits;
    unsigned char phase_shifter_regulation_on;
    unsigned char twt_split_shunt_admittance;
    unsigned char shunt_compensator_voltage_control_on;
    unsigned char read_slack_bus;
    unsigned char write_slack_bus;
    unsigned char distributed_slack;
    int balance_type;
    unsigned char dc_use_transformer_ratio;
    char** countries_to_balance;
    int countries_to_balance_count;
    int component_mode;
    unsigned char hvdc_ac_emulation;
    double dc_power_factor;
    unsigned char dc;
} loadflow_parameters;

typedef struct loadflow_validation_parameters_struct {
    double threshold;
    double epsilon_x;
    unsigned char verbose;
    char* loadflow_name;
    struct loadflow_parameters_struct loadflow_parameters;
    unsigned char apply_reactance_correction;
    unsigned char ok_missing_values;
    unsigned char no_requirement_if_reactive_bound_inversion;
    unsigned char compare_results;
    unsigned char check_main_component_only;
    unsigned char no_requirement_if_setpoint_outside_power_bounds;
} loadflow_validation_parameters;

typedef struct security_analysis_parameters_struct {
    struct provider_parameters_struct provider_parameters;
    struct loadflow_parameters_struct loadflow_parameters;
    double flow_proportional_threshold;
    double low_voltage_proportional_threshold;
    double low_voltage_absolute_threshold;
    double high_voltage_proportional_threshold;
    double high_voltage_absolute_threshold;
    double monitored_element_power_modification_threshold;
    double monitored_element_voltage_modification_absolute_threshold;
    double monitored_element_voltage_modification_proportional_threshold;
} security_analysis_parameters;

typedef struct sensitivity_analysis_parameters_struct {
    double flow_flow_sensitivity_value_threshold;
    double voltage_voltage_sensitivity_value_threshold;
    double flow_voltage_sensitivity_value_threshold;
    double angle_flow_sensitivity_value_threshold;
    struct provider_parameters_struct provider_parameters;
    struct loadflow_parameters_struct loadflow_parameters;
} sensitivity_analysis_parameters;

typedef struct dynamic_simulation_parameters_struct {
    struct provider_parameters_struct provider_parameters;
    double start_time;
    double stop_time;
} dynamic_simulation_parameters;

typedef struct limit_violation_struct {
    char* subject_id;
    char* subject_name;
    int limit_type;
    double limit;
    char* limit_name;
    int acceptable_duration;
    double limit_reduction;
    double value;
    int side;
} limit_violation;

typedef struct post_contingency_result_struct {
    char* contingency_id;
    int status;
    array limit_violations;
    array disconnected_elements;
} post_contingency_result;

typedef struct pre_contingency_result_struct {
    int status;
    array limit_violations;
} pre_contingency_result;

typedef struct operator_strategy_result_struct {
    char* operator_strategy_id;
    int status;
    array limit_violations;
} operator_strategy_result;

typedef enum {
    BUS = 0,
    BUS_FROM_BUS_BREAKER_VIEW,
    LINE,
    TWO_WINDINGS_TRANSFORMER,
    THREE_WINDINGS_TRANSFORMER,
    GENERATOR,
    LOAD,
    GROUND,
    BATTERY,
    SHUNT_COMPENSATOR,
    NON_LINEAR_SHUNT_COMPENSATOR_SECTION,
    LINEAR_SHUNT_COMPENSATOR_SECTION,
    BOUNDARY_LINE,
    BOUNDARY_LINE_GENERATION,
    TIE_LINE,
    LCC_CONVERTER_STATION,
    VSC_CONVERTER_STATION,
    STATIC_VAR_COMPENSATOR,
    SWITCH,
    VOLTAGE_LEVEL,
    SUBSTATION,
    BUSBAR_SECTION,
    HVDC_LINE,
    RATIO_TAP_CHANGER_STEP,
    PHASE_TAP_CHANGER_STEP,
    RATIO_TAP_CHANGER,
    PHASE_TAP_CHANGER,
    REACTIVE_CAPABILITY_CURVE_POINT,
    LOADING_LIMITS,
    VOLTAGE_ANGLE_LIMITS,
    SELECTED_LOADING_LIMITS,
    MINMAX_REACTIVE_LIMITS,
    ALIAS,
    IDENTIFIABLE,
    INJECTION,
    BRANCH,
    TERMINAL,
    SUB_NETWORK,
    AREA,
    AREA_VOLTAGE_LEVELS,
    AREA_BOUNDARIES,
    INTERNAL_CONNECTION,
    PROPERTIES,
    DC_LINE,
    DC_NODE,
    VOLTAGE_SOURCE_CONVERTER,
    DC_GROUND,
    DC_SWITCH,
    DC_BUS,
    OVERLOAD_MANAGEMENT_SYSTEM,
    OVERLOAD_MANAGEMENT_SYSTEM_TRIPPING,
    DROOP_CURVE_SEGMENT
} element_type;

typedef enum {
    FLOWS = 0,
    GENERATORS,
    BUSES,
    SVCS,
    SHUNTS,
    TWTS,
    TWTS3W,
} validation_type;

typedef enum {
    ACTIVE_POWER = 0,
    APPARENT_POWER,
    CURRENT,
    LOW_VOLTAGE,
    HIGH_VOLTAGE,
    LOW_SHORT_CIRCUIT_CURRENT,
    HIGH_SHORT_CIRCUIT_CURRENT,
    OTHER,
} violation_type;

typedef enum {
    TRUE_CONDITION = 0,
    ALL_VIOLATION_CONDITION,
    ANY_VIOLATION_CONDITION,
    AT_LEAST_ONE_VIOLATION_CONDITION,
} condition_type;

typedef enum {
    EQUIPMENT = 0,
    STEADY_STATE_HYPOTHESIS,
} validation_level_type;

typedef enum {
    ALL = 0,
    NONE,
    SPECIFIC,
    ONLY_CONTINGENCIES,
} contingency_context_type;

typedef enum {
    BRANCH_ACTIVE_POWER_1=0,
    BRANCH_CURRENT_1,
    BRANCH_REACTIVE_POWER_1,
    BRANCH_ACTIVE_POWER_2,
    BRANCH_CURRENT_2,
    BRANCH_REACTIVE_POWER_2,
    BRANCH_ACTIVE_POWER_3,
    BRANCH_CURRENT_3,
    BRANCH_REACTIVE_POWER_3,
    BUS_REACTIVE_POWER,
    BUS_VOLTAGE,
} sensitivity_function_type;

typedef enum {
    AUTO_DETECT=0,
    INJECTION_ACTIVE_POWER,
    INJECTION_REACTIVE_POWER,
    TRANSFORMER_PHASE,
    BUS_TARGET_VOLTAGE,
    HVDC_LINE_ACTIVE_POWER,
    TRANSFORMER_PHASE_1,
    TRANSFORMER_PHASE_2,
    TRANSFORMER_PHASE_3,
    SHUNT_COMPENSATOR_SUSCEPTANCE,
    BRANCH_RESISTANCE,
    BRANCH_REACTANCE,
    BRANCH_ADMITTANCE,
    SVC_PILOT_POINT_TARGET_VOLTAGE,
} sensitivity_variable_type;

typedef enum {
    VOLTAGE_LEVEL_TOPOLOGY_CREATION = 0,
    CREATE_COUPLING_DEVICE,
    CREATE_FEEDER_BAY,
    CREATE_LINE_FEEDER,
    CREATE_TWO_WINDINGS_TRANSFORMER_FEEDER,
    CREATE_LINE_ON_LINE,
    REVERT_CREATE_LINE_ON_LINE,
    CONNECT_VOLTAGE_LEVEL_ON_LINE,
    REVERT_CONNECT_VOLTAGE_LEVEL_ON_LINE,
    REPLACE_TEE_POINT_BY_VOLTAGE_LEVEL_ON_LINE,
} network_modification_type;

typedef enum {
    REMOVE_FEEDER = 0,
    REMOVE_VOLTAGE_LEVEL,
    REMOVE_HVDC_LINE,
} remove_modification_type;

typedef struct matrix_struct {
    int row_count;
    int column_count;
    double* values;
} matrix;

typedef struct series_struct {
    char* name;
    unsigned char index;
    int type;
    array data;
    int* mask;
    array dictionary; // distinct values of a dictionary-encoded string series (data holds the codes), unused otherwise
} series;

/**
 * A dataframe: simply an array of series.
 */
typedef struct dataframe_struct {
    struct series_struct* series;
    int series_count;
} dataframe;

/**
 * An array of dataframes.
 */
typedef struct {
    dataframe* dataframes;
    int dataframes_count;
} dataframe_array;

/**
 * Metadata about one attribute.
 */
typedef struct series_metadata_struct {
    char* name;
    int type;
    unsigned char  is_index;
    unsigned char  is_modifiable;
    unsigned char  is_default;
    unsigned char  is_deprecated;
} series_metadata;

/**
 * Metadata for one dataframe : simply a list of attributes metadata.
 */
typedef struct {
    series_metadata* attributes_metadata;
    int attributes_count;
} dataframe_metadata;

/**
 * Metadata for a list of dataframes.
 */
typedef struct {
    dataframe_metadata* dataframes_metadata;
    int dataframes_count;
} dataframes_metadata;

typedef struct zone_struct {
    char* id;
    char** injections_ids;
    double* injections_shift_keys;
    int length;
} zone;

typedef enum {
    ALL_ATTRIBUTES = 0,
    DEFAULT_ATTRIBUTES,
    SELECTION_ATTRIBUTES
} filter_attributes_type;

typedef struct flow_decomposition_parameters_struct {
    unsigned char enable_losses_compensation;
    double losses_compensation_epsilon;
    double sensitivity_epsilon;
    int rescale_mode;
    unsigned char dc_fallback_enabled_after_ac_divergence;
    int sensitivity_variable_batch_size;
} flow_decomposition_parameters;

typedef struct sld_parameters_struct {
    unsigned char use_name;
    unsigned char center_name;
    unsigned char diagonal_label;
    unsigned char nodes_infos;
    unsigned char tooltip_enabled;
    unsigned char topological_coloring;
    char* component_library;
    unsigned char display_current_feeder_info;
    char* active_power_unit;
    char* reactive_power_unit;
    char* current_unit;
    int three_windings_transformer_feeder_info_mode;
} sld_parameters;

typedef struct nad_parameters_struct {
    unsigned char edge_info_along_edge;
    unsigned char id_displayed;
    int power_value_precision;
    int current_value_precision;
    int angle_value_precision;
    int voltage_value_precision;
    unsigned char substation_description_displayed;
    unsigned char bus_legend;
    int layout_type;
    int scaling_factor;
    double radius_factor;
    unsigned char voltage_level_details;
    unsigned char injections_added;
    int info_side_external;
    int info_middle_side1;
    int info_middle_side2;
    int info_side_internal;
    double scale_factor;
    double timeout_seconds;
    unsigned char edge_info_included;
    unsigned char voltage_level_legends_included;
} nad_parameters;

typedef enum {
    CURVE = 0,
    FINAL_STATE,
} OutputVariableType;

typedef enum {
    DYNAMIC_SIMULATION_SUCCESS = 0,
    DYNAMIC_SIMULATION_FAILURE,
} DynamicSimulationStatus;

typedef enum {
    UNDEFINED = -1,
    ONE,
    TWO,
    THREE,
} ThreeSide;

typedef struct shortcircuit_analysis_parameters_struct {
    struct provider_parameters_struct provider_parameters;
    unsigned char with_voltage_result;
    unsigned char with_feeder_result;
    unsigned char with_limit_violations;
    int study_type;
    unsigned char with_fortescue_result;
    double min_voltage_drop_proportional_threshold;
    int initial_voltage_profile_mode;
} shortcircuit_analysis_parameters;

typedef struct state_estimation_parameters_struct {
    struct provider_parameters_struct provider_parameters;
    int voltage_init_mode;
    int zero_injection_mode;
    int bus_injection_policy;
    int duplicate_measurement_policy;
    int unobservable_policy;
    int component_mode;
    double relative_standard_deviation_floor;
    double residual_threshold;
    unsigned char write_results_to_network;
} state_estimation_parameters;

typedef enum {
    OK = 0,
    NOT_OK,
} VoltageInitializerStatus;

typedef enum {
    LOG_AMPL_DEBUG = 0,
    LOG_AMPL_INFO,
    LOG_AMPL_WARNING,
    LOG_AMPL_ERROR,
} VoltageInitializerLogLevelAmpl;

typedef enum {
    NOTHING = 0,
    ONLY_RESULTS,
    EVERYTHING,
} VoltageInitializerLogLevelSolver;

typedef enum {
    CONFIGURED = 0,
    NO_GENERATION,
    ALL_BUSES,
} VoltageInitializerReactiveSlackBusesMode;

typedef enum {
    DEFAULT = 0,
    FAILURE,
    PARTIAL_FAILURE,
} RaoComputationStatus;

typedef enum {
    VOLTAGE_LEVEL_NAME = 0,
    LOAD_NAME,
    GENERATOR_NAME,
    SHUNT_NAME,
    BRANCH_NAME,
} Grid2opStringValueType;

typedef enum {
    LOAD_VOLTAGE_LEVEL_NUM = 0,
    GENERATOR_VOLTAGE_LEVEL_NUM,
    SHUNT_VOLTAGE_LEVEL_NUM,
    BRANCH_VOLTAGE_LEVEL_NUM_1,
    BRANCH_VOLTAGE_LEVEL_NUM_2,
    SHUNT_LOCAL_BUS,
    TOPO_VECT,
} Grid2opIntegerValueType;

typedef enum {
    LOAD_P = 0,
    LOAD_Q,
    LOAD_V,
    LOAD_ANGLE,
    GENERATOR_P,
    GENERATOR_Q,
    GENERATOR_V,
    GENERATOR_ANGLE,
    SHUNT_P,
    SHUNT_Q,
    SHUNT_V,
    SHUNT_ANGLE,
    BRANCH_P1,
    BRANCH_P2,
    BRANCH_Q1,
    BRANCH_Q2,
    BRANCH_V1,
    BRANCH_V2,
    BRANCH_ANGLE1,
    BRANCH_ANGLE2,
    BRANCH_I1,
    BRANCH_I2,
    BRANCH_PERMANENT_LIMIT_A,
} Grid2opDoubleValueType;

typedef enum {
    UPDATE_LOAD_P = 0,
    UPDATE_LOAD_Q,
    UPDATE_GENERATOR_P,
    UPDATE_GENERATOR_V,
} Grid2opUpdateDoubleValueType;


typedef enum {
    UPDATE_LOAD_BUS = 0,
    UPDATE_GENERATOR_BUS,
    UPDATE_SHUNT_BUS,
    UPDATE_BRANCH_BUS1,
    UPDATE_BRANCH_BUS2,
} Grid2opUpdateIntegerValueType;

typedef struct rao_parameters_struct {
  struct provider_parameters_struct provider_parameters;
  int objective_function_type; // Objective function parameters
  unsigned char enforce_curative_security;
  double curative_min_obj_improvement;

  // range action solver
  int solver;
  double relative_mip_gap;
  char* solver_specific_parameters;

  double pst_ra_min_impact_threshold;
  double hvdc_ra_min_impact_threshold;
  double injection_ra_min_impact_threshold;
  int max_mip_iterations; // range action optimization parameters
  double pst_sensitivity_threshold;
  double hvdc_sensitivity_threshold;
  double injection_ra_sensitivity_threshold;
  int pst_model;
  int ra_range_shrinking;

  int max_preventive_search_tree_depth; // topo optimization parameters
  int max_curative_search_tree_depth;
  double relative_min_impact_threshold;
  double absolute_min_impact_threshold;
  array predefined_combinations;
  unsigned char skip_actions_far_from_most_limiting_element;
  int max_number_of_boundaries_for_skipping_actions;

  int available_cpus; // Multithreading parameters

  int execution_condition;  // Second preventive rao parameters
  unsigned char hint_from_first_preventive_rao;

  unsigned char do_not_optimize_curative_cnecs_for_tsos_without_cras; // Not optimized cnec parameters

  char* load_flow_provider;  // Load flow and sensitivity parameters
  char* sensitivity_provider;
  struct sensitivity_analysis_parameters_struct* sensitivity_parameters;
  double sensitivity_failure_overcost;
  unsigned char fast_rao_ext;
  int number_of_cnecs_to_add;
  unsigned char add_unsecure_cnecs;
  double margin_limit;

  unsigned char search_tree_parameters;
} rao_parameters;

typedef struct scaling_parameters_struct {
    int scaling_convention;
    unsigned char constant_power_factor;
    unsigned char reconnect;
    unsigned char allows_generator_out_of_active_power_limits;
    int priority;
    int scaling_type;
    char** ignored_injection_ids;
    int ignored_injection_ids_count;
} scaling_parameters;

typedef enum {
    DELTA_P = 0,
    TARGET_P,
} scaling_type;

typedef enum {
    RESPECT_OF_VOLUME_ASKED = 0,
    RESPECT_OF_DISTRIBUTION,
    ONESHOT,
} priority;

typedef enum {
    GENERATOR_SCALING_CONVENTION = 0,
    LOAD_SCALING_CONVENTION,
} scaling_convention;

typedef enum {
    PROPORTIONAL_TO_TARGETP = 0,
    PROPORTIONAL_TO_PMAX,
    PROPORTIONAL_TO_DIFF_PMAX_TARGETP,
    PROPORTIONAL_TO_DIFF_TARGETP_PMIN,
    PROPORTIONAL_TO_P0,
    UNIFORM_DISTRIBUTION,
} distribution_mode;
