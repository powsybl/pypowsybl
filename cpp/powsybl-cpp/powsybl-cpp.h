/**
 * Copyright (c) 2020-2022, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
#ifndef PYPOWSYBL_H
#define PYPOWSYBL_H

#include <string>
#include <vector>
#include <map>
#include <unordered_map>
#include <memory>
#include <stdexcept>
#include <functional>
#include <mutex>
#include <utility>
#include "powsybl-api.h"
#include "pypowsybl-java.h"

namespace pypowsybl {

std::string toString(char* cstring);

class GraalVmGuard {
public:
    GraalVmGuard();

    ~GraalVmGuard() noexcept(false);

    graal_isolatethread_t * thread() const {
        return thread_;
    }

private:
    bool shouldDetach = false;
    graal_isolatethread_t* thread_ = nullptr;
};

class PyPowsyblError : public std::runtime_error {
public:
    PyPowsyblError(const char* msg)
        : runtime_error(msg) {
    }

    PyPowsyblError(const std::string&  msg)
        : runtime_error(msg) {
    }
};

class PowsyblCaller {

public:

static PowsyblCaller* get();

template<typename F, typename... ARGS>
void callJava(F f, ARGS... args) {
    GraalVmGuard guard;
    exception_handler exc;

    beginCall_(&guard, &exc);
    f(guard.thread(), args..., &exc);
    if (exc.message) {
        throw PyPowsyblError(toString(exc.message));
    }
    endCall_();
}

template<typename T, typename F, typename... ARGS>
T callJava(F f, ARGS... args) {
    GraalVmGuard guard;
    exception_handler exc;

    beginCall_(&guard, &exc);
    auto r = f(guard.thread(), args..., &exc);
    if (exc.message) {
        throw PyPowsyblError(toString(exc.message));
    }
    endCall_();
    return r;
}

void setPreprocessingJavaCall(std::function <void(GraalVmGuard* guard, exception_handler* exc)> func);
void setPostProcessingJavaCall(std::function<void()> func);

private:

static PowsyblCaller* singleton_;
static std::mutex initMutex_;
std::function <void(GraalVmGuard* guard, exception_handler* exc)> beginCall_;
std::function <void()> endCall_;

};

template<typename T>
class ToPtr {
public:
    ~ToPtr() {
        delete[] ptr_;
    }

    T* get() const {
        return ptr_;
    }

protected:
    explicit ToPtr(size_t size)
            : ptr_(new T[size])
    {}

    T* ptr_;
};

class ToCharPtrPtr : public ToPtr<char*> {
public:
    explicit ToCharPtrPtr(const std::vector<std::string>& strings)
            : ToPtr<char*>(strings.size())
    {
        for (int i = 0; i < strings.size(); i++) {
            ptr_[i] = (char*) strings[i].data();
        }
    }
};

class ToIntPtr : public ToPtr<int> {
public:
    explicit ToIntPtr(const std::vector<int>& ints)
            : ToPtr<int>(ints.size())
    {
        for (int i = 0; i < ints.size(); i++) {
            ptr_[i] = ints[i];
        }
    }
};

class ToDoublePtr : public ToPtr<double> {
public:
    explicit ToDoublePtr(const std::vector<double>& doubles)
            : ToPtr<double>(doubles.size())
    {
        for (int i = 0; i < doubles.size(); i++) {
            ptr_[i] = doubles[i];
        }
    }
};

/**
 * Wraps a void* corresponding to a graalvm ObjectHandle
 * in order to handle its destruction.
 */
class JavaHandle {
public:
    //Implicit constructor from void* returned by graalvm
    JavaHandle(void* handle);
    ~JavaHandle() {}

    //Implicit conversion to void* for use as input to graalvm
    operator void*() {
        return handle_.get();
    }

private:
    //Object handle destruction will be called when no more reference
    std::shared_ptr<void> handle_;
};


template<typename T>
class Array {
public:
    explicit Array(array* delegate)
        : delegate_(delegate) {
    }

    int length() const { return delegate_->length; }

    T* begin() const { return (T*) delegate_->ptr; }

    T* end() const { return (T*) delegate_->ptr + delegate_->length; }

    ~Array();

private:
    array* delegate_;
};

typedef Array<slack_bus_result> SlackBusResultArray;
typedef Array<loadflow_component_result> LoadFlowComponentResultArray;
typedef Array<post_contingency_result> PostContingencyResultArray;
typedef Array<operator_strategy_result> OperatorStrategyResultArray;
typedef Array<limit_violation> LimitViolationArray;
typedef Array<series> SeriesArray;

std::vector<void*> objectHandleVectorToPtrs(std::vector<JavaHandle>& handles);

template<typename T>
std::vector<T> toVector(array* arrayPtr) {
    std::vector<T> values;
    values.reserve(arrayPtr->length);
    for (int i = 0; i < arrayPtr->length; i++) {
        T value = *((T*) arrayPtr->ptr + i);
        values.push_back(value);
    }
    return values;
}

template<>
std::vector<std::string> toVector(array* arrayPtr);
/**
 * Creates a map from the structure and ***FREE*** the memory of the pointer !
*/
std::map<std::string, std::string> convertMapStructToStdMap(string_map* map);

enum class LoadFlowComponentStatus {
    CONVERGED = 0,
    MAX_ITERATION_REACHED,
    FAILED,
    NO_CALCULATION,
};

enum class PostContingencyComputationStatus {
    CONVERGED = 0,
    MAX_ITERATION_REACHED,
    SOLVER_FAILED,
    FAILED,
    NO_IMPACT
};

enum LimitType {
    ACTIVE_POWER = 0,
    APPARENT_POWER,
    CURRENT,
    LOW_VOLTAGE,
    HIGH_VOLTAGE,
    LOW_VOLTAGE_ANGLE,
    HIGH_VOLTAGE_ANGLE,
    LOW_SHORT_CIRCUIT_CURRENT,
    HIGH_SHORT_CIRCUIT_CURRENT,
    OTHER
};

enum VoltageInitMode {
    UNIFORM_VALUES = 0,
    PREVIOUS_VALUES,
    DC_VALUES,
};

enum BalanceType {
    PROPORTIONAL_TO_GENERATION_P = 0,
    PROPORTIONAL_TO_GENERATION_P_MAX,
    PROPORTIONAL_TO_GENERATION_REMAINING_MARGIN,
    PROPORTIONAL_TO_GENERATION_PARTICIPATION_FACTOR,
    PROPORTIONAL_TO_LOAD,
    PROPORTIONAL_TO_CONFORM_LOAD,
};

enum ComponentMode {
    MAIN_CONNECTED = 0,
    ALL_CONNECTED,
    MAIN_SYNCHRONOUS,
};

enum ConnectedComponentMode {
    MAIN = 0,
    ALL,
};

enum DefaultXnecProvider {
    GT_5_PERC_ZONE_TO_ZONE_PTDF = 0,
    ALL_BRANCHES,
    INTERCONNECTIONS,
};

enum OutputWriter {
    CSV = 0,
    CSV_MULTILINE,
};

enum XnecSelectionStrategy {
    ONLY_INTERCONNECTIONS = 0,
    INTERCONNECTION_OR_ZONE_TO_ZONE_PTDF_GT_5PC,
};

class SeriesMetadata {
public:
    SeriesMetadata(const std::string& name, int type, bool isIndex, bool isModifiable, bool isDefault, bool isDeprecated):
        name_(name),
        type_(type),
        isIndex_(isIndex),
        isModifiable_(isModifiable),
        isDefault_(isDefault),
        isDeprecated_(isDeprecated) {
    }

    SeriesMetadata(const std::string& name, int type, bool isIndex, bool isModifiable, bool isDefault):
        SeriesMetadata(name, type, isIndex, isModifiable, isDefault, false) {
    }

    const std::string& name() const { return name_; }
    int type() const { return type_; }
    bool isIndex() const { return isIndex_; }
    bool isModifiable() const { return isModifiable_; }
    bool isDefault() const { return isDefault_; }
    bool isDeprecated() const { return isDeprecated_; }

private:
    std::string name_;
    int type_;
    bool isIndex_;
    bool isModifiable_;
    bool isDefault_;
    bool isDeprecated_;
};


class LoadFlowParameters {
public:
    LoadFlowParameters();
    LoadFlowParameters(loadflow_parameters* src);
    std::shared_ptr<loadflow_parameters> to_c_struct() const;
    void load_to_c_struct(loadflow_parameters& params) const;

    VoltageInitMode voltage_init_mode;
    bool transformer_voltage_control_on;
    bool use_reactive_limits;
    bool phase_shifter_regulation_on;
    bool twt_split_shunt_admittance;
    bool shunt_compensator_voltage_control_on;
    bool read_slack_bus;
    bool write_slack_bus;
    bool distributed_slack;
    BalanceType balance_type;
    bool dc_use_transformer_ratio;
    std::vector<std::string> countries_to_balance;
    ComponentMode component_mode;
    bool hvdc_ac_emulation;
    double dc_power_factor;
    bool dc;
    std::vector<std::string> provider_parameters_keys;
    std::vector<std::string> provider_parameters_values;
};

class LoadFlowValidationParameters {
public:
    LoadFlowValidationParameters(loadflow_validation_parameters* src);
    std::shared_ptr<loadflow_validation_parameters> to_c_struct() const;
    void load_to_c_struct(loadflow_validation_parameters& params) const;

    LoadFlowParameters loadflow_parameters;
    double threshold;
    bool verbose;
    std::string loadflow_name;
    double epsilon_x;
    bool apply_reactance_correction;
    bool ok_missing_values;
    bool no_requirement_if_reactive_bound_inversion;
    bool compare_results;
    bool check_main_component_only;
    bool no_requirement_if_setpoint_outside_power_bounds;
};

class SecurityAnalysisParameters {
public:
    SecurityAnalysisParameters(security_analysis_parameters* src);
    std::shared_ptr<security_analysis_parameters> to_c_struct() const;

    LoadFlowParameters loadflow_parameters;
    double flow_proportional_threshold;
    double low_voltage_proportional_threshold;
    double low_voltage_absolute_threshold;
    double high_voltage_proportional_threshold;
    double high_voltage_absolute_threshold;
    double monitored_element_power_modification_threshold;
    double monitored_element_voltage_modification_absolute_threshold;
    double monitored_element_voltage_modification_proportional_threshold;
    std::vector<std::string> provider_parameters_keys;
    std::vector<std::string> provider_parameters_values;
};

class SensitivityAnalysisParameters {
public:
    SensitivityAnalysisParameters();
    SensitivityAnalysisParameters(sensitivity_analysis_parameters* src);
    std::shared_ptr<sensitivity_analysis_parameters> to_c_struct() const;
    void load_to_c_struct(sensitivity_analysis_parameters& params) const;

    double flow_flow_sensitivity_value_threshold;
    double voltage_voltage_sensitivity_value_threshold;
    double flow_voltage_sensitivity_value_threshold;
    double angle_flow_sensitivity_value_threshold;
    LoadFlowParameters loadflow_parameters;
    std::vector<std::string> provider_parameters_keys;
    std::vector<std::string> provider_parameters_values;
};

class DynamicSimulationParameters {
public:
    DynamicSimulationParameters(dynamic_simulation_parameters* src);
    std::shared_ptr<dynamic_simulation_parameters> to_c_struct() const;

    double start_time;
    double stop_time;
    std::vector<std::string> provider_parameters_keys;
    std::vector<std::string> provider_parameters_values;
};

enum class RescaleMode {
    NONE = 0,
    ACER_METHODOLOGY,
    PROPORTIONAL,
    MAX_CURRENT_OVERLOAD
};

class FlowDecompositionParameters {
public:
    FlowDecompositionParameters(flow_decomposition_parameters* src);
    std::shared_ptr<flow_decomposition_parameters> to_c_struct() const;

    bool enable_losses_compensation;
    float losses_compensation_epsilon;
    float sensitivity_epsilon;
    RescaleMode rescale_mode;
    bool dc_fallback_enabled_after_ac_divergence;
    int sensitivity_variable_batch_size;
};

enum class ThreeWindingsTransformerFeederInfoMode {
    ONLY_INSIDE_VOLTAGE_LEVEL = 0,
    ONLY_OUTSIDE_VOLTAGE_LEVEL,
    FULL_3WT
};

class SldParameters {
public:
    SldParameters(sld_parameters* src);
    std::shared_ptr<sld_parameters> to_c_struct() const;
    void sld_to_c_struct(sld_parameters& params) const;

    bool use_name;
    bool center_name;
    bool diagonal_label;
    bool nodes_infos;
    bool tooltip_enabled;
    bool topological_coloring;
    std::string component_library;
    bool display_current_feeder_info;
    std::string active_power_unit;
    std::string reactive_power_unit;
    std::string current_unit;
    ThreeWindingsTransformerFeederInfoMode three_windings_transformer_feeder_info_mode;
};

enum class NadLayoutType {
    FORCE_LAYOUT = 0,
    GEOGRAPHICAL
};

enum class EdgeInfoType {
    ACTIVE_POWER = 0,
    REACTIVE_POWER,
    CURRENT,
    NAME,
    VALUE_PERMANENT_LIMIT_PERCENTAGE,
    EMPTY
};

class NadParameters {
public:
    NadParameters(nad_parameters* src);
    std::shared_ptr<nad_parameters> to_c_struct() const;
    void nad_to_c_struct(nad_parameters& params) const;

    bool edge_info_along_edge;
    bool id_displayed;
    int power_value_precision;
    int current_value_precision;
    int angle_value_precision;
    int voltage_value_precision;
    bool bus_legend;
    bool substation_description_displayed;
    NadLayoutType layout_type;
    int scaling_factor;
    double radius_factor;
    bool voltage_level_details;
    bool injections_added;
    EdgeInfoType info_side_external;
    EdgeInfoType info_middle_side1;
    EdgeInfoType info_middle_side2;
    EdgeInfoType info_side_internal;
    double scale_factor;
    double timeout_seconds;
    bool edge_info_included;
    bool voltage_level_legends_included;
};

enum ScalingType {
    DELTA_P = 0,
    TARGET_P,
};

enum Priority {
    RESPECT_OF_VOLUME_ASKED = 0,
    RESPECT_OF_DISTRIBUTION,
    ONESHOT,
};

enum ScalingConvention {
    GENERATOR_SCALING_CONVENTION = 0,
    LOAD_SCALING_CONVENTION,
};

class ScalingParameters {
public:
    ScalingParameters(scaling_parameters* src);
    std::shared_ptr<scaling_parameters> to_c_struct() const;
    void load_to_c_struct(scaling_parameters& params) const;

    ScalingConvention scaling_convention;
    bool constant_power_factor;
    bool reconnect;
    bool allows_generator_out_of_active_power_limits;
    Priority priority;
    ScalingType scaling_type;
    std::vector<std::string> ignored_injection_ids;
};

//=======short-circuit analysis==========
enum ShortCircuitStudyType {
    SUB_TRANSIENT = 0,
    TRANSIENT,
    STEADY_STATE
};

enum InitialVoltageProfileMode {
    NOMINAL = 0,
    // The enum is incomplete, the last case (CONFIGURED) will be done later.
    // For now the value of PREVIOUS_VALUE must be specified.
    PREVIOUS_VALUE = 2
};

class ShortCircuitAnalysisParameters {
public:
    ShortCircuitAnalysisParameters(shortcircuit_analysis_parameters* src);
    std::shared_ptr<shortcircuit_analysis_parameters> to_c_struct() const;

    bool with_voltage_result;
    bool with_feeder_result;
    bool with_limit_violations;
    ShortCircuitStudyType study_type;
    bool with_fortescue_result;
    double min_voltage_drop_proportional_threshold;
    InitialVoltageProfileMode initial_voltage_profile_mode;

    std::vector<std::string> provider_parameters_keys;
    std::vector<std::string> provider_parameters_values;
};

//=======state estimation==========
enum class StateEstimationVoltageInitMode {
    UNIFORM_VALUES = 0,
    PREVIOUS_VALUES,
    DC_VALUES
};

enum class ZeroInjectionMode {
    IGNORED = 0,
    HIGH_CONFIDENCE_MEASUREMENT,
    EQUALITY_CONSTRAINT
};

enum class BusInjectionPolicy {
    REQUIRE_ALL_METERED = 0,
    SUM_METERED
};

enum class DuplicateMeasurementPolicy {
    MERGE_INVERSE_VARIANCE = 0,
    KEEP_ALL,
    THROW
};

enum class UnobservablePolicy {
    THROW = 0,
    SKIP_COMPONENT,
    ESTIMATE_OBSERVABLE_ISLANDS
};

enum class StateEstimationComponentMode {
    MAIN_CONNECTED = 0,
    ALL,
    MAIN_SYNCHRONOUS
};

class StateEstimationParameters {
public:
    StateEstimationParameters(state_estimation_parameters* src);
    std::shared_ptr<state_estimation_parameters> to_c_struct() const;

    StateEstimationVoltageInitMode voltage_init_mode;
    ZeroInjectionMode zero_injection_mode;
    BusInjectionPolicy bus_injection_policy;
    DuplicateMeasurementPolicy duplicate_measurement_policy;
    UnobservablePolicy unobservable_policy;
    StateEstimationComponentMode component_mode;
    double relative_standard_deviation_floor;
    double residual_threshold;
    bool write_results_to_network;

    std::vector<std::string> provider_parameters_keys;
    std::vector<std::string> provider_parameters_values;
};

// RAO
enum ObjectiveFunctionType {
    SECURE_FLOW = 0,
    MAX_MIN_MARGIN,
    MAX_MIN_RELATIVE_MARGIN,
    MIN_COST
};

enum Solver {
    CBC,
    SCIP,
    XPRESS
};

enum PstModel {
    CONTINUOUS,
    APPROXIMATED_INTEGERS
};

enum class RaRangeShrinking {
    DISABLED,
    ENABLED,
    ENABLED_IN_FIRST_PRAO_AND_CRAO
};

enum class ExecutionCondition {
    DISABLED,
    POSSIBLE_CURATIVE_IMPROVEMENT,
    COST_INCREASE
};

class RaoParameters {
public:
    RaoParameters(rao_parameters* src);
    std::shared_ptr<rao_parameters> to_c_struct() const;
    void load_to_c_struct(rao_parameters& params) const;

    // Objective function parameters
    ObjectiveFunctionType objective_function_type;
    bool enforce_curative_security;
    double curative_min_obj_improvement;

    // range action solver
    Solver solver;
    double relative_mip_gap;
    std::string solver_specific_parameters;

    // range action optimization parameters
    double pst_ra_min_impact_threshold;
    double hvdc_ra_min_impact_threshold;
    double injection_ra_min_impact_threshold;
    int max_mip_iterations;
    double pst_sensitivity_threshold;
    double hvdc_sensitivity_threshold;
    double injection_ra_sensitivity_threshold;
    PstModel pst_model;
    RaRangeShrinking ra_range_shrinking;

    // topo optimization parameters
    int max_preventive_search_tree_depth;
    int max_curative_search_tree_depth;
    std::vector<std::vector<std::string>> predefined_combinations;
    // Missing predefinedCombinations (list of list of string..)
    double relative_min_impact_threshold;
    double absolute_min_impact_threshold;
    bool skip_actions_far_from_most_limiting_element;
    int max_number_of_boundaries_for_skipping_actions;

    // Multithreading parameters
    int available_cpus;

    // Second preventive rao parameters
    ExecutionCondition execution_condition;
    bool hint_from_first_preventive_rao;

    // Not optimized cnec parameters
    bool do_not_optimize_curative_cnecs_for_tsos_without_cras;

    // Load flow and sensitivity parameters
    std::string load_flow_provider;
    SensitivityAnalysisParameters sensitivity_parameters;
    std::string sensitivity_provider;
    double sensitivity_failure_overcost;

    std::vector<std::string> provider_parameters_keys;
    std::vector<std::string> provider_parameters_values;

    // Fast Rao extension
    bool fast_rao_ext;
    int number_of_cnecs_to_add;
    bool add_unsecure_cnecs;
    double margin_limit;

    bool search_tree_parameters_ext;
};

RaoParameters* createRaoParameters();

char* copyStringToCharPtr(const std::string& str);
char** copyVectorStringToCharPtrPtr(const std::vector<std::string>& strings);
int* copyVectorInt(const std::vector<int>& ints);
double* copyVectorDouble(const std::vector<double>& doubles);

void deleteCharPtrPtr(char** charPtrPtr, int length);

::zone* createZone(const std::string& id, const std::vector<std::string>& injectionsIds, const std::vector<double>& injectionsShiftKeys);

void init(std::function <void(GraalVmGuard* guard, exception_handler* exc)> preJavaCall,
          std::function <void()> postJavaCallls);

void logMaxMemory();

void setJavaLibraryPath(const std::string& javaLibraryPath);

void setConfigRead(bool configRead);

void setDefaultLoadFlowProvider(const std::string& loadFlowProvider);

void setDefaultSecurityAnalysisProvider(const std::string& securityAnalysisProvider);

void setDefaultSensitivityAnalysisProvider(const std::string& sensitivityAnalysisProvider);

bool isConfigRead();

std::string getDefaultLoadFlowProvider();

std::string getDefaultSecurityAnalysisProvider();

std::string getDefaultSensitivityAnalysisProvider();

std::string getVersionTable();

JavaHandle createNetwork(const std::string& name, const std::string& id, bool allowVariantMultiThreadAccess);

JavaHandle merge(std::vector<JavaHandle>& others);

JavaHandle getSubNetwork(const JavaHandle& network, const std::string& subNetworkId);

JavaHandle detachSubNetwork(const JavaHandle& subNetwork);

JavaHandle flatten(const JavaHandle& network);

void applySolvedValues(const JavaHandle& network);

void applySolvedTapPositionAndSolvedSectionCount(const JavaHandle& network);

bool updateSwitchPosition(const JavaHandle& network, const std::string& id, bool open);

bool updateDcSwitchPosition(const JavaHandle& network, const std::string& id, bool open);

bool updateConnectableStatus(const JavaHandle& network, const std::string& id, bool connected, bool allowDisconnectors,
                             bool allowFictitious);

std::vector<std::string> getNetworkElementsIds(const JavaHandle& network, element_type elementType, const std::vector<double>& nominalVoltages,
                                               const std::vector<std::string>& countries, bool mainCc, bool mainSc,
                                               bool notConnectedToSameBusAtBothSides);

std::vector<std::string> getNetworkImportFormats();

std::vector<std::string> getNetworkImportSupportedExtensions();

std::vector<std::string> getNetworkExportFormats();

std::vector<std::string> getNetworkImportPostProcessors();

std::vector<std::string> getLoadFlowProviderNames();

std::vector<std::string> getSecurityAnalysisProviderNames();

std::vector<std::string> getSensitivityAnalysisProviderNames();

SeriesArray* createImporterParametersSeriesArray(const std::string& format);

SeriesArray* createExporterParametersSeriesArray(const std::string& format);

std::shared_ptr<network_metadata> getNetworkMetadata(const JavaHandle& network);

void setNetworkCaseDate(const JavaHandle& network, double caseDate);

void setNetworkName(const JavaHandle& network, std::string& name);

bool isNetworkLoadable(const std::string& file);

JavaHandle loadNetwork(const std::string& file, const std::map<std::string, std::string>& parameters, const std::vector<std::string>& postProcessors, JavaHandle* reportNode, bool allowVariantMultiThreadAccess);

JavaHandle loadNetworkFromString(const std::string& fileName, const std::string& fileContent, const std::map<std::string, std::string>& parameters, const std::vector<std::string>& postProcessors, JavaHandle* reportNode, bool allowVariantMultiThreadAccess);

void updateNetwork(const JavaHandle& network, const std::string& file, const std::map<std::string, std::string>& parameters, const std::vector<std::string>& postProcessors, JavaHandle* reportNode);

void saveNetwork(const JavaHandle& network, const std::string& file, const std::string& format, const std::map<std::string, std::string>& parameters, JavaHandle* reportNode);

LoadFlowParameters* createLoadFlowParameters();

std::vector<std::string> getLoadFlowProviderParametersNames(const std::string& loadFlowProvider);

SeriesArray* createLoadFlowProviderParametersSeriesArray(const std::string& provider);

LoadFlowParameters* createLoadFlowParametersFromJson(const std::string& parametersJson);

std::string writeLoadFlowParametersToJson(const LoadFlowParameters& parameters);

LoadFlowValidationParameters* createValidationConfig();

SecurityAnalysisParameters* createSecurityAnalysisParameters();

std::vector<std::string> getSecurityAnalysisProviderParametersNames(const std::string& securityAnalysisProvider);

SensitivityAnalysisParameters* createSensitivityAnalysisParameters();

SensitivityAnalysisParameters* createSensitivityAnalysisParametersFromCStruct(sensitivity_analysis_parameters* parameters_ptr);

std::vector<std::string> getSensitivityAnalysisProviderParametersNames(const std::string& sensitivityAnalysisProvider);

std::vector<std::string> getDynamicSimulationProviderParametersNames();

SeriesArray* createDynamicSimulationProviderParametersSeriesArray();

DynamicSimulationParameters* createDynamicSimulationParameters();

std::string saveNetworkToString(const JavaHandle& network, const std::string& format, const std::map<std::string, std::string>& parameters, JavaHandle* reportNode);

void reduceNetwork(const JavaHandle& network, const double v_min, const double v_max, const std::vector<std::string>& ids, const std::vector<std::string>& vls, const std::vector<int>& depths, bool withBoundaryLines);

bool checkLoadFlowParameters(const LoadFlowParameters& parameters, const std::string& provider, JavaHandle* reportNode);

LoadFlowComponentResultArray* runLoadFlow(const JavaHandle& network, const LoadFlowParameters& parameters, const std::string& provider, JavaHandle* reportNode);

SeriesArray* runLoadFlowValidation(const JavaHandle& network, validation_type validationType, const LoadFlowValidationParameters& validationParameters);

void writeSingleLineDiagramSvg(const JavaHandle& network, const std::string& containerId, const std::string& svgFile, const std::string& metadataFile, const SldParameters& parameters, dataframe* labels, dataframe* feeders_info, dataframe* styles);

void writeMatrixMultiSubstationSingleLineDiagramSvg(const JavaHandle& network, const std::vector<std::vector<std::string>>& matrixIds, const std::string& svgFile, const std::string& metadataFile, const SldParameters& parameters, dataframe* labels, dataframe* feeders_info, dataframe* styles);

std::string getSingleLineDiagramSvg(const JavaHandle& network, const std::string& containerId);

std::vector<std::string> getSingleLineDiagramSvgAndMetadata(const JavaHandle& network, const std::string& containerId, const SldParameters& parameters, dataframe* labels, dataframe* feeders_info, dataframe* styles);

std::vector<std::string> getMatrixMultiSubstationSvgAndMetadata(const JavaHandle& network, const std::vector<std::vector<std::string>>& matrixIds, const SldParameters& parameters, dataframe* labels, dataframe* feeders_info, dataframe* styles);

std::vector<std::string> getSingleLineDiagramComponentLibraryNames();

void writeNetworkAreaDiagramSvg(const JavaHandle& network, const std::string& svgFile, const std::string& metadataFile, const std::vector<std::string>& voltageLevelIds, int depth, double highNominalVoltageBound, double lowNominalVoltageBound, const NadParameters& parameters, dataframe* fixed_positions,
    dataframe* branch_labels, dataframe* three_wt_labels, dataframe* injections_labels, dataframe* bus_descriptions, dataframe* vl_descriptions, dataframe* bus_node_styles, dataframe* edge_styles, dataframe* three_wt_styles);

std::string getNetworkAreaDiagramSvg(const JavaHandle& network, const std::vector<std::string>& voltageLevelIds, int depth, double highNominalVoltageBound, double lowNominalVoltageBound, const NadParameters& parameters);

std::vector<std::string> getNetworkAreaDiagramSvgAndMetadata(const JavaHandle& network, const std::vector<std::string>& voltageLevelIds, int depth, double highNominalVoltageBound, double lowNominalVoltageBound, const NadParameters& parameters, dataframe* fixed_positions,
    dataframe* branch_labels, dataframe* three_wt_labels, dataframe* injections_labels, dataframe* bus_descriptions, dataframe* vl_descriptions, dataframe* bus_node_styles, dataframe* edge_styles, dataframe* three_wt_styles);

std::vector<std::string> getNetworkAreaDiagramDisplayedVoltageLevels(const JavaHandle& network, const std::vector<std::string>& voltageLevelIds, int depth);

SeriesArray* getNetworkAreaDiagramDefaultBranchLabels(const JavaHandle& network);

SeriesArray* getNetworkAreaDiagramDefaultTwtLabels(const JavaHandle& network);

SeriesArray* getNetworkAreaDiagramDefaultInjectionsLabels(const JavaHandle& network);

SeriesArray* getNetworkAreaDiagramDefaultBusDescriptions(const JavaHandle& network);

SeriesArray* getNetworkAreaDiagramDefaultVoltageLevelDescriptions(const JavaHandle& network);

JavaHandle createSecurityAnalysis();

void addContingency(const JavaHandle& analysisContext, const std::string& contingencyId, const std::vector<std::string>& elementsIds);

void addContingencyFromJsonFile(const JavaHandle& analysisContext, const std::string& jsonFilePath);

void exportToJson(const JavaHandle& securityAnalysisResult, const std::string& jsonFilePath);

JavaHandle runSecurityAnalysis(const JavaHandle& securityAnalysisContext, const JavaHandle& network, const SecurityAnalysisParameters& parameters, const std::string& provider, JavaHandle* reportNode);

JavaHandle createSensitivityAnalysis();

void addLoadActivePowerAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& loadId, bool relativeValue, double activePower);

void addLoadReactivePowerAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& loadId, bool relativeValue, double reactivePower);

void addGeneratorActivePowerAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& generatorId, bool relativeValue, double activePower);

void addSwitchAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& switchId, bool open);

void addPhaseTapChangerPositionAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& transformerId, bool isRelative, int tapPosition, ThreeSide side);

void addRatioTapChangerPositionAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& transformerId, bool isRelative, int tapPosition, ThreeSide side);

void addShuntCompensatorPositionAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& shuntId, int sectionCount);

void addTerminalsConnectionAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& elementId,
                                       ThreeSide side, bool opening);

void addOperatorStrategy(const JavaHandle& analysisContext, std::string operatorStrategyId, std::string contingencyId, const std::vector<std::string>& actionsIds,
                         condition_type conditionType, const std::vector<std::string>& subjectIds, const std::vector<violation_type>& violationTypesFilters);

void addActionFromJsonFile(const JavaHandle& analysisContext, const std::string& jsonFilePath);

void addOperatorStrategyFromJsonFile(const JavaHandle& analysisContext, const std::string& jsonFilePath);

std::vector<SeriesMetadata> getLimitReductionDataframeMetadata();

void addLimitReductions(const JavaHandle& analysisContext, dataframe* dataframe);

void setZones(const JavaHandle& sensitivityAnalysisContext, const std::vector<::zone*>& zones);

void addFactorMatrix(const JavaHandle& sensitivityAnalysisContext, std::string matrixId, const std::vector<std::string>& branchesIds,
                     const std::vector<std::string>& variablesIds, const std::vector<std::string>& contingenciesIds, contingency_context_type ContingencyContextType,
                     sensitivity_function_type sensitivityFunctionType, sensitivity_variable_type sensitivityVariableType);

JavaHandle runSensitivityAnalysis(const JavaHandle& sensitivityAnalysisContext, const JavaHandle& network, SensitivityAnalysisParameters& parameters, const std::string& provider, JavaHandle* reportNode);

std::shared_ptr<matrix> getSensitivityMatrix(const JavaHandle& sensitivityAnalysisResultContext, const std::string& matrixId, const std::string &contingencyId);

std::shared_ptr<matrix> getReferenceMatrix(const JavaHandle& sensitivityAnalysisResultContext, const std::string& matrixId, const std::string& contingencyId);

JavaHandle runSensitivityAnalysisAdjoint(const JavaHandle& sensitivityAnalysisContext, const JavaHandle& network, const std::vector<double>& cotangents, SensitivityAnalysisParameters& parameters, const std::string& provider);

std::shared_ptr<matrix> getGradient(const JavaHandle& sensitivityAnalysisAdjointResultContext, const std::string& matrixId);

SeriesArray* createNetworkElementsSeriesArray(const JavaHandle& network, element_type elementType, filter_attributes_type filterAttributesType, const std::vector<std::string>& attributes, dataframe* dataframe, bool perUnit, double nominalApparentPower);

void removeNetworkElements(const JavaHandle& network, const std::vector<std::string>& elementIds);

SeriesArray* createNetworkElementsExtensionSeriesArray(const JavaHandle& network, const std::string& extensionName, const std::string& tableName);

std::vector<std::string> getExtensionsNames();

SeriesArray* getExtensionsInformation();

void updateNetworkElementsWithSeries(pypowsybl::JavaHandle network, dataframe* dataframe, element_type elementType, bool perUnit, double nominalApparentPower);

std::string getWorkingVariantId(const JavaHandle& network);

void setWorkingVariant(const JavaHandle& network, std::string& variant);

void removeVariant(const JavaHandle& network, std::string& variant);

void cloneVariant(const JavaHandle& network, std::string& src, std::string& variant, bool mayOverwrite);

std::vector<std::string> getVariantsIds(const JavaHandle& network);

std::unordered_map<std::string, std::vector<std::string>> getOutageGroups(const JavaHandle& network, const std::vector<std::string>& elementIds);

void addMonitoredElements(const JavaHandle& securityAnalysisContext, contingency_context_type contingencyContextType, const std::vector<std::string>& branchIds,
                      const std::vector<std::string>& voltageLevelIds, const std::vector<std::string>& threeWindingsTransformerIds,
                      const std::vector<std::string>& contingencyIds);

SeriesArray* getLimitViolations(const JavaHandle& securityAnalysisResult);

PostContingencyResultArray* getPostContingencyResults(const JavaHandle& securityAnalysisResult);

OperatorStrategyResultArray* getOperatorStrategyResults(const JavaHandle& securityAnalysisResult);

pre_contingency_result* getPreContingencyResult(const JavaHandle& securityAnalysisResult);

SeriesArray* getBranchResults(const JavaHandle& securityAnalysisResult);

SeriesArray* getBusResults(const JavaHandle& securityAnalysisResult);

SeriesArray* getThreeWindingsTransformerResults(const JavaHandle& securityAnalysisResult);

SeriesArray* getNodeBreakerViewSwitches(const JavaHandle& network,std::string& voltageLevel);

SeriesArray* getNodeBreakerViewNodes(const JavaHandle& network,std::string& voltageLevel);

SeriesArray* getNodeBreakerViewInternalConnections(const JavaHandle& network,std::string& voltageLevel);

SeriesArray* getBusBreakerViewSwitches(const JavaHandle& network,std::string& voltageLevel);

SeriesArray* getBusBreakerViewBuses(const JavaHandle& network,std::string& voltageLevel);

SeriesArray* getBusBreakerViewElements(const JavaHandle& network,std::string& voltageLevel);

SeriesArray* getSwitchFlows(const JavaHandle& network, const std::vector<std::string>& switchIds);

/**
 * Metadata of the dataframe of network elements data for a given element type.
 */
std::vector<SeriesMetadata> getNetworkDataframeMetadata(element_type elementType);

/**
 * Metadata of the list of dataframes to create network elements of the given type.
 */
std::vector<std::vector<SeriesMetadata>> getNetworkElementCreationDataframesMetadata(element_type elementType);

void createElement(pypowsybl::JavaHandle network, dataframe_array* dataframes, element_type elementType);

::validation_level_type getValidationLevel(const JavaHandle& network);

::validation_level_type validate(const JavaHandle& network, JavaHandle* reportNode);

void setMinValidationLevel(pypowsybl::JavaHandle network, validation_level_type validationLevel);

void setupLoggerCallback(void *& callback);

void addNetworkElementProperties(pypowsybl::JavaHandle network, dataframe* dataframe);

void removeNetworkElementProperties(pypowsybl::JavaHandle network, const std::vector<std::string>& ids, const std::vector<std::string>& properties);

void updateNetworkElementsExtensionsWithSeries(pypowsybl::JavaHandle network, std::string& name, std::string& tableName, dataframe* dataframe);

void removeExtensions(const JavaHandle& network, std::string& name, const std::vector<std::string>& ids);

std::vector<SeriesMetadata> getNetworkExtensionsDataframeMetadata(std::string& name, std::string& tableName);

std::vector<std::vector<SeriesMetadata>> getNetworkExtensionsCreationDataframesMetadata(std::string& name);

void createExtensions(pypowsybl::JavaHandle network, dataframe_array* dataframes, std::string& name);

JavaHandle createReportNode(const std::string& taskKey);

std::string printReport(const JavaHandle& reportNode);

std::string jsonReport(const JavaHandle& reportNode);

JavaHandle createGLSKdocument(std::string& filename);

std::vector<std::string> getGLSKinjectionkeys(pypowsybl::JavaHandle network, const JavaHandle& importer, std::string& country, long instant);

std::vector<std::string> getGLSKcountries(const JavaHandle& importer);

std::vector<double> getGLSKInjectionFactors(pypowsybl::JavaHandle network, const JavaHandle& importer, std::string& country, long instant);

long getInjectionFactorStartTimestamp(const JavaHandle& importer);

long getInjectionFactorEndTimestamp(const JavaHandle& importer);

JavaHandle createFlowDecomposition();

void addContingencyForFlowDecomposition(const JavaHandle& flowDecompositionContext, const std::string& contingencyId, const std::vector<std::string>& elementsIds);

void addPrecontingencyMonitoredElementsForFlowDecomposition(const JavaHandle& flowDecompositionContext, const std::vector<std::string>& branchIds);

void addPostcontingencyMonitoredElementsForFlowDecomposition(const JavaHandle& flowDecompositionContext, const std::vector<std::string>& branchIds, const std::vector<std::string>& contingencyIds);

void addAdditionalXnecProviderForFlowDecomposition(const JavaHandle& flowDecompositionContext, DefaultXnecProvider defaultXnecProvider);

SeriesArray* runFlowDecomposition(const JavaHandle& flowDecompositionContext, const JavaHandle& network, const FlowDecompositionParameters& flow_decomposition_parameters, const LoadFlowParameters& loadflow_parameters);

FlowDecompositionParameters* createFlowDecompositionParameters();

SeriesArray* getConnectablesOrderPositions(const JavaHandle& network, const std::string voltage_level_id);

std::vector<int> getUnusedConnectableOrderPositions(pypowsybl::JavaHandle network, std::string busbarSectionId, std::string beforeOrAfter);

void removeAliases(pypowsybl::JavaHandle network, dataframe* dataframe);

void removeInternalConnections(pypowsybl::JavaHandle network, dataframe* dataframe);

void closePypowsybl();

void removeElementsModification(pypowsybl::JavaHandle network, const std::vector<std::string>& connectableIds, dataframe* dataframe, remove_modification_type removeModificationType, bool throwException, JavaHandle* reportNode);

SldParameters* createSldParameters();

NadParameters* createNadParameters();

//=======dynamic modeling for dynawo package==========

//handle creation
JavaHandle createDynamicSimulationContext();
JavaHandle createDynamicModelMapping();
void addDynamicModelsFromFile(JavaHandle dynamicMappingHandle, const std::string& dynamicModelsFile);
JavaHandle createTimeseriesMapping();
JavaHandle createEventMapping();

JavaHandle runDynamicSimulation(JavaHandle dynamicModelContext, JavaHandle network, JavaHandle dynamicMapping, JavaHandle* eventMapping, JavaHandle* timeSeriesMapping, DynamicSimulationParameters& parameters, JavaHandle* reportNode);

// timeseries mapping
void addOutputVariables(JavaHandle outputVariablesHandle, std::string dynamicId, std::vector<std::string>& variables, OutputVariableType variableType);

// events mapping
void addEventMappings(JavaHandle eventMappingHandle, std::string eventName, dataframe* mappingDf);
std::vector<SeriesMetadata> getEventMappingsMetaData(std::string eventName);
SeriesArray* getEventsInformation();

// dynamic model mapping
void addDynamicMappings(JavaHandle dynamicMappingHandle, std::string categoryName, dataframe_array* dataframes);
std::vector<std::vector<SeriesMetadata>> getDynamicMappingsMetaData(std::string categoryName);
std::vector<std::string> getCategories();
SeriesArray* getCategoriesInformation();
std::vector<std::string> getSupportedModels(std::string categoryName);
SeriesArray* getSupportedModelsInformation(std::string categoryName);

// results
DynamicSimulationStatus getDynamicSimulationResultsStatus(JavaHandle resultsHandle);
std::string getDynamicSimulationResultsStatusText(JavaHandle resultsHandle);
SeriesArray* getDynamicCurves(JavaHandle resultHandle);
SeriesArray* getFinalStateValues(JavaHandle resultHandle);
SeriesArray* getTimeline(JavaHandle resultHandle);

//=======END OF dynamic modeling for dynawo package==========

//=======Voltage initializer mapping========

JavaHandle createVoltageInitializerParams();
void voltageInitializerAddSpecificLowVoltageLimits(const JavaHandle& paramsHandle, const std::string& voltageLevelId, bool isRelative, double limit);
void voltageInitializerAddSpecificHighVoltageLimits(const JavaHandle& paramsHandle, const std::string& voltageLevelId, bool isRelative, double limit);
void voltageInitializerAddVariableShuntCompensators(const JavaHandle& paramsHandle, const std::string& idPtr);
void voltageInitializerAddConstantQGenerators(const JavaHandle& paramsHandle, const std::string& idPtr);
void voltageInitializerAddVariableTwoWindingsTransformers(const JavaHandle& paramsHandle, const std::string& idPtr);
void voltageInitializerAddConfiguredReactiveSlackBuses(const JavaHandle& paramsHandle, const std::string& idPtr);
void voltageInitializerSetObjectiveDistance(const JavaHandle& paramsHandle, double dist);
void voltageInitializerSetLogLevelAmpl(const JavaHandle& paramsHandle, VoltageInitializerLogLevelAmpl logLevelAmpl);
void voltageInitializerSetLogLevelSolver(const JavaHandle& paramsHandle, VoltageInitializerLogLevelSolver logLevelSolver);
void voltageInitializerSetReactiveSlackBusesMode(const JavaHandle& paramsHandle, VoltageInitializerReactiveSlackBusesMode reactiveSlackBusesMode);
void voltageInitializerSetMinPlausibleLowVoltageLimit(const JavaHandle& paramsHandle, double min_plausible_low_voltage_limit);
void voltageInitializerSetMaxPlausibleHighVoltageLimit(const JavaHandle& paramsHandle, double max_plausible_high_voltage_limit);
void voltageInitializerSetActivePowerVariationRate(const JavaHandle& paramsHandle, double active_power_variation_rate);
void voltageInitializerSetMinPlausibleActivePowerThreshold(const JavaHandle& paramsHandle, double min_plausible_active_power_threshold);
void voltageInitializerSetLowImpedanceThreshold(const JavaHandle& paramsHandle, double low_impedance_threshold);
void voltageInitializerSetMinNominalVoltageIgnoredBus(const JavaHandle& paramsHandle, double min_nominal_voltage_ignored_bus);
void voltageInitializerSetMinNominalVoltageIgnoredVoltageBounds(const JavaHandle& paramsHandle, double min_nominal_voltage_ignored_voltage_bounds);
void voltageInitializerSetMaxPlausiblePowerLimit(const JavaHandle& paramsHandle, double max_plausible_power_limit);
void voltageInitializerSetDefaultMinimalQPRange(const JavaHandle& paramsHandle, double default_minimal_qp_range);
void voltageInitializerSetHighActivePowerDefaultLimit(const JavaHandle& paramsHandle, double high_active_power_default_limit);
void voltageInitializerSetLowActivePowerDefaultLimit(const JavaHandle& paramsHandle, double low_active_power_default_limit);
void voltageInitializerSetDefaultQmaxPmaxRatio(const JavaHandle& paramsHandle, double default_qmax_pmax_ratio);
void voltageInitializerSetDefaultVariableScalingFactor(const JavaHandle& paramsHandle, double defaultVariableScalingFactor);
void voltageInitializerSetDefaultConstraintScalingFactor(const JavaHandle& paramsHandle, double defaultConstraintScalingFactor);
void voltageInitializerSetReactiveSlackVariableScalingFactor(const JavaHandle& paramsHandle, double reactiveSlackVariableScalingFactor);
void voltageInitializerSetTwoWindingTransformerRatioVariableScalingFactor(const JavaHandle& paramsHandle, double twoWindingTransformerRatioVariableScalingFactor);
void voltageInitializerSetPenaltyInvestReaNeg(const JavaHandle& paramsHandle, double penaltyInvestReaNeg);
void voltageInitializerSetPenaltyInvestReaPos(const JavaHandle& paramsHandle, double penaltyInvestReaPos);
void voltageInitializerSetPenaltyActivePower(const JavaHandle& paramsHandle, double penaltyActivePower);
void voltageInitializerSetPenaltyUnitsReactive(const JavaHandle& paramsHandle, double penaltyUnitsReactive);
void voltageInitializerSetPenaltyTransfoRatio(const JavaHandle& paramsHandle, double penaltyTransfoRatio);
void voltageInitializerSetPenaltyVoltageTargetRatio(const JavaHandle& paramsHandle, double penaltyVoltageTargetRatio);
void voltageInitializerSetPenaltyVoltageTargetData(const JavaHandle& paramsHandle, double penaltyVoltageTargetData);

void voltageInitializerApplyAllModifications(const JavaHandle& resultHandle, const JavaHandle& networkHandle);
VoltageInitializerStatus voltageInitializerGetStatus(const JavaHandle& resultHandle);
std::map<std::string, std::string> voltageInitializerGetIndicators(const JavaHandle& resultHandle);
JavaHandle runVoltageInitializer(bool debug, const JavaHandle& networkHandle, const JavaHandle& paramsHandle);

//=======End of voltage initializer mapping========

std::vector<SeriesMetadata> getModificationMetadata(network_modification_type networkModificationType);

std::vector<std::vector<SeriesMetadata>> getModificationMetadataWithElementType(network_modification_type networkModificationType, element_type elementType);

void createNetworkModification(pypowsybl::JavaHandle network, dataframe_array* dataframe, network_modification_type networkModificationType, bool throwException, JavaHandle* reportNode);

void splitOrMergeTransformers(pypowsybl::JavaHandle network, const std::vector<std::string>& transformerIds, bool merge, JavaHandle* reportNode);

JavaHandle createScalable(int scalableType, const std::string& injectionId, double minValue, double maxValue, std::vector<JavaHandle> children, std::vector<double> percentages);
double scale(JavaHandle network, JavaHandle scalable, const ScalingParameters& scalingParameters, double asked);
std::vector<double> computeProportionalScalablePercentages(const std::vector<std::string>& injectionIds, distribution_mode mode, JavaHandle network);
ScalingParameters* createScalingParameters();

void setDefaultShortCircuitAnalysisProvider(const std::string& shortCircuitAnalysisProvider);
std::string getDefaultShortCircuitAnalysisProvider();
std::vector<std::string> getShortCircuitAnalysisProviderNames();
ShortCircuitAnalysisParameters* createShortCircuitAnalysisParameters();
std::vector<std::string> getShortCircuitAnalysisProviderParametersNames(const std::string& shortCircuitAnalysisProvider);
JavaHandle createShortCircuitAnalysis();
JavaHandle runShortCircuitAnalysis(const JavaHandle& shortCircuitAnalysisContext, const JavaHandle& network, const ShortCircuitAnalysisParameters& parameters, const std::string& provider, JavaHandle* reportNode);
std::vector<SeriesMetadata> getFaultsMetaData();
void setFaults(pypowsybl::JavaHandle analysisContext, dataframe* dataframe);
SeriesArray* getFaultResults(const JavaHandle& shortCircuitAnalysisResult, bool withFortescueResult);
SeriesArray* getFeederResults(const JavaHandle& shortCircuitAnalysisResult, bool withFortescueResult);
SeriesArray* getShortCircuitLimitViolations(const JavaHandle& shortCircuitAnalysisResult);
SeriesArray* getShortCircuitBusResults(const JavaHandle& shortCircuitAnalysisResult, bool withFortescueResult);

void setDefaultStateEstimationProvider(const std::string& stateEstimationProvider);
std::string getDefaultStateEstimationProvider();
std::vector<std::string> getStateEstimationProviderNames();
StateEstimationParameters* createStateEstimationParameters();
std::vector<std::string> getStateEstimationProviderParametersNames(const std::string& stateEstimationProvider);
JavaHandle runStateEstimation(const JavaHandle& network, const StateEstimationParameters& parameters, const std::string& provider, JavaHandle* reportNode);
std::string getStateEstimationResultStatus(const JavaHandle& stateEstimationResult);
SeriesArray* getStateEstimationComponentResults(const JavaHandle& stateEstimationResult);
SeriesArray* getStateEstimationBusResults(const JavaHandle& stateEstimationResult);
SeriesArray* getStateEstimationMeasurementResults(const JavaHandle& stateEstimationResult);
SeriesArray* getStateEstimationQuantityAccuracies(const JavaHandle& stateEstimationResult);
JavaHandle runObservabilityAnalysis(const JavaHandle& network, const StateEstimationParameters& parameters, const std::string& provider, JavaHandle* reportNode);
std::string getObservabilityResultStatus(const JavaHandle& observabilityResult);
std::string getObservabilityResultStatusText(const JavaHandle& observabilityResult);
SeriesArray* getObservabilityIslands(const JavaHandle& observabilityResult);
SeriesArray* getObservabilityElements(const JavaHandle& observabilityResult);
SeriesArray* getObservabilityRedundancies(const JavaHandle& observabilityResult);

// OpenRao
JavaHandle createRao();
JavaHandle getCrac(const JavaHandle& raoContext);
RaoComputationStatus getRaoResultStatus(const JavaHandle& raoResult);
SeriesArray* getFlowCnecResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle);
SeriesArray* getAngleCnecResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle);
SeriesArray* getVoltageCnecResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle);
SeriesArray* getRemedialActionResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle);
SeriesArray* getNetworkActionResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle);
SeriesArray* getPstRangeActionResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle);
SeriesArray* getRangeActionResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle);
SeriesArray* getCostResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle);
SeriesArray* getGlobalCostResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle);
SeriesArray* getCostResultsForTimestamp(const JavaHandle& cracHandle, const JavaHandle& resultHandle, const std::string& timestamp);
std::vector<std::string> getVirtualCostNames(const JavaHandle& resultHandle);
SeriesArray* getVirtualCostsResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle, const std::string& virtualCostName);

SeriesArray* getInstants(const JavaHandle& cracHandle);
SeriesArray* getMaxRemedialActionsUsageLimits(const JavaHandle& cracHandle);
SeriesArray* getMaxTopologicalActionsPerTsoUsageLimits(const JavaHandle& cracHandle);
SeriesArray* getMaxPstActionsPerTsoUsageLimits(const JavaHandle& cracHandle);
SeriesArray* getMaxRemedialActionsPerTsoUsageLimits(const JavaHandle& cracHandle);
SeriesArray* getMaxElementaryActionsPerTsoUsageLimits(const JavaHandle& cracHandle);
SeriesArray* getCracContingencies(const JavaHandle& cracHandle);
SeriesArray* getCracContingencyElements(const JavaHandle& cracHandle);
SeriesArray* getFlowCnecs(const JavaHandle& cracHandle);
SeriesArray* getAngleCnecs(const JavaHandle& cracHandle);
SeriesArray* getVoltageCnecs(const JavaHandle& cracHandle);
SeriesArray* getThresholds(const JavaHandle& cracHandle);
SeriesArray* getCracPstRangeActions(const JavaHandle& cracHandle);
SeriesArray* getCracHvdcRangeActions(const JavaHandle& cracHandle);
SeriesArray* getCracInjectionRangeActions(const JavaHandle& cracHandle);
SeriesArray* getNetworkElementIdsAndKeys(const JavaHandle& cracHandle);
SeriesArray* getCracCounterTradeRangeActions(const JavaHandle& cracHandle);
SeriesArray* getCracCounterTradeConnectedAreas(const JavaHandle& cracHandle);
SeriesArray* getCracRangeActionRanges(const JavaHandle& cracHandle);
SeriesArray* getCracNetworkActions(const JavaHandle& cracHandle);
SeriesArray* getCracTerminalConnectionActions(const JavaHandle& cracHandle);
SeriesArray* getCracPstTapPositionActions(const JavaHandle& cracHandle);
SeriesArray* getCracGeneratorActions(const JavaHandle& cracHandle);
SeriesArray* getCracLoadActions(const JavaHandle& cracHandle);
SeriesArray* getCracBoundaryLineActions(const JavaHandle& cracHandle);
SeriesArray* getCracShuntCompensatorPositionActions(const JavaHandle& cracHandle);
SeriesArray* getCracSwitchActions(const JavaHandle& cracHandle);
SeriesArray* getCracSwitchPairs(const JavaHandle& cracHandle);
SeriesArray* getOnInstantUsageRules(const JavaHandle& cracHandle);
SeriesArray* getOnContingencyStateUsageRules(const JavaHandle& cracHandle);
SeriesArray* getOnConstraintUsageRules(const JavaHandle& cracHandle);
SeriesArray* getOnFlowConstraintInCountryUsageRules(const JavaHandle& cracHandle);

void setLoopFlowGlsk(const JavaHandle& raoContext, const JavaHandle& glsk);
void setMonitoringGlsk(const JavaHandle& raoContext, const JavaHandle& glsk);

JavaHandle createDefaultRaoParameters();
JavaHandle runRaoWithParameters(const JavaHandle& networkHandle, const JavaHandle& cracHandle, const JavaHandle& raoHandle, const RaoParameters& parameters);
JavaHandle runVoltageMonitoring(const JavaHandle& networkHandle, const JavaHandle& resultHandle, const JavaHandle& cracHandle, const JavaHandle& contextHandle, const RaoParameters& parameters, const std::string& provider);
JavaHandle runAngleMonitoring(const JavaHandle& networkHandle, const JavaHandle& resultHandle, const JavaHandle& cracHandle, const JavaHandle& contextHandle, const RaoParameters& parameters, const std::string& provider);
JavaHandle runMarmot(const std::vector<std::string>& timestamps, std::vector<JavaHandle>& networks, std::vector<JavaHandle>& cracs,
                     const RaoParameters& parameters, const JavaHandle& constraints);

JavaHandle createGrid2opBackend(const JavaHandle& networkHandle, bool considerOpenBranchReactiveFlow, bool checkIsolatedAndDisconnectedInjections, int busesPerVoltageLevel, bool connectAllElementsToFirstBus);
void freeGrid2opBackend(const JavaHandle& backendHandle);
std::vector<std::string> getGrid2opStringValue(const JavaHandle& backendHandle, Grid2opStringValueType valueType);
array* getGrid2opIntegerValue(const JavaHandle& backendHandle, Grid2opIntegerValueType valueType);
array* getGrid2opDoubleValue(const JavaHandle& backendHandle, Grid2opDoubleValueType valueType);
void updateGrid2opDoubleValue(const JavaHandle& backendHandle, Grid2opUpdateDoubleValueType valueType, double* valuePtr, int* changedPtr);
void updateGrid2opIntegerValue(const JavaHandle& backendHandle, Grid2opUpdateIntegerValueType valueType, int* valuePtr, int* changedPtr);
bool checkGrid2opIsolatedAndDisconnectedInjections(const JavaHandle& backendHandle);
LoadFlowComponentResultArray* runGrid2opLoadFlow(const JavaHandle& network, const LoadFlowParameters& parameters, JavaHandle* reportNode);

}
#endif //PYPOWSYBL_H
