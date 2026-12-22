/**
 * Copyright (c) 2020-2022, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
#include "powsybl-cpp.h"
#include <iostream>
#include <sstream>
#include <cstring>

namespace pypowsybl {

std::mutex PowsyblCaller::initMutex_;
PowsyblCaller *PowsyblCaller::singleton_ = nullptr;

graal_isolate_t* isolate = nullptr;
std::vector<char*> argv;

GraalVmGuard::GraalVmGuard() {
    if (!isolate) {
        throw std::runtime_error("isolate has not been created");
    }
    //if thread already attached to the isolate,
    //we assume it's a nested call --> do nothing

    thread_ = graal_get_current_thread(isolate);
    if (thread_ == nullptr) {
        int c = graal_attach_thread(isolate, &thread_);
        if (c != 0) {
            throw std::runtime_error("graal_attach_thread error: " + std::to_string(c));
        }
        shouldDetach = true;
    }
}

GraalVmGuard::~GraalVmGuard() noexcept(false) {
    if (shouldDetach) {
        int c = graal_detach_thread(thread_);
        if (c != 0) {
            throw std::runtime_error("graal_detach_thread error: " + std::to_string(c));
        }
    }
}
PowsyblCaller* PowsyblCaller::get() {
    std::lock_guard<std::mutex> guard(initMutex_);
    if (!singleton_) {
        singleton_ = new PowsyblCaller();
    }
    return singleton_;
}

void PowsyblCaller::setPreprocessingJavaCall(std::function <void(GraalVmGuard* guard, exception_handler* exc)> func) {
    beginCall_ = func;
}

void PowsyblCaller::setPostProcessingJavaCall(std::function<void()> func) {
    endCall_ = func;
}

// we need to pass arguments through GRAALVM_OPTIONS env variable like:
// GRAALVM_OPTIONS="-Xmx1G" python
void readArgvFromEnv() {
    argv.reserve(1);
    argv.push_back(strdup("from_env")); // argv[0] is expected to be the program name
    const char* env = std::getenv("GRAALVM_OPTIONS");
    if (env) {
        // parse
        std::istringstream iss(env);
        std::string token;
        while (iss >> token) {
            argv.push_back(strdup(token.c_str()));
        }
    }
}

void freeArgv() {
    for (auto& arg : argv) {
        free(arg);
    }
    argv.clear();
}

void init(std::function <void(GraalVmGuard* guard, exception_handler* exc)> preJavaCall,
          std::function <void()> postJavaCall) {
    graal_isolatethread_t* thread = nullptr;

    PowsyblCaller::get()->setPreprocessingJavaCall(preJavaCall);
    PowsyblCaller::get()->setPostProcessingJavaCall(postJavaCall);

    readArgvFromEnv();

    int argc = argv.size();
    int c;
    if (argc > 1) {
        // zero-initialised: default address space, no auxiliary image, no protection domain
        graal_create_isolate_params_t params = {};
        // GraalVM reads only the fields introduced up to this version: with version 0 the arguments below are ignored
        params.version = 4;
        // theses fields are not part of the public API, so on are named reserved
        // this might fail in a coming release of GraalVM
        params._reserved_1 = argc; // argc
        params._reserved_2 = &argv[0]; // argv
        params._reserved_3 = false; // ignoreUnrecognizedArguments
        params._reserved_4 = true;  // exitWhenArgumentParsingFails
        c = graal_create_isolate(&params, &isolate, &thread);
    } else {
        c = graal_create_isolate(nullptr, &isolate, &thread);
    }

    if (c != 0) {
        throw std::runtime_error("graal_create_isolate error: " + std::to_string(c));
    }
}

//Destruction of java object when the shared_ptr has no more references
JavaHandle::JavaHandle(void* handle):
    handle_(handle, [](void* to_be_deleted) {
        if (to_be_deleted) {
            PowsyblCaller::get()->callJava<>(::destroyObjectHandle, to_be_deleted);
        }
    })
{
}

template<>
Array<loadflow_component_result>::~Array() {
    PowsyblCaller::get()->callJava<>(::freeLoadFlowComponentResultPointer, delegate_);
}

template<>
Array<slack_bus_result>::~Array() {
    // already freed by loadflow_component_result
}

template<>
Array<post_contingency_result>::~Array() {
    PowsyblCaller::get()->callJava<>(::freeContingencyResultArrayPointer, delegate_);
}

template<>
Array<operator_strategy_result>::~Array() {
    PowsyblCaller::get()->callJava<>(::freeOperatorStrategyResultArrayPointer, delegate_);
}

template<>
Array<limit_violation>::~Array() {
    // already freed by contingency_result
}

template<>
Array<series>::~Array() {
    PowsyblCaller::get()->callJava<>(::freeSeriesArray, delegate_);
}

template<>
std::vector<std::string> toVector(array* arrayPtr) {
    std::vector<std::string> strings;
    strings.reserve(arrayPtr->length);
    for (int i = 0; i < arrayPtr->length; i++) {
        char** ptr = (char**) arrayPtr->ptr + i;
        std::string str = *ptr ? *ptr : "";
        strings.emplace_back(str);
    }
    return strings;
}

class ToStringVector {
public:
    ToStringVector(array* arrayPtr)
        : arrayPtr_(arrayPtr) {
    }

    ~ToStringVector() {
        PowsyblCaller::get()->callJava<>(::freeStringArray, arrayPtr_);
    }

    std::vector<std::string> get() {
        return toVector<std::string>(arrayPtr_);
    }

private:
    array* arrayPtr_;
};

template<typename T>
class ToPrimitiveVector {
public:
    ToPrimitiveVector(array* arrayPtr)
        : arrayPtr_(arrayPtr) {
    }

    ~ToPrimitiveVector() {
        PowsyblCaller::get()->callJava<>(::freeArray, arrayPtr_);
    }

    std::vector<T> get() {
        return toVector<T>(arrayPtr_);
    }

private:
    array* arrayPtr_;
};


std::map<std::string, std::string> convertMapStructToStdMap(string_map* map) {
    std::map<std::string, std::string> stdStringMap;
    for (int i = 0; i < map->length; i++) {
        char** keyPtr = (char**) map->keys + i;
        char** valuePtr = (char**) map->values + i;
        // ternary is to protect from UB with nullptr
        stdStringMap.emplace(std::string(*keyPtr ? *keyPtr : ""), std::string(*valuePtr ? *valuePtr : ""));
    }
    PowsyblCaller::get()->callJava<>(::freeStringMap, map);
    return stdStringMap;
}

std::unordered_map<std::string, std::vector<std::string>> convertStringArrayMapStructToUnorderedMap(string_array_map* map) {
    std::unordered_map<std::string, std::vector<std::string>> stdStringArrayMap;
    stdStringArrayMap.reserve(map->length);
    for (int i = 0; i < map->length; i++) {
        char** keyPtr = (char**) map->keys + i;
        array* valuePtr = map->values + i;
        stdStringArrayMap.emplace(std::string(*keyPtr ? *keyPtr : ""), toVector<std::string>(valuePtr));
    }
    PowsyblCaller::get()->callJava<>(::freeStringArrayMap, map);
    return stdStringArrayMap;
}

char* copyStringToCharPtr(const std::string& str) {
    char* c = new char[str.size() + 1];
    str.copy(c, str.size());
    c[str.size()] = '\0';
    return c;
}

char** copyVectorStringToCharPtrPtr(const std::vector<std::string>& strings) {
    char** charPtrPtr = new char*[strings.size()];
    for (int i = 0; i < strings.size(); i++) {
        charPtrPtr[i] = copyStringToCharPtr(strings[i]);
    }
    return charPtrPtr;
}

int* copyVectorInt(const std::vector<int>& ints) {
    int* intPtr = new int[ints.size()];
    std::copy(ints.begin(), ints.end(), intPtr);
    return intPtr;
}

double* copyVectorDouble(const std::vector<double>& doubles) {
    double* doublePtr = new double[doubles.size()];
    std::copy(doubles.begin(), doubles.end(), doublePtr);
    return doublePtr;
}

void deleteCharPtrPtr(char** charPtrPtr, int length) {
    for (int i = 0; i < length; i++) {
        delete[] charPtrPtr[i];
    }
    delete[] charPtrPtr;
}

void freeCString(char* str) {
    PowsyblCaller::get()->callJava<>(::freeString, str);
}

//copies to string and frees memory allocated by java
std::string toString(char* cstring) {
    std::string res = cstring;
    freeCString(cstring);
    return res;
}

void copyCharPtrPtrToVector(char** src, int count, std::vector<std::string>& dest) {
    dest.clear();
    std::copy(src, src + count, std::back_inserter(dest));
}

void deleteLoadFlowParameters(loadflow_parameters* ptr) {
    pypowsybl::deleteCharPtrPtr(ptr->countries_to_balance, ptr->countries_to_balance_count);
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_keys, ptr->provider_parameters.provider_parameters_keys_count);
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_values, ptr->provider_parameters.provider_parameters_values_count);
}

void providerParametersToCStruct(provider_parameters& providerParams, std::vector<std::string> const& provider_parameters_keys,
  std::vector<std::string> const& provider_parameters_values) {
     providerParams.provider_parameters_keys = pypowsybl::copyVectorStringToCharPtrPtr(provider_parameters_keys);
     providerParams.provider_parameters_keys_count = provider_parameters_keys.size();
     providerParams.provider_parameters_values = pypowsybl::copyVectorStringToCharPtrPtr(provider_parameters_values);
     providerParams.provider_parameters_values_count = provider_parameters_values.size();

}

void providerParametersFromCStruct(provider_parameters& providerParams, std::vector<std::string>& provider_parameters_keys,
  std::vector<std::string>& provider_parameters_values) {
     copyCharPtrPtrToVector(providerParams.provider_parameters_keys, providerParams.provider_parameters_keys_count, provider_parameters_keys);
     copyCharPtrPtrToVector(providerParams.provider_parameters_values, providerParams.provider_parameters_values_count, provider_parameters_values);
}

std::vector<std::vector<std::string>> arrayToStringVectorVector(array nestedStringVector) {
    std::vector<std::vector<std::string>> mainList;
    for (int i = 0; i < nestedStringVector.length; i++) {
        std::vector<std::string> subList;
        array value = *((array*) nestedStringVector.ptr + i);
        for (int j = 0; j < value.length; j++) {
            char* subValue = *((char**) value.ptr + j);
            subList.push_back(std::string(subValue));
        }
        mainList.push_back(subList);
    }
    return mainList;
}

array stringVectorVectorToArray(std::vector<std::vector<std::string>> const& nestedStringVector) {
    array mainArray;
    array* mainPtr = new array[nestedStringVector.size()];
    mainArray.length = nestedStringVector.size();
    for (int i=0; i < nestedStringVector.size(); ++i) {
        mainPtr[i].ptr = copyVectorStringToCharPtrPtr(nestedStringVector[i]);
        mainPtr[i].length =  nestedStringVector[i].size();
    }
    mainArray.ptr = mainPtr;
    return mainArray;
}

void freeStringListListArray(array mainArray) {
    for (int i=0; i < mainArray.length; ++i) {
        array* subArray = (array*) mainArray.ptr;
        deleteCharPtrPtr((char**) subArray[i].ptr, subArray[i].length);
    }
    delete[] mainArray.ptr;
}

LoadFlowParameters::LoadFlowParameters() {
}

LoadFlowParameters::LoadFlowParameters(loadflow_parameters* src) {
    voltage_init_mode = static_cast<VoltageInitMode>(src->voltage_init_mode);
    transformer_voltage_control_on = (bool) src->transformer_voltage_control_on;
    use_reactive_limits = (bool) src->use_reactive_limits;
    phase_shifter_regulation_on = (bool) src->phase_shifter_regulation_on;
    twt_split_shunt_admittance = (bool) src->twt_split_shunt_admittance;
    shunt_compensator_voltage_control_on = (bool) src->shunt_compensator_voltage_control_on;
    read_slack_bus = (bool) src->read_slack_bus;
    write_slack_bus = (bool) src->write_slack_bus;
    distributed_slack = (bool) src->distributed_slack;
    balance_type = static_cast<BalanceType>(src->balance_type);
    dc_use_transformer_ratio = (bool) src->dc_use_transformer_ratio;
    component_mode = static_cast<ComponentMode>(src->component_mode);
    hvdc_ac_emulation = (bool) src->hvdc_ac_emulation;
    dc_power_factor = (double) src->dc_power_factor;
    dc = (bool) src ->dc;
    copyCharPtrPtrToVector(src->countries_to_balance, src->countries_to_balance_count, countries_to_balance);
    providerParametersFromCStruct(src->provider_parameters, provider_parameters_keys, provider_parameters_values);
}

void LoadFlowParameters::load_to_c_struct(loadflow_parameters& res) const {
    res.voltage_init_mode = voltage_init_mode;
    res.transformer_voltage_control_on = (unsigned char) transformer_voltage_control_on;
    res.use_reactive_limits = (unsigned char) use_reactive_limits;
    res.phase_shifter_regulation_on = (unsigned char) phase_shifter_regulation_on;
    res.twt_split_shunt_admittance = (unsigned char) twt_split_shunt_admittance;
    res.shunt_compensator_voltage_control_on = (unsigned char) shunt_compensator_voltage_control_on;
    res.read_slack_bus = (unsigned char) read_slack_bus;
    res.write_slack_bus = (unsigned char) write_slack_bus;
    res.distributed_slack = (unsigned char) distributed_slack;
    res.balance_type = balance_type;
    res.dc_use_transformer_ratio = (unsigned char) dc_use_transformer_ratio;
    res.countries_to_balance = pypowsybl::copyVectorStringToCharPtrPtr(countries_to_balance);
    res.countries_to_balance_count = countries_to_balance.size();
    res.component_mode = component_mode;
    res.hvdc_ac_emulation = (unsigned char) hvdc_ac_emulation;
    res.dc_power_factor = dc_power_factor;
    res.dc = dc;
    providerParametersToCStruct(res.provider_parameters, provider_parameters_keys, provider_parameters_values);
}

std::shared_ptr<loadflow_parameters> LoadFlowParameters::to_c_struct() const {
    loadflow_parameters* res = new loadflow_parameters();
    load_to_c_struct(*res);
    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<loadflow_parameters>(res, [](loadflow_parameters* ptr){
        deleteLoadFlowParameters(ptr);
        delete ptr;
    });
}

void deleteSensitivityAnalysisParameters(sensitivity_analysis_parameters* ptr) {
    deleteLoadFlowParameters(&ptr->loadflow_parameters);
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_keys, ptr->provider_parameters.provider_parameters_keys_count);
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_values, ptr->provider_parameters.provider_parameters_values_count);
}

RaoParameters::RaoParameters(rao_parameters* src) {
    objective_function_type = static_cast<ObjectiveFunctionType>(src->objective_function_type);
    enforce_curative_security = (bool) src->enforce_curative_security;

    // range action optimization parameters
    pst_ra_min_impact_threshold = src->pst_ra_min_impact_threshold;
    hvdc_ra_min_impact_threshold = src->hvdc_ra_min_impact_threshold;
    injection_ra_min_impact_threshold = src->injection_ra_min_impact_threshold;

    // topo optimization parameters
    relative_min_impact_threshold = src->relative_min_impact_threshold;
    absolute_min_impact_threshold = src->absolute_min_impact_threshold;

    // Not optimized cnec parameters
    do_not_optimize_curative_cnecs_for_tsos_without_cras = (bool) src->do_not_optimize_curative_cnecs_for_tsos_without_cras;

    providerParametersFromCStruct(src->provider_parameters, provider_parameters_keys, provider_parameters_values);

    // Fast rao extension
    fast_rao_ext = (bool) src->fast_rao_ext;
    if (fast_rao_ext) {
      number_of_cnecs_to_add = src->number_of_cnecs_to_add;
      add_unsecure_cnecs = (bool) src->add_unsecure_cnecs;
      margin_limit = src->margin_limit;
    }

    search_tree_parameters_ext = (bool) src->search_tree_parameters;
    if (search_tree_parameters_ext) {
      curative_min_obj_improvement = src->curative_min_obj_improvement;

      solver = static_cast<Solver>(src->solver);
      relative_mip_gap = src->relative_mip_gap;
      if (src->solver_specific_parameters != nullptr) {
         solver_specific_parameters = toString(src->solver_specific_parameters);
      }

      max_mip_iterations = src->max_mip_iterations;
      pst_sensitivity_threshold = src->pst_sensitivity_threshold;
      hvdc_sensitivity_threshold = src->hvdc_sensitivity_threshold;
      injection_ra_sensitivity_threshold = src->injection_ra_sensitivity_threshold;
      pst_model = static_cast<PstModel>(src->pst_model);
      ra_range_shrinking = static_cast<RaRangeShrinking>(src->ra_range_shrinking);

      max_preventive_search_tree_depth = src->max_preventive_search_tree_depth;
      max_curative_search_tree_depth = src->max_curative_search_tree_depth;
      // Missing predefinedCombinations (list of list of string..)
      predefined_combinations = arrayToStringVectorVector(src->predefined_combinations);

      skip_actions_far_from_most_limiting_element = (bool) src->skip_actions_far_from_most_limiting_element;
      max_number_of_boundaries_for_skipping_actions = src->max_number_of_boundaries_for_skipping_actions;

      // Multithreading parameters
      available_cpus = src->available_cpus;

      // Second preventive rao parameters
      execution_condition = static_cast<ExecutionCondition>(src->execution_condition);
      hint_from_first_preventive_rao = (bool) src->hint_from_first_preventive_rao;

      // Load flow and sensitivity parameters
      load_flow_provider = toString(src->load_flow_provider);
      sensitivity_provider = toString(src->sensitivity_provider);
      sensitivity_failure_overcost = src->sensitivity_failure_overcost;

      sensitivity_parameters = SensitivityAnalysisParameters(src->sensitivity_parameters);
    }
}

void RaoParameters::load_to_c_struct(rao_parameters& res) const {
    res.objective_function_type = objective_function_type;
    res.enforce_curative_security = enforce_curative_security;

    // range action optimization parameters
    res.pst_ra_min_impact_threshold = pst_ra_min_impact_threshold;
    res.hvdc_ra_min_impact_threshold = hvdc_ra_min_impact_threshold;
    res.injection_ra_min_impact_threshold = injection_ra_min_impact_threshold;

    // topo optimization parameters
    res.relative_min_impact_threshold = relative_min_impact_threshold;
    res.absolute_min_impact_threshold = absolute_min_impact_threshold;

    // Not optimized cnec parameters
    res.do_not_optimize_curative_cnecs_for_tsos_without_cras = do_not_optimize_curative_cnecs_for_tsos_without_cras;

    providerParametersToCStruct(res.provider_parameters, provider_parameters_keys, provider_parameters_values);

    res.search_tree_parameters = search_tree_parameters_ext;
    if (res.search_tree_parameters) {
      res.curative_min_obj_improvement = curative_min_obj_improvement;
      res.solver = int(solver);
      res.relative_mip_gap = relative_mip_gap;
      res.solver_specific_parameters = copyStringToCharPtr(solver_specific_parameters);

      res.max_mip_iterations = max_mip_iterations;
      res.pst_sensitivity_threshold = pst_sensitivity_threshold;
      res.hvdc_sensitivity_threshold = hvdc_sensitivity_threshold;
      res.injection_ra_sensitivity_threshold = injection_ra_sensitivity_threshold;
      res.pst_model = int(pst_model);
      res.ra_range_shrinking = int(ra_range_shrinking);

      res.max_preventive_search_tree_depth = max_preventive_search_tree_depth;
      res.max_curative_search_tree_depth = max_curative_search_tree_depth;
      res.predefined_combinations = stringVectorVectorToArray(predefined_combinations);
      res.skip_actions_far_from_most_limiting_element = skip_actions_far_from_most_limiting_element;
      res.max_number_of_boundaries_for_skipping_actions = max_number_of_boundaries_for_skipping_actions;

      // Multithreading parameters
      res.available_cpus = available_cpus;

      // Second preventive rao parameters
      res.execution_condition = int(execution_condition);
      res.hint_from_first_preventive_rao = hint_from_first_preventive_rao;

      // Load flow and sensitivity parameters
      res.load_flow_provider = copyStringToCharPtr(load_flow_provider);
      res.sensitivity_provider = copyStringToCharPtr(sensitivity_provider);
      res.sensitivity_parameters = new sensitivity_analysis_parameters();
      sensitivity_parameters.load_to_c_struct(*(res.sensitivity_parameters));
      res.sensitivity_failure_overcost = sensitivity_failure_overcost;
    }
    // Fast rao extension
    res.fast_rao_ext = fast_rao_ext;
    if (res.fast_rao_ext) {
      res.number_of_cnecs_to_add = number_of_cnecs_to_add;
      res.add_unsecure_cnecs = add_unsecure_cnecs;
      res.margin_limit = margin_limit;
    }
}

std::shared_ptr<rao_parameters> RaoParameters::to_c_struct() const {
    rao_parameters* res = new rao_parameters();
    load_to_c_struct(*res);
    return std::shared_ptr<rao_parameters>(res, [](rao_parameters* ptr){
        if ((bool) ptr->search_tree_parameters) {
          deleteSensitivityAnalysisParameters(ptr->sensitivity_parameters);
          freeStringListListArray(ptr->predefined_combinations);
          delete ptr->load_flow_provider;
          delete ptr->sensitivity_provider;
        }
        pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_keys, ptr->provider_parameters.provider_parameters_keys_count);
        pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_values, ptr->provider_parameters.provider_parameters_values_count);
        delete ptr;
    });
}

void deleteLoadFlowValidationParameters(loadflow_validation_parameters* ptr) {
    deleteLoadFlowParameters(&ptr->loadflow_parameters);
}

LoadFlowValidationParameters::LoadFlowValidationParameters(loadflow_validation_parameters* src):
    loadflow_parameters(&src->loadflow_parameters)
{
    threshold = (double) src->threshold;
    verbose = (bool) src->verbose;
    loadflow_name = toString(src->loadflow_name);
    epsilon_x = (double) src->epsilon_x;
    apply_reactance_correction = (bool) src->apply_reactance_correction;
    ok_missing_values = (bool) src->ok_missing_values;
    no_requirement_if_reactive_bound_inversion = (bool) src->no_requirement_if_reactive_bound_inversion;
    compare_results = (bool) src->compare_results;
    check_main_component_only = (bool) src->check_main_component_only;
    no_requirement_if_setpoint_outside_power_bounds = (bool) src->no_requirement_if_setpoint_outside_power_bounds;
}

void LoadFlowValidationParameters::load_to_c_struct(loadflow_validation_parameters& res) const {
    res.threshold = threshold;
    res.verbose = (unsigned char) verbose;
    res.loadflow_name = copyStringToCharPtr(loadflow_name);
    res.epsilon_x = epsilon_x;
    res.apply_reactance_correction = (unsigned char) apply_reactance_correction;
    res.ok_missing_values = (unsigned char) ok_missing_values;
    res.no_requirement_if_reactive_bound_inversion = (unsigned char) no_requirement_if_reactive_bound_inversion;
    res.compare_results = (unsigned char) compare_results;
    res.check_main_component_only = (unsigned char) check_main_component_only;
    res.no_requirement_if_setpoint_outside_power_bounds = (unsigned char) no_requirement_if_setpoint_outside_power_bounds;
}

std::shared_ptr<loadflow_validation_parameters> LoadFlowValidationParameters::to_c_struct() const {
    loadflow_validation_parameters* res = new loadflow_validation_parameters();
    loadflow_parameters.load_to_c_struct(res->loadflow_parameters);
    load_to_c_struct(*res);
    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<loadflow_validation_parameters>(res, [](loadflow_validation_parameters* ptr){
        deleteLoadFlowValidationParameters(ptr);
        delete ptr;
    });
}

void deleteSecurityAnalysisParameters(security_analysis_parameters* ptr) {
    deleteLoadFlowParameters(&ptr->loadflow_parameters);
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_keys, ptr->provider_parameters.provider_parameters_keys_count);
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_values, ptr->provider_parameters.provider_parameters_values_count);
}

SecurityAnalysisParameters::SecurityAnalysisParameters(security_analysis_parameters* src):
    loadflow_parameters(&src->loadflow_parameters)
{
    flow_proportional_threshold = (double) src->flow_proportional_threshold;
    low_voltage_proportional_threshold = (double) src->low_voltage_proportional_threshold;
    low_voltage_absolute_threshold = (double) src->low_voltage_absolute_threshold;
    high_voltage_proportional_threshold = (double) src->high_voltage_proportional_threshold;
    high_voltage_absolute_threshold = (double) src->high_voltage_absolute_threshold;
    monitored_element_power_modification_threshold = (double) src->monitored_element_power_modification_threshold;
    monitored_element_voltage_modification_absolute_threshold = (double) src->monitored_element_voltage_modification_absolute_threshold;
    monitored_element_voltage_modification_proportional_threshold = (double) src->monitored_element_voltage_modification_proportional_threshold;
    providerParametersFromCStruct(src->provider_parameters, provider_parameters_keys, provider_parameters_values);
}

std::shared_ptr<security_analysis_parameters> SecurityAnalysisParameters::to_c_struct() const {
    security_analysis_parameters* res = new security_analysis_parameters();
    loadflow_parameters.load_to_c_struct(res->loadflow_parameters);
    res->flow_proportional_threshold = (double) flow_proportional_threshold;
    res->low_voltage_proportional_threshold = (double) low_voltage_proportional_threshold;
    res->low_voltage_absolute_threshold = (double) low_voltage_absolute_threshold;
    res->high_voltage_proportional_threshold = (double) high_voltage_proportional_threshold;
    res->high_voltage_absolute_threshold = (double) high_voltage_absolute_threshold;
    res->monitored_element_power_modification_threshold = (double) monitored_element_power_modification_threshold;
    res->monitored_element_voltage_modification_absolute_threshold = (double) monitored_element_voltage_modification_absolute_threshold;
    res->monitored_element_voltage_modification_proportional_threshold = (double) monitored_element_voltage_modification_proportional_threshold;

    providerParametersToCStruct(res->provider_parameters, provider_parameters_keys, provider_parameters_values);
    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<security_analysis_parameters>(res, [](security_analysis_parameters* ptr){
        deleteSecurityAnalysisParameters(ptr);
        delete ptr;
    });
}

SensitivityAnalysisParameters::SensitivityAnalysisParameters() {
}

SensitivityAnalysisParameters::SensitivityAnalysisParameters(sensitivity_analysis_parameters* src):
    flow_flow_sensitivity_value_threshold(src->flow_flow_sensitivity_value_threshold),
    voltage_voltage_sensitivity_value_threshold(src->voltage_voltage_sensitivity_value_threshold),
    flow_voltage_sensitivity_value_threshold(src->flow_voltage_sensitivity_value_threshold),
    angle_flow_sensitivity_value_threshold(src->angle_flow_sensitivity_value_threshold),
    loadflow_parameters(&src->loadflow_parameters)
{
    providerParametersFromCStruct(src->provider_parameters, provider_parameters_keys, provider_parameters_values);
}

std::shared_ptr<sensitivity_analysis_parameters> SensitivityAnalysisParameters::to_c_struct() const {
    sensitivity_analysis_parameters* res = new sensitivity_analysis_parameters();
    load_to_c_struct(*res);
    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<sensitivity_analysis_parameters>(res, [](sensitivity_analysis_parameters* ptr){
        deleteSensitivityAnalysisParameters(ptr);
        delete ptr;
    });
}

void SensitivityAnalysisParameters::load_to_c_struct(sensitivity_analysis_parameters& params) const {
    params.flow_flow_sensitivity_value_threshold = flow_flow_sensitivity_value_threshold;
    params.voltage_voltage_sensitivity_value_threshold = voltage_voltage_sensitivity_value_threshold;
    params.flow_voltage_sensitivity_value_threshold = flow_voltage_sensitivity_value_threshold;
    params.angle_flow_sensitivity_value_threshold = angle_flow_sensitivity_value_threshold;
    loadflow_parameters.load_to_c_struct(params.loadflow_parameters);
    providerParametersToCStruct(params.provider_parameters, provider_parameters_keys, provider_parameters_values);
}

void deleteDynamicSimulationParameters(dynamic_simulation_parameters* ptr) {
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_keys, ptr->provider_parameters.provider_parameters_keys_count);
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_values, ptr->provider_parameters.provider_parameters_values_count);
}

DynamicSimulationParameters::DynamicSimulationParameters(dynamic_simulation_parameters* src) {
    start_time = (double) src->start_time;
    stop_time = (double) src->stop_time;
    providerParametersFromCStruct(src->provider_parameters, provider_parameters_keys, provider_parameters_values);
}

std::shared_ptr<dynamic_simulation_parameters> DynamicSimulationParameters::to_c_struct() const {
    dynamic_simulation_parameters* res = new dynamic_simulation_parameters();
    res->start_time = (double) start_time;
    res->stop_time = (double) stop_time;
    providerParametersToCStruct(res->provider_parameters, provider_parameters_keys, provider_parameters_values);
    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<dynamic_simulation_parameters>(res, [](dynamic_simulation_parameters* ptr){
        deleteDynamicSimulationParameters(ptr);
        delete ptr;
    });
}

FlowDecompositionParameters::FlowDecompositionParameters(flow_decomposition_parameters* src) {
    enable_losses_compensation = (bool) src->enable_losses_compensation;
    losses_compensation_epsilon = (float) src->losses_compensation_epsilon;
    sensitivity_epsilon = (float) src->sensitivity_epsilon;
    rescale_mode = static_cast<RescaleMode>(src->rescale_mode);
    dc_fallback_enabled_after_ac_divergence = (bool) src->dc_fallback_enabled_after_ac_divergence;
    sensitivity_variable_batch_size = (int) src->sensitivity_variable_batch_size;
}

std::shared_ptr<flow_decomposition_parameters> FlowDecompositionParameters::to_c_struct() const {
    flow_decomposition_parameters* res = new flow_decomposition_parameters();
    res->enable_losses_compensation = (unsigned char) enable_losses_compensation;
    res->losses_compensation_epsilon = losses_compensation_epsilon;
    res->sensitivity_epsilon = sensitivity_epsilon;
    res->rescale_mode = (int) rescale_mode;
    res->dc_fallback_enabled_after_ac_divergence = (unsigned char) dc_fallback_enabled_after_ac_divergence;
    res->sensitivity_variable_batch_size = (int) sensitivity_variable_batch_size;
    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<flow_decomposition_parameters>(res, [](flow_decomposition_parameters* ptr){
        delete ptr;
    });
}

void setJavaLibraryPath(const std::string& javaLibraryPath) {
    PowsyblCaller::get()->callJava<>(::setJavaLibraryPath, (char*) javaLibraryPath.data());
}

void logMaxMemory() {
    PowsyblCaller::get()->callJava<>(::logMaxMemory);
}

void setConfigRead(bool configRead) {
    PowsyblCaller::get()->callJava<>(::setConfigRead, configRead);
}

void setDefaultLoadFlowProvider(const std::string& loadFlowProvider) {
    PowsyblCaller::get()->callJava<>(::setDefaultLoadFlowProvider, (char*) loadFlowProvider.data());
}

void setDefaultSecurityAnalysisProvider(const std::string& securityAnalysisProvider) {
    PowsyblCaller::get()->callJava<>(::setDefaultSecurityAnalysisProvider, (char*) securityAnalysisProvider.data());
}

void setDefaultSensitivityAnalysisProvider(const std::string& sensitivityAnalysisProvider) {
    PowsyblCaller::get()->callJava<>(::setDefaultSensitivityAnalysisProvider, (char*) sensitivityAnalysisProvider.data());
}

std::string getDefaultLoadFlowProvider() {
    return toString(PowsyblCaller::get()->callJava<char*>(::getDefaultLoadFlowProvider));
}

std::string getDefaultSecurityAnalysisProvider() {
    return toString(PowsyblCaller::get()->callJava<char*>(::getDefaultSecurityAnalysisProvider));
}

std::string getDefaultSensitivityAnalysisProvider() {
    return toString(PowsyblCaller::get()->callJava<char*>(::getDefaultSensitivityAnalysisProvider));
}

bool isConfigRead() {
    return PowsyblCaller::get()->callJava<bool>(::isConfigRead);
}

std::string getVersionTable() {
    return toString(PowsyblCaller::get()->callJava<char*>(::getVersionTable));
}

JavaHandle createNetwork(const std::string& name, const std::string& id, bool allowVariantMultiThreadAccess) {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createNetwork, (char*) name.data(), (char*) id.data(), allowVariantMultiThreadAccess);
}

std::vector<void*> objectHandleVectorToPtrs(std::vector<JavaHandle>& handles) {
    std::vector<void*> handlePtrs;
    handlePtrs.reserve(handles.size());
    for (auto & i : handles) {
        void* ptr = i;
        handlePtrs.push_back(ptr);
    }
    return handlePtrs;
}

JavaHandle merge(std::vector<JavaHandle>& networks) {
    int networkCount = networks.size();
    std::vector<void*> networksPtrs = objectHandleVectorToPtrs(networks);
    return PowsyblCaller::get()->callJava<JavaHandle>(::merge, (void**) networksPtrs.data(), networkCount);
}

JavaHandle getSubNetwork(const JavaHandle& network, const std::string& subNetworkId) {
    return PowsyblCaller::get()->callJava<JavaHandle>(::getSubNetwork, network, (char*) subNetworkId.data());
}

JavaHandle detachSubNetwork(const JavaHandle& subNetwork) {
    return PowsyblCaller::get()->callJava<JavaHandle>(::detachSubNetwork, subNetwork);
}

JavaHandle flatten(const JavaHandle& network) {
    return PowsyblCaller::get()->callJava<JavaHandle>(::flatten, network);
}

void applySolvedValues(const JavaHandle& network) {
    PowsyblCaller::get()->callJava(::applySolvedValues, network);
}

void applySolvedTapPositionAndSolvedSectionCount(const JavaHandle& network) {
    PowsyblCaller::get()->callJava(::applySolvedTapPositionAndSolvedSectionCount, network);
}

std::vector<std::string> getNetworkImportFormats() {
    auto formatsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getNetworkImportFormats);
    ToStringVector formats(formatsArrayPtr);
    return formats.get();
}

std::vector<std::string> getNetworkExportFormats() {
    auto formatsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getNetworkExportFormats);
    ToStringVector formats(formatsArrayPtr);
    return formats.get();
}

std::vector<std::string> getNetworkImportPostProcessors() {
    auto postProcessorsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getNetworkImportPostProcessors);
    ToStringVector postProcessors(postProcessorsArrayPtr);
    return postProcessors.get();
}

std::vector<std::string> getNetworkImportSupportedExtensions() {
    auto supportedExtensionsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getNetworkImportSupportedExtensions);
    ToStringVector supportedExtensions(supportedExtensionsArrayPtr);
    return supportedExtensions.get();
}

std::vector<std::string> getLoadFlowProviderNames() {
    auto formatsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getLoadFlowProviderNames);
    ToStringVector formats(formatsArrayPtr);
    return formats.get();
}

std::vector<std::string> getSingleLineDiagramComponentLibraryNames() {
    auto formatsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getSingleLineDiagramComponentLibraryNames);
    ToStringVector formats(formatsArrayPtr);
    return formats.get();
}

std::vector<std::string> getSecurityAnalysisProviderNames() {
    auto formatsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getSecurityAnalysisProviderNames);
    ToStringVector formats(formatsArrayPtr);
    return formats.get();
}

std::vector<std::string> getSensitivityAnalysisProviderNames() {
    auto formatsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getSensitivityAnalysisProviderNames);
    ToStringVector formats(formatsArrayPtr);
    return formats.get();
}

SeriesArray* createImporterParametersSeriesArray(const std::string& format) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::createImporterParametersSeriesArray, (char*) format.data()));
}

SeriesArray* createExporterParametersSeriesArray(const std::string& format) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::createExporterParametersSeriesArray, (char*) format.data()));
}

std::shared_ptr<network_metadata> getNetworkMetadata(const JavaHandle& network) {
    network_metadata* attributes = PowsyblCaller::get()->callJava<network_metadata*>(::getNetworkMetadata, network);
    return std::shared_ptr<network_metadata>(attributes, [](network_metadata* ptr){
        PowsyblCaller::get()->callJava(::freeNetworkMetadata, ptr);
    });
}

void setNetworkCaseDate(const JavaHandle& network, double caseDate) {
    PowsyblCaller::get()->callJava<>(::setNetworkCaseDate, network, caseDate);
}

void setNetworkName(const JavaHandle& network, std::string& name) {
    PowsyblCaller::get()->callJava<>(::setNetworkName, network, (char*) name.c_str());
}

bool isNetworkLoadable(const std::string& file) {
    return PowsyblCaller::get()->callJava<bool>(::isNetworkLoadable, (char*) file.data());
}

JavaHandle loadNetwork(const std::string& file, const std::map<std::string, std::string>& parameters, const std::vector<std::string>& postProcessors,
                       JavaHandle* reportNode, bool allowVariantMultiThreadAccess) {
    std::vector<std::string> parameterNames;
    std::vector<std::string> parameterValues;
    parameterNames.reserve(parameters.size());
    parameterValues.reserve(parameters.size());
    for (std::pair<std::string, std::string> p : parameters) {
        parameterNames.push_back(p.first);
        parameterValues.push_back(p.second);
    }
    ToCharPtrPtr parameterNamesPtr(parameterNames);
    ToCharPtrPtr parameterValuesPtr(parameterValues);
    ToCharPtrPtr postProcessorsPtr(postProcessors);
    return PowsyblCaller::get()->callJava<JavaHandle>(::loadNetwork, (char*) file.data(), parameterNamesPtr.get(), parameterNames.size(),
                              parameterValuesPtr.get(), parameterValues.size(), postProcessorsPtr.get(), postProcessors.size(),
                              (reportNode == nullptr) ? nullptr : *reportNode, allowVariantMultiThreadAccess);
}

JavaHandle loadNetworkFromString(const std::string& fileName, const std::string& fileContent, const std::map<std::string, std::string>& parameters,
                                 const std::vector<std::string>& postProcessors, JavaHandle* reportNode, bool allowVariantMultiThreadAccess) {
    std::vector<std::string> parameterNames;
    std::vector<std::string> parameterValues;
    parameterNames.reserve(parameters.size());
    parameterValues.reserve(parameters.size());
    for (std::pair<std::string, std::string> p : parameters) {
        parameterNames.push_back(p.first);
        parameterValues.push_back(p.second);
    }
    ToCharPtrPtr parameterNamesPtr(parameterNames);
    ToCharPtrPtr parameterValuesPtr(parameterValues);
    ToCharPtrPtr postProcessorsPtr(postProcessors);
    return PowsyblCaller::get()->callJava<JavaHandle>(::loadNetworkFromString, (char*) fileName.data(), (char*) fileContent.data(),
                           parameterNamesPtr.get(), parameterNames.size(), parameterValuesPtr.get(), parameterValues.size(),
                           postProcessorsPtr.get(), postProcessors.size(), (reportNode == nullptr) ? nullptr : *reportNode,
                           allowVariantMultiThreadAccess);
}

void updateNetwork(const JavaHandle& network, const std::string& file, const std::map<std::string, std::string>& parameters,
                   const std::vector<std::string>& postProcessors, JavaHandle* reportNode) {
    std::vector<std::string> parameterNames;
    std::vector<std::string> parameterValues;
    parameterNames.reserve(parameters.size());
    parameterValues.reserve(parameters.size());
    for (std::pair<std::string, std::string> p : parameters) {
        parameterNames.push_back(p.first);
        parameterValues.push_back(p.second);
    }
    ToCharPtrPtr parameterNamesPtr(parameterNames);
    ToCharPtrPtr parameterValuesPtr(parameterValues);
    ToCharPtrPtr postProcessorsPtr(postProcessors);
    PowsyblCaller::get()->callJava(::updateNetwork, network, (char*) file.data(), parameterNamesPtr.get(),
                              parameterNames.size(), parameterValuesPtr.get(), parameterValues.size(), postProcessorsPtr.get(),
                              postProcessors.size(), (reportNode == nullptr) ? nullptr : *reportNode);
}


void saveNetwork(const JavaHandle& network, const std::string& file, const std::string& format, const std::map<std::string, std::string>& parameters, JavaHandle* reportNode) {
    std::vector<std::string> parameterNames;
    std::vector<std::string> parameterValues;
    parameterNames.reserve(parameters.size());
    parameterValues.reserve(parameters.size());
    for (std::pair<std::string, std::string> p : parameters) {
        parameterNames.push_back(p.first);
        parameterValues.push_back(p.second);
    }
    ToCharPtrPtr parameterNamesPtr(parameterNames);
    ToCharPtrPtr parameterValuesPtr(parameterValues);
    PowsyblCaller::get()->callJava(::saveNetwork, network, (char*) file.data(), (char*) format.data(), parameterNamesPtr.get(), parameterNames.size(),
                parameterValuesPtr.get(), parameterValues.size(), (reportNode == nullptr) ? nullptr : *reportNode);
}

std::string saveNetworkToString(const JavaHandle& network, const std::string& format, const std::map<std::string, std::string>& parameters, JavaHandle* reportNode) {
    std::vector<std::string> parameterNames;
    std::vector<std::string> parameterValues;
    parameterNames.reserve(parameters.size());
    parameterValues.reserve(parameters.size());
    for (std::pair<std::string, std::string> p : parameters) {
        parameterNames.push_back(p.first);
        parameterValues.push_back(p.second);
    }
    ToCharPtrPtr parameterNamesPtr(parameterNames);
    ToCharPtrPtr parameterValuesPtr(parameterValues);
    return toString(PowsyblCaller::get()->callJava<char*>(::saveNetworkToString, network, (char*) format.data(), parameterNamesPtr.get(), parameterNames.size(),
             parameterValuesPtr.get(), parameterValues.size(), (reportNode == nullptr) ? nullptr : *reportNode));
}

void reduceNetwork(const JavaHandle& network, double v_min, double v_max, const std::vector<std::string>& ids,
                   const std::vector<std::string>& vls, const std::vector<int>& depths, bool withBoundaryLines) {
    ToCharPtrPtr elementIdPtr(ids);
    ToCharPtrPtr vlsPtr(vls);
    ToIntPtr depthsPtr(depths);
    PowsyblCaller::get()->callJava(::reduceNetwork, network, v_min, v_max, elementIdPtr.get(), ids.size(), vlsPtr.get(), vls.size(), depthsPtr.get(), depths.size(), withBoundaryLines);
}

bool updateSwitchPosition(const JavaHandle& network, const std::string& id, bool open) {
    return PowsyblCaller::get()->callJava<bool>(::updateSwitchPosition, network, (char*) id.data(), open);
}

bool updateDcSwitchPosition(const JavaHandle& network, const std::string& id, bool open) {
    return PowsyblCaller::get()->callJava<bool>(::updateDcSwitchPosition, network, (char*) id.data(), open);
}

bool updateConnectableStatus(const JavaHandle& network, const std::string& id, bool connected,
                             bool allowDisconnectors, bool allowFictitious) {
    return PowsyblCaller::get()->callJava<bool>(::updateConnectableStatus, network, (char*) id.data(), connected,
        allowDisconnectors, allowFictitious);
}

std::vector<std::string> getNetworkElementsIds(const JavaHandle& network, element_type elementType, const std::vector<double>& nominalVoltages,
                                               const std::vector<std::string>& countries, bool mainCc, bool mainSc,
                                               bool notConnectedToSameBusAtBothSides) {
    ToDoublePtr nominalVoltagePtr(nominalVoltages);
    ToCharPtrPtr countryPtr(countries);
    auto elementsIdsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getNetworkElementsIds, network, elementType,
                                                       nominalVoltagePtr.get(), nominalVoltages.size(),
                                                       countryPtr.get(), countries.size(), mainCc, mainSc,
                                                       notConnectedToSameBusAtBothSides);
    ToStringVector elementsIds(elementsIdsArrayPtr);
    return elementsIds.get();
}

LoadFlowParameters* createLoadFlowParameters() {
    loadflow_parameters* parameters_ptr = PowsyblCaller::get()->callJava<loadflow_parameters*>(::createLoadFlowParameters);
    auto parameters = std::shared_ptr<loadflow_parameters>(parameters_ptr, [](loadflow_parameters* ptr){
       //Memory has been allocated on java side, we need to clean it up on java side
       PowsyblCaller::get()->callJava(::freeLoadFlowParameters, ptr);
    });
    return new LoadFlowParameters(parameters.get());
}

RaoParameters* createRaoParameters() {
    rao_parameters* parameters_ptr = PowsyblCaller::get()->callJava<rao_parameters*>(::createRaoParameters);
    auto parameters = std::shared_ptr<rao_parameters>(parameters_ptr, [](rao_parameters* ptr){
        //Memory has been allocated on java side, we need to clean it up on java side
        PowsyblCaller::get()->callJava(::freeRaoParameters, ptr);
    });
    auto v = new RaoParameters(parameters.get());
    return v;
}

LoadFlowValidationParameters* createValidationConfig() {
    loadflow_validation_parameters* parameters_ptr = PowsyblCaller::get()->callJava<loadflow_validation_parameters*>(::createValidationConfig);
    auto parameters = std::shared_ptr<loadflow_validation_parameters>(parameters_ptr, [](loadflow_validation_parameters* ptr){
       //Memory has been allocated on java side, we need to clean it up on java side
       PowsyblCaller::get()->callJava(::freeValidationConfig, ptr);
    });
    return new LoadFlowValidationParameters(parameters.get());
}


SecurityAnalysisParameters* createSecurityAnalysisParameters() {
    security_analysis_parameters* parameters_ptr = PowsyblCaller::get()->callJava<security_analysis_parameters*>(::createSecurityAnalysisParameters);
    auto parameters = std::shared_ptr<security_analysis_parameters>(parameters_ptr, [](security_analysis_parameters* ptr){
        PowsyblCaller::get()->callJava(::freeSecurityAnalysisParameters, ptr);
    });
    return new SecurityAnalysisParameters(parameters.get());
}

SensitivityAnalysisParameters* createSensitivityAnalysisParameters() {
    sensitivity_analysis_parameters* parameters_ptr = PowsyblCaller::get()->callJava<sensitivity_analysis_parameters*>(::createSensitivityAnalysisParameters);
    return createSensitivityAnalysisParametersFromCStruct(parameters_ptr);
}

SensitivityAnalysisParameters* createSensitivityAnalysisParametersFromCStruct(sensitivity_analysis_parameters* parameters_ptr) {
    auto parameters = std::shared_ptr<sensitivity_analysis_parameters>(parameters_ptr, [](sensitivity_analysis_parameters* ptr){
        PowsyblCaller::get()->callJava(::freeSensitivityAnalysisParameters, ptr);
    });
    return new SensitivityAnalysisParameters(parameters.get());
}

DynamicSimulationParameters* createDynamicSimulationParameters() {
    dynamic_simulation_parameters* parameters_ptr = PowsyblCaller::get()->callJava<dynamic_simulation_parameters*>(::createDynamicSimulationParameters);
    auto parameters = std::shared_ptr<dynamic_simulation_parameters>(parameters_ptr, [](dynamic_simulation_parameters* ptr){
        PowsyblCaller::get()->callJava(::freeDynamicSimulationParameters, ptr);
    });
    return new DynamicSimulationParameters(parameters.get());
}

bool checkLoadFlowParameters(const LoadFlowParameters& parameters, const std::string& provider, JavaHandle* reportNode) {
    auto c_parameters = parameters.to_c_struct();
    return PowsyblCaller::get()->callJava<bool>(::checkLoadFlowParameters, c_parameters.get(), (char *) provider.data(), (reportNode == nullptr) ? nullptr : *reportNode);
}

LoadFlowComponentResultArray* runLoadFlow(const JavaHandle& network, const LoadFlowParameters& parameters,
                                          const std::string& provider, JavaHandle* reportNode) {
    auto c_parameters = parameters.to_c_struct();
    return new LoadFlowComponentResultArray(
            PowsyblCaller::get()->callJava<array*>(::runLoadFlow, network, c_parameters.get(), (char *) provider.data(), (reportNode == nullptr) ? nullptr : *reportNode));
}

SeriesArray* runLoadFlowValidation(const JavaHandle& network, validation_type validationType, const LoadFlowValidationParameters& loadflow_validation_parameters) {
    auto c_validation_parameters = loadflow_validation_parameters.to_c_struct();
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::runLoadFlowValidation, network, validationType, c_validation_parameters.get()));
}

void writeSingleLineDiagramSvg(const JavaHandle& network, const std::string& containerId, const std::string& svgFile, const std::string& metadataFile, const SldParameters& parameters, dataframe* labels, dataframe* feeders_info, dataframe* styles) {
    auto c_parameters = parameters.to_c_struct();
    PowsyblCaller::get()->callJava(::writeSingleLineDiagramSvg, network, (char*) containerId.data(), (char*) svgFile.data(), (char*) metadataFile.data(), c_parameters.get(), labels, feeders_info, styles);
}

void writeMatrixMultiSubstationSingleLineDiagramSvg(const JavaHandle& network, const std::vector<std::vector<std::string>>& matrixIds, const std::string& svgFile, const std::string& metadataFile, const SldParameters& parameters, dataframe* labels, dataframe* feeders_info, dataframe* styles) {
    auto c_parameters = parameters.to_c_struct();
    int nbRows = matrixIds.size();
    std::vector<std::string> substationIds;
    for (int row = 0; row < nbRows; ++row) {
        const std::vector<std::string>& colIds = matrixIds[row];
        for (int col = 0; col < matrixIds[row].size(); ++col) {
            substationIds.push_back(colIds[col]);
        }
    }
    ToCharPtrPtr substationIdPtr(substationIds);
    PowsyblCaller::get()->callJava(::writeMatrixMultiSubstationSingleLineDiagramSvg, network, substationIdPtr.get(), substationIds.size(), nbRows, (char*) svgFile.data(), (char*) metadataFile.data(), c_parameters.get(), labels, feeders_info, styles);
}

std::string getSingleLineDiagramSvg(const JavaHandle& network, const std::string& containerId) {
    return toString(PowsyblCaller::get()->callJava<char*>(::getSingleLineDiagramSvg, network, (char*) containerId.data()));
}

std::vector<std::string> getSingleLineDiagramSvgAndMetadata(const JavaHandle& network, const std::string& containerId, const SldParameters& parameters, dataframe* labels, dataframe* feeders_info, dataframe* styles) {
    auto c_parameters = parameters.to_c_struct();
    auto svgAndMetadataArrayPtr = PowsyblCaller::get()->callJava<array*>(::getSingleLineDiagramSvgAndMetadata, network, (char*) containerId.data(), c_parameters.get(), labels, feeders_info, styles);
    ToStringVector svgAndMetadata(svgAndMetadataArrayPtr);
    return svgAndMetadata.get();
}

std::vector<std::string> getMatrixMultiSubstationSvgAndMetadata(const JavaHandle& network, const std::vector<std::vector<std::string>>& matrixIds, const SldParameters& parameters, dataframe* labels, dataframe* feeders_info, dataframe* styles){
    auto c_parameters = parameters.to_c_struct();
    int nbRows = matrixIds.size();
    std::vector<std::string> substationIds;
    for (int row = 0; row < nbRows; ++row) {
        const std::vector<std::string>& colIds = matrixIds[row];
        for (int col = 0; col < matrixIds[row].size(); ++col) {
            substationIds.push_back(colIds[col]);
        }
    }
    ToCharPtrPtr substationIdPtr(substationIds);
    auto svgAndMetadataArrayPtr = PowsyblCaller::get()->callJava<array*>(::getMatrixMultiSubstationSvgAndMetadata, network, substationIdPtr.get(), substationIds.size(), nbRows, c_parameters.get(), labels, feeders_info, styles);
    ToStringVector svgAndMetadata(svgAndMetadataArrayPtr);
    return svgAndMetadata.get();
}

void writeNetworkAreaDiagramSvg(const JavaHandle& network, const std::string& svgFile, const std::string& metadataFile, const std::vector<std::string>& voltageLevelIds, int depth, double highNominalVoltageBound, double lowNominalVoltageBound, const NadParameters& parameters, dataframe* fixed_positions,
    dataframe* branch_labels, dataframe* three_wt_labels, dataframe* injections_labels, dataframe* bus_descriptions, dataframe* vl_descriptions, dataframe* bus_node_styles, dataframe* edge_styles, dataframe* three_wt_styles) {
    auto c_parameters = parameters.to_c_struct();
    ToCharPtrPtr voltageLevelIdPtr(voltageLevelIds);
    PowsyblCaller::get()->callJava(::writeNetworkAreaDiagramSvg, network, (char*) svgFile.data(), (char*) metadataFile.data(),
        voltageLevelIdPtr.get(), voltageLevelIds.size(), depth, highNominalVoltageBound, lowNominalVoltageBound, c_parameters.get(), fixed_positions, branch_labels, three_wt_labels, injections_labels, bus_descriptions, vl_descriptions, bus_node_styles, edge_styles, three_wt_styles);
}

std::string getNetworkAreaDiagramSvg(const JavaHandle& network, const std::vector<std::string>&  voltageLevelIds, int depth, double highNominalVoltageBound, double lowNominalVoltageBound, const NadParameters& parameters) {
    auto c_parameters = parameters.to_c_struct();
    ToCharPtrPtr voltageLevelIdPtr(voltageLevelIds);
    return toString(PowsyblCaller::get()->callJava<char*>(::getNetworkAreaDiagramSvg, network, voltageLevelIdPtr.get(), voltageLevelIds.size(), depth, highNominalVoltageBound, lowNominalVoltageBound, c_parameters.get()));
}

std::vector<std::string> getNetworkAreaDiagramSvgAndMetadata(const JavaHandle& network, const std::vector<std::string>&  voltageLevelIds, int depth, double highNominalVoltageBound, double lowNominalVoltageBound, const NadParameters& parameters, dataframe* fixed_positions,
    dataframe* branch_labels, dataframe* three_wt_labels, dataframe* injections_labels, dataframe* bus_descriptions, dataframe* vl_descriptions, dataframe* bus_node_styles, dataframe* edge_styles, dataframe* three_wt_styles) {
    auto c_parameters = parameters.to_c_struct();
    ToCharPtrPtr voltageLevelIdPtr(voltageLevelIds);
    auto svgAndMetadataArrayPtr = PowsyblCaller::get()->callJava<array*>(::getNetworkAreaDiagramSvgAndMetadata, network, voltageLevelIdPtr.get(), voltageLevelIds.size(), depth, highNominalVoltageBound, lowNominalVoltageBound, c_parameters.get(), fixed_positions, branch_labels, three_wt_labels, injections_labels, bus_descriptions, vl_descriptions, bus_node_styles, edge_styles, three_wt_styles);
    ToStringVector svgAndMetadata(svgAndMetadataArrayPtr);
    return svgAndMetadata.get();
}

std::vector<std::string> getNetworkAreaDiagramDisplayedVoltageLevels(const JavaHandle& network, const std::vector<std::string>& voltageLevelIds, int depth) {
    ToCharPtrPtr voltageLevelIdPtr(voltageLevelIds);
    auto displayedVoltageLevelIdsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getNetworkAreaDiagramDisplayedVoltageLevels, network, voltageLevelIdPtr.get(), voltageLevelIds.size(), depth);
    ToStringVector displayedVoltageLevelIds(displayedVoltageLevelIdsArrayPtr);
    return displayedVoltageLevelIds.get();
}

SeriesArray* getNetworkAreaDiagramDefaultBranchLabels(const JavaHandle& network) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNetworkAreaDiagramDefaultBranchLabels, network));
}

SeriesArray* getNetworkAreaDiagramDefaultTwtLabels(const JavaHandle& network) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNetworkAreaDiagramDefaultThreeWtLabels, network));
}

SeriesArray* getNetworkAreaDiagramDefaultInjectionsLabels(const JavaHandle& network) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNetworkAreaDiagramDefaultInjectionsLabels, network));
}

SeriesArray* getNetworkAreaDiagramDefaultBusDescriptions(const JavaHandle& network) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNetworkAreaDiagramDefaultBusDescriptions, network));
}

SeriesArray* getNetworkAreaDiagramDefaultVoltageLevelDescriptions(const JavaHandle& network) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNetworkAreaDiagramDefaultVlDescriptions, network));
}

JavaHandle createSecurityAnalysis() {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createSecurityAnalysis);
}

void addContingency(const JavaHandle& analysisContext, const std::string& contingencyId, const std::vector<std::string>& elementsIds) {
    ToCharPtrPtr elementIdPtr(elementsIds);
    PowsyblCaller::get()->callJava(::addContingency, analysisContext, (char*) contingencyId.data(), elementIdPtr.get(), elementsIds.size());
}

void addContingencyFromJsonFile(const JavaHandle& analysisContext, const std::string& jsonFilePath) {
    PowsyblCaller::get()->callJava(::addContingencyFromJsonFile, analysisContext, (char*) jsonFilePath.data());
}

void exportToJson(const JavaHandle& securityAnalysisResult, const std::string& jsonFilePath) {
    PowsyblCaller::get()->callJava(::exportToJson, securityAnalysisResult, (char*) jsonFilePath.data());
}

JavaHandle runSecurityAnalysis(const JavaHandle& securityAnalysisContext, const JavaHandle& network, const SecurityAnalysisParameters& parameters,
                               const std::string& provider, JavaHandle* reportNode) {
    auto c_parameters = parameters.to_c_struct();
    return PowsyblCaller::get()->callJava<JavaHandle>(::runSecurityAnalysis, securityAnalysisContext, network, c_parameters.get(), (char *) provider.data(), (reportNode == nullptr) ? nullptr : *reportNode);
}

JavaHandle createSensitivityAnalysis() {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createSensitivityAnalysis);
}

void addLoadActivePowerAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& loadId, bool relativeValue, double activePower) {
    PowsyblCaller::get()->callJava(::addLoadActivePowerAction, analysisContext, (char*) actionId.data(), (char*) loadId.data(), relativeValue, activePower);
}

void addLoadReactivePowerAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& loadId, bool relativeValue, double reactivePower) {
    PowsyblCaller::get()->callJava(::addLoadReactivePowerAction, analysisContext, (char*) actionId.data(), (char*) loadId.data(), relativeValue, reactivePower);
}

void addGeneratorActivePowerAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& generatorId, bool relativeValue, double activePower) {
    PowsyblCaller::get()->callJava(::addGeneratorActivePowerAction, analysisContext, (char*) actionId.data(), (char*) generatorId.data(), relativeValue, activePower);
}

void addSwitchAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& switchId, bool open) {
    PowsyblCaller::get()->callJava(::addSwitchAction, analysisContext, (char*) actionId.data(), (char*) switchId.data(), open);
}

void addPhaseTapChangerPositionAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& transformerId,
                                      bool isRelative, int tapPosition, ThreeSide side) {
    PowsyblCaller::get()->callJava(::addPhaseTapChangerPositionAction, analysisContext, (char*) actionId.data(), (char*) transformerId.data(), isRelative, tapPosition, side);
}

void addRatioTapChangerPositionAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& transformerId,
                                      bool isRelative, int tapPosition, ThreeSide side) {
    PowsyblCaller::get()->callJava(::addRatioTapChangerPositionAction, analysisContext, (char*) actionId.data(), (char*) transformerId.data(), isRelative, tapPosition, side);
}

void addShuntCompensatorPositionAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& shuntId,
                                       int sectionCount) {
    PowsyblCaller::get()->callJava(::addShuntCompensatorPositionAction, analysisContext, (char*) actionId.data(), (char*) shuntId.data(), sectionCount);
}

void addTerminalsConnectionAction(const JavaHandle& analysisContext, const std::string& actionId, const std::string& elementId,
                                       ThreeSide side, bool opening) {
    PowsyblCaller::get()->callJava(::addTerminalsConnectionAction, analysisContext, (char*) actionId.data(), (char*) elementId.data(),
     side, opening);
}

void addOperatorStrategy(const JavaHandle& analysisContext, std::string operatorStrategyId, std::string contingencyId, const std::vector<std::string>& actionsIds,
                         condition_type conditionType, const std::vector<std::string>& subjectIds, const std::vector<violation_type>& violationTypesFilters) {
    ToCharPtrPtr actionsPtr(actionsIds);
    ToCharPtrPtr subjectIdsPtr(subjectIds);
    std::vector<int> violationTypes;
    for(int i = 0; i < violationTypesFilters.size(); ++i) {
        violationTypes.push_back(violationTypesFilters[i]);
    }
    ToIntPtr violationTypesPtr(violationTypes);
    PowsyblCaller::get()->callJava(::addOperatorStrategy, analysisContext, (char*) operatorStrategyId.data(), (char*) contingencyId.data(), actionsPtr.get(), actionsIds.size(),
        conditionType, subjectIdsPtr.get(), subjectIds.size(), violationTypesPtr.get(), violationTypesFilters.size());
}

void addActionFromJsonFile(const JavaHandle& analysisContext, const std::string& jsonFilePath) {
    PowsyblCaller::get()->callJava(::addActionFromJsonFile, analysisContext, (char*) jsonFilePath.data());
}

void addOperatorStrategyFromJsonFile(const JavaHandle& analysisContext, const std::string& jsonFilePath) {
    PowsyblCaller::get()->callJava(::addOperatorStrategyFromJsonFile, analysisContext, (char*) jsonFilePath.data());
}

void addLimitReductions(const JavaHandle& analysisContext, dataframe* dataframe) {
    PowsyblCaller::get()->callJava<>(::addLimitReductions, analysisContext, dataframe);
}

::zone* createZone(const std::string& id, const std::vector<std::string>& injectionsIds, const std::vector<double>& injectionsShiftKeys) {
    auto z = new ::zone;
    z->id = copyStringToCharPtr(id);
    z->length = injectionsIds.size();
    z->injections_ids = new char*[injectionsIds.size()];
    for (int i = 0; i < injectionsIds.size(); i++) {
        z->injections_ids[i] = copyStringToCharPtr(injectionsIds[i]);
    }
    z->injections_shift_keys = new double[injectionsShiftKeys.size()];
    for (int i = 0; i < injectionsIds.size(); i++) {
        z->injections_shift_keys[i] = injectionsShiftKeys[i];
    }
    return z;
}

void deleteZone(::zone* z) {
    delete[] z->id;
    for (int i = 0; i < z->length; i++) {
        delete[] z->injections_ids[i];
    }
    delete[] z->injections_ids;
    delete[] z->injections_shift_keys;
}

class ZonesPtr {
public:
    ZonesPtr(const std::vector<zone*>& vector)
        : vector_(vector) {
    }

    ~ZonesPtr() {
        for (auto z : vector_) {
            deleteZone(z);
        }
    }

    ::zone** get() const {
        return (::zone**) &vector_[0];
    }

private:
    const std::vector<::zone*>& vector_;
};

void setZones(const JavaHandle& sensitivityAnalysisContext, const std::vector<::zone*>& zones) {
    ZonesPtr zonesPtr(zones);
    PowsyblCaller::get()->callJava(::setZones, sensitivityAnalysisContext, zonesPtr.get(), zones.size());
}

void addFactorMatrix(const JavaHandle& sensitivityAnalysisContext, std::string matrixId, const std::vector<std::string>& branchesIds,
                     const std::vector<std::string>& variablesIds, const std::vector<std::string>& contingenciesIds, contingency_context_type ContingencyContextType,
                     sensitivity_function_type sensitivityFunctionType, sensitivity_variable_type sensitivityVariableType) {
       ToCharPtrPtr branchIdPtr(branchesIds);
       ToCharPtrPtr variableIdPtr(variablesIds);
       ToCharPtrPtr contingenciesIdPtr(contingenciesIds);
       PowsyblCaller::get()->callJava(::addFactorMatrix, sensitivityAnalysisContext, branchIdPtr.get(), branchesIds.size(),
                  variableIdPtr.get(), variablesIds.size(), contingenciesIdPtr.get(), contingenciesIds.size(),
                  (char*) matrixId.c_str(), ContingencyContextType, sensitivityFunctionType, sensitivityVariableType);
}

JavaHandle runSensitivityAnalysis(const JavaHandle& sensitivityAnalysisContext, const JavaHandle& network, SensitivityAnalysisParameters& parameters, const std::string& provider, JavaHandle* reportNode) {
    auto c_parameters = parameters.to_c_struct();
    return PowsyblCaller::get()->callJava<JavaHandle>(::runSensitivityAnalysis, sensitivityAnalysisContext, network, c_parameters.get(), (char *) provider.data(), (reportNode == nullptr) ? nullptr : *reportNode);
}

std::shared_ptr<matrix> getSensitivityMatrix(const JavaHandle& sensitivityAnalysisResultContext, const std::string& matrixId, const std::string& contingencyId) {
    matrix* m = PowsyblCaller::get()->callJava<matrix*>(::getSensitivityMatrix, sensitivityAnalysisResultContext,
                                (char*) matrixId.c_str(), (char*) contingencyId.c_str());
    if (m == nullptr) {
        return nullptr;
    }
    return std::shared_ptr<matrix>(m, [](matrix* ptr) {
        PowsyblCaller::get()->callJava(::freeSensitivityMatrix, ptr);
    });
}

std::shared_ptr<matrix> getReferenceMatrix(const JavaHandle& sensitivityAnalysisResultContext, const std::string& matrixId, const std::string& contingencyId) {
    matrix* m = PowsyblCaller::get()->callJava<matrix*>(::getReferenceMatrix, sensitivityAnalysisResultContext,
                                (char*) matrixId.c_str(), (char*) contingencyId.c_str());
    if (m == nullptr) {
        return nullptr;
    }
    return std::shared_ptr<matrix>(m, [](matrix* ptr) {
        PowsyblCaller::get()->callJava(::freeSensitivityMatrix, ptr);
    });
}

JavaHandle runSensitivityAnalysisAdjoint(const JavaHandle& sensitivityAnalysisContext, const JavaHandle& network, const std::vector<double>& cotangents, SensitivityAnalysisParameters& parameters, const std::string& provider) {
    auto c_parameters = parameters.to_c_struct();
    return PowsyblCaller::get()->callJava<JavaHandle>(::runSensitivityAnalysisAdjoint, sensitivityAnalysisContext, network,
                                (double*) cotangents.data(), (int) cotangents.size(), c_parameters.get(), (char*) provider.data());
}

std::shared_ptr<matrix> getGradient(const JavaHandle& sensitivityAnalysisAdjointResultContext, const std::string& matrixId) {
    matrix* m = PowsyblCaller::get()->callJava<matrix*>(::getGradient, sensitivityAnalysisAdjointResultContext, (char*) matrixId.c_str());
    if (m == nullptr) {
        return nullptr;
    }
    return std::shared_ptr<matrix>(m, [](matrix* ptr) {
        PowsyblCaller::get()->callJava(::freeSensitivityMatrix, ptr);
    });
}

SeriesArray* createNetworkElementsSeriesArray(const JavaHandle& network, element_type elementType, filter_attributes_type filterAttributesType, const std::vector<std::string>& attributes, dataframe* dataframe, bool perUnit, double nominalApparentPower) {
	ToCharPtrPtr attributesPtr(attributes);
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::createNetworkElementsSeriesArray, network, elementType, filterAttributesType, attributesPtr.get(), attributes.size(), dataframe, perUnit, nominalApparentPower));
}

SeriesArray* createNetworkElementsExtensionSeriesArray(const JavaHandle& network, const std::string& extensionName, const std::string& tableName) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::createNetworkElementsExtensionSeriesArray, network, (char*) extensionName.c_str(), (char*) tableName.c_str()));
}

std::vector<std::string> getExtensionsNames() {
    auto formatsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getExtensionsNames);
    ToStringVector formats(formatsArrayPtr);
    return formats.get();
}

SeriesArray* getExtensionsInformation() {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getExtensionsInformation));
}

std::string getWorkingVariantId(const JavaHandle& network) {
    return toString(PowsyblCaller::get()->callJava<char*>(::getWorkingVariantId, network));
}

void setWorkingVariant(const JavaHandle& network, std::string& variant) {
    PowsyblCaller::get()->callJava<>(::setWorkingVariant, network, (char*) variant.c_str());
}

void removeVariant(const JavaHandle& network, std::string& variant) {
    PowsyblCaller::get()->callJava<>(::removeVariant, network, (char*) variant.c_str());
}

void cloneVariant(const JavaHandle& network, std::string& src, std::string& variant, bool mayOverwrite) {
    PowsyblCaller::get()->callJava<>(::cloneVariant, network, (char*) src.c_str(), (char*) variant.c_str(), mayOverwrite);
}

std::vector<std::string> getVariantsIds(const JavaHandle& network) {
    auto formatsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getVariantsIds, network);
    ToStringVector formats(formatsArrayPtr);
    return formats.get();
}

std::unordered_map<std::string, std::vector<std::string>> getOutageGroups(const JavaHandle& network, const std::vector<std::string>& elementIds) {
    ToCharPtrPtr elementIdsPtr(elementIds);
    auto outageGroupsPtr = PowsyblCaller::get()->callJava<string_array_map*>(::getOutageGroups, network, elementIdsPtr.get(), elementIds.size());
    return convertStringArrayMapStructToUnorderedMap(outageGroupsPtr);
}

void addMonitoredElements(const JavaHandle& securityAnalysisContext, contingency_context_type contingencyContextType, const std::vector<std::string>& branchIds,
                      const std::vector<std::string>& voltageLevelIds, const std::vector<std::string>& threeWindingsTransformerIds,
                      const std::vector<std::string>& contingencyIds) {
    ToCharPtrPtr branchIdsPtr(branchIds);
    ToCharPtrPtr voltageLevelIdsPtr(voltageLevelIds);
    ToCharPtrPtr threeWindingsTransformerIdsPtr(threeWindingsTransformerIds);
    ToCharPtrPtr contingencyIdsPtr(contingencyIds);
    PowsyblCaller::get()->callJava<>(::addMonitoredElements, securityAnalysisContext, contingencyContextType, branchIdsPtr.get(), branchIds.size(),
    voltageLevelIdsPtr.get(), voltageLevelIds.size(), threeWindingsTransformerIdsPtr.get(),
    threeWindingsTransformerIds.size(), contingencyIdsPtr.get(), contingencyIds.size());
}

PostContingencyResultArray* getPostContingencyResults(const JavaHandle& securityAnalysisResult) {
    return new PostContingencyResultArray(PowsyblCaller::get()->callJava<array*>(::getPostContingencyResults, securityAnalysisResult));
}

OperatorStrategyResultArray* getOperatorStrategyResults(const JavaHandle& securityAnalysisResult) {
    return new OperatorStrategyResultArray(PowsyblCaller::get()->callJava<array*>(::getOperatorStrategyResults, securityAnalysisResult));
}

pre_contingency_result* getPreContingencyResult(const JavaHandle& securityAnalysisResult) {
    return PowsyblCaller::get()->callJava<pre_contingency_result*>(::getPreContingencyResult, securityAnalysisResult);
}

SeriesArray* getLimitViolations(const JavaHandle& securityAnalysisResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getLimitViolations, securityAnalysisResult));
}

SeriesArray* getBranchResults(const JavaHandle& securityAnalysisResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getBranchResults, securityAnalysisResult));
}

SeriesArray* getBusResults(const JavaHandle& securityAnalysisResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getBusResults, securityAnalysisResult));
}

SeriesArray* getThreeWindingsTransformerResults(const JavaHandle& securityAnalysisResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getThreeWindingsTransformerResults, securityAnalysisResult));
}

SeriesArray* getNodeBreakerViewSwitches(const JavaHandle& network, std::string& voltageLevel) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNodeBreakerViewSwitches, network, (char*) voltageLevel.c_str()));
}

SeriesArray* getNodeBreakerViewNodes(const JavaHandle& network, std::string& voltageLevel) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNodeBreakerViewNodes, network, (char*) voltageLevel.c_str()));
}

SeriesArray* getNodeBreakerViewInternalConnections(const JavaHandle& network, std::string& voltageLevel) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNodeBreakerViewInternalConnections, network, (char*) voltageLevel.c_str()));
}

SeriesArray* getBusBreakerViewSwitches(const JavaHandle& network, std::string& voltageLevel) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getBusBreakerViewSwitches, network, (char*) voltageLevel.c_str()));
}

SeriesArray* getBusBreakerViewBuses(const JavaHandle& network, std::string& voltageLevel) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getBusBreakerViewBuses, network, (char*) voltageLevel.c_str()));
}

SeriesArray* getBusBreakerViewElements(const JavaHandle& network, std::string& voltageLevel) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getBusBreakerViewElements, network, (char*) voltageLevel.c_str()));
}

SeriesArray* getSwitchFlows(const JavaHandle& network, const std::vector<std::string>& switchIds) {
    ToCharPtrPtr switchIdsPtr(switchIds);
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getSwitchFlows, network, switchIdsPtr.get(), switchIds.size()));
}

void updateNetworkElementsWithSeries(pypowsybl::JavaHandle network, dataframe* dataframe, element_type elementType, bool perUnit, double nominalApparentPower) {
    pypowsybl::PowsyblCaller::get()->callJava<>(::updateNetworkElementsWithSeries, network, elementType, dataframe, perUnit, nominalApparentPower);
}

std::vector<SeriesMetadata> convertDataframeMetadata(dataframe_metadata* dataframeMetadata) {
    std::vector<SeriesMetadata> res;
    for (int i = 0; i < dataframeMetadata->attributes_count; i++) {
        const series_metadata& series = dataframeMetadata->attributes_metadata[i];
        res.push_back(SeriesMetadata(series.name, series.type, series.is_index, series.is_modifiable, series.is_default, series.is_deprecated));
    }
    return res;
}

std::vector<SeriesMetadata> getLimitReductionDataframeMetadata() {
    dataframe_metadata* metadata = pypowsybl::PowsyblCaller::get()->callJava<dataframe_metadata*>(::getLimitReductionDataframeMetadata);
    std::vector<SeriesMetadata> res = convertDataframeMetadata(metadata);
    PowsyblCaller::get()->callJava(::freeDataframeMetadata, metadata);
    return res;
}

std::vector<SeriesMetadata> getNetworkDataframeMetadata(element_type elementType) {
    dataframe_metadata* metadata = pypowsybl::PowsyblCaller::get()->callJava<dataframe_metadata*>(::getSeriesMetadata, elementType);
    std::vector<SeriesMetadata> res = convertDataframeMetadata(metadata);
    PowsyblCaller::get()->callJava(::freeDataframeMetadata, metadata);
    return res;
}

std::vector<std::vector<SeriesMetadata>> getNetworkElementCreationDataframesMetadata(element_type elementType) {

    dataframes_metadata* allDataframesMetadata = pypowsybl::PowsyblCaller::get()->callJava<dataframes_metadata*>(::getCreationMetadata, elementType);
    std::vector<std::vector<SeriesMetadata>> res;
    for (int i =0; i < allDataframesMetadata->dataframes_count; i++) {
        res.push_back(convertDataframeMetadata(allDataframesMetadata->dataframes_metadata + i));
    }
    pypowsybl::PowsyblCaller::get()->callJava(::freeDataframesMetadata, allDataframesMetadata);
    return res;
}

void createElement(pypowsybl::JavaHandle network, dataframe_array* dataframes, element_type elementType) {
    pypowsybl::PowsyblCaller::get()->callJava<>(::createElement, network, elementType, dataframes);
}

::validation_level_type getValidationLevel(const JavaHandle& network) {
    return PowsyblCaller::get()->callJava<validation_level_type>(::getValidationLevel, network);
}

::validation_level_type validate(const JavaHandle& network, JavaHandle* reportNode) {
    return PowsyblCaller::get()->callJava<validation_level_type>(::validate, network, (reportNode == nullptr) ? nullptr : *reportNode);
}

void setMinValidationLevel(pypowsybl::JavaHandle network, validation_level_type validationLevel) {
    pypowsybl::PowsyblCaller::get()->callJava<>(::setMinValidationLevel, network, validationLevel);
}

void setupLoggerCallback(void *& callback) {
    pypowsybl::PowsyblCaller::get()->callJava<>(::setupLoggerCallback, callback);
}

void removeNetworkElements(const JavaHandle& network, const std::vector<std::string>& elementIds) {
    ToCharPtrPtr elementIdsPtr(elementIds);
    pypowsybl::PowsyblCaller::get()->callJava<>(::removeNetworkElements, network, elementIdsPtr.get(), elementIds.size());
}

void addNetworkElementProperties(pypowsybl::JavaHandle network, dataframe* dataframe) {
    pypowsybl::PowsyblCaller::get()->callJava<>(::addNetworkElementProperties, network, dataframe);
}

void removeNetworkElementProperties(pypowsybl::JavaHandle network, const std::vector<std::string>& ids, const std::vector<std::string>& properties) {
    ToCharPtrPtr idsPtr(ids);
    ToCharPtrPtr propertiesPtr(properties);
    pypowsybl::PowsyblCaller::get()->callJava<>(::removeNetworkElementProperties, network, idsPtr.get(), ids.size(), propertiesPtr.get(), properties.size());
}

std::vector<std::string> getLoadFlowProviderParametersNames(const std::string& loadFlowProvider) {
    auto providerParametersArrayPtr = pypowsybl::PowsyblCaller::get()->callJava<array*>(::getLoadFlowProviderParametersNames, (char*) loadFlowProvider.c_str());
    ToStringVector providerParameters(providerParametersArrayPtr);
    return providerParameters.get();
}

SeriesArray* createLoadFlowProviderParametersSeriesArray(const std::string& provider) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::createLoadFlowProviderParametersSeriesArray, (char*) provider.data()));
}

LoadFlowParameters* createLoadFlowParametersFromJson(const std::string& parametersJson) {
    loadflow_parameters* parametersPtr = PowsyblCaller::get()->callJava<loadflow_parameters*>(::createLoadFlowParametersFromJson, (char*) parametersJson.data());
    LoadFlowParameters* parameters = new LoadFlowParameters(parametersPtr);
    // memory has been allocated on java side, we need to clean it up on java side
    PowsyblCaller::get()->callJava(::freeLoadFlowParameters, parametersPtr);
    return parameters;
}

std::string writeLoadFlowParametersToJson(const LoadFlowParameters& parameters) {
    auto parametersPtr = parameters.to_c_struct();
    return toString(PowsyblCaller::get()->callJava<char*>(::writeLoadFlowParametersToJson, parametersPtr.get()));
}

std::vector<std::string> getSecurityAnalysisProviderParametersNames(const std::string& securityAnalysisProvider) {
    auto providerParametersArrayPtr = pypowsybl::PowsyblCaller::get()->callJava<array*>(::getSecurityAnalysisProviderParametersNames, (char*) securityAnalysisProvider.c_str());
    ToStringVector providerParameters(providerParametersArrayPtr);
    return providerParameters.get();
}

std::vector<std::string> getSensitivityAnalysisProviderParametersNames(const std::string& sensitivityAnalysisProvider) {
    auto providerParametersArrayPtr = pypowsybl::PowsyblCaller::get()->callJava<array*>(::getSensitivityAnalysisProviderParametersNames, (char*) sensitivityAnalysisProvider.c_str());
    ToStringVector providerParameters(providerParametersArrayPtr);
    return providerParameters.get();
}

std::vector<std::string> getDynamicSimulationProviderParametersNames() {
    auto providerParametersArrayPtr = pypowsybl::PowsyblCaller::get()->callJava<array*>(::getDynamicSimulationProviderParametersNames);
    ToStringVector providerParameters(providerParametersArrayPtr);
    return providerParameters.get();
}

SeriesArray* createDynamicSimulationProviderParametersSeriesArray() {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::createDynamicSimulationProviderParametersSeriesArray));
}

void updateNetworkElementsExtensionsWithSeries(pypowsybl::JavaHandle network, std::string& name, std::string& tableName, dataframe* dataframe) {
    pypowsybl::PowsyblCaller::get()->callJava<>(::updateNetworkElementsExtensionsWithSeries, network, (char*) name.data(), (char*) tableName.data(), dataframe);
}

void removeExtensions(const JavaHandle& network, std::string& name, const std::vector<std::string>& ids) {
    ToCharPtrPtr idsPtr(ids);
    pypowsybl::PowsyblCaller::get()->callJava<>(::removeExtensions, network, (char*) name.data(), idsPtr.get(), ids.size());
}

std::vector<SeriesMetadata> getNetworkExtensionsDataframeMetadata(std::string& name, std::string& tableName) {
    dataframe_metadata* metadata = pypowsybl::PowsyblCaller::get()->callJava<dataframe_metadata*>(::getExtensionSeriesMetadata, (char*) name.data(), (char*) tableName.data());
    std::vector<SeriesMetadata> res = convertDataframeMetadata(metadata);
    PowsyblCaller::get()->callJava(::freeDataframeMetadata, metadata);
    return res;
}

std::vector<std::vector<SeriesMetadata>> getNetworkExtensionsCreationDataframesMetadata(std::string& name) {
    dataframes_metadata* allDataframesMetadata = pypowsybl::PowsyblCaller::get()->callJava<dataframes_metadata*>(::getExtensionsCreationMetadata, (char*) name.data());
    std::vector<std::vector<SeriesMetadata>> res;
    for (int i =0; i < allDataframesMetadata->dataframes_count; i++) {
        res.push_back(convertDataframeMetadata(allDataframesMetadata->dataframes_metadata + i));
    }
    pypowsybl::PowsyblCaller::get()->callJava(::freeDataframesMetadata, allDataframesMetadata);
    return res;
}

void createExtensions(pypowsybl::JavaHandle network, dataframe_array* dataframes, std::string& name) {
        pypowsybl::PowsyblCaller::get()->callJava<>(::createExtensions, network, (char*) name.data(), dataframes);

}

JavaHandle createGLSKdocument(std::string& filename) {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createGLSKdocument, (char*) filename.c_str());
}

std::vector<std::string> getGLSKinjectionkeys(pypowsybl::JavaHandle network, const JavaHandle& importer, std::string& country, long instant) {
    auto keysArrayPtr = PowsyblCaller::get()->callJava<array*>(::getGLSKinjectionkeys, network, importer, (char*) country.c_str(), instant);
    ToStringVector keys(keysArrayPtr);
    return keys.get();
}

std::vector<std::string> getGLSKcountries(const JavaHandle& importer) {
    auto countriesArrayPtr = PowsyblCaller::get()->callJava<array*>(::getGLSKcountries, importer);
    ToStringVector countries(countriesArrayPtr);
    return countries.get();
}

std::vector<double> getGLSKInjectionFactors(pypowsybl::JavaHandle network, const JavaHandle& importer, std::string& country, long instant) {
    auto countriesArrayPtr = PowsyblCaller::get()->callJava<array*>(::getInjectionFactor, network, importer, (char*) country.c_str(), instant);
    ToPrimitiveVector<double> values(countriesArrayPtr);
    return values.get();
}

long getInjectionFactorStartTimestamp(const JavaHandle& importer) {
    return PowsyblCaller::get()->callJava<long>(::getInjectionFactorStartTimestamp, importer);
}

long getInjectionFactorEndTimestamp(const JavaHandle& importer) {
    return PowsyblCaller::get()->callJava<long>(::getInjectionFactorEndTimestamp, importer);
}

JavaHandle createReportNode(const std::string& taskKey) {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createReportNode, (char*) taskKey.data());
}

std::string printReport(const JavaHandle& reportNodeModel) {
    return toString(PowsyblCaller::get()->callJava<char*>(::printReport, reportNodeModel));
}

std::string jsonReport(const JavaHandle& reportNodeModel) {
    return toString(PowsyblCaller::get()->callJava<char*>(::jsonReport, reportNodeModel));
}

JavaHandle createFlowDecomposition() {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createFlowDecomposition);
}

void addContingencyForFlowDecomposition(const JavaHandle& flowDecompositionContext, const std::string& contingencyId, const std::vector<std::string>& elementsIds) {
    ToCharPtrPtr elementIdPtr(elementsIds);
    PowsyblCaller::get()->callJava(::addContingencyForFlowDecomposition, flowDecompositionContext, (char*) contingencyId.data(), elementIdPtr.get(), elementsIds.size());
}

void addPrecontingencyMonitoredElementsForFlowDecomposition(const JavaHandle& flowDecompositionContext, const std::vector<std::string>& branchIds) {
    ToCharPtrPtr branchIdPtr(branchIds);
    PowsyblCaller::get()->callJava(::addPrecontingencyMonitoredElementsForFlowDecomposition, flowDecompositionContext, branchIdPtr.get(), branchIds.size());
}

void addPostcontingencyMonitoredElementsForFlowDecomposition(const JavaHandle& flowDecompositionContext, const std::vector<std::string>& branchIds, const std::vector<std::string>& contingencyIds) {
    ToCharPtrPtr branchIdPtr(branchIds);
    ToCharPtrPtr contingencyIdPtr(contingencyIds);
    PowsyblCaller::get()->callJava(::addPostcontingencyMonitoredElementsForFlowDecomposition, flowDecompositionContext, branchIdPtr.get(), branchIds.size(), contingencyIdPtr.get(), contingencyIds.size());
}

void addAdditionalXnecProviderForFlowDecomposition(const JavaHandle& flowDecompositionContext, DefaultXnecProvider defaultXnecProvider) {
    PowsyblCaller::get()->callJava(::addAdditionalXnecProviderForFlowDecomposition, flowDecompositionContext, defaultXnecProvider);
}

SeriesArray* runFlowDecomposition(const JavaHandle& flowDecompositionContext, const JavaHandle& network, const FlowDecompositionParameters& flow_decomposition_parameters, const LoadFlowParameters& loadflow_parameters) {
    auto c_flow_decomposition_parameters = flow_decomposition_parameters.to_c_struct();
    auto c_loadflow_parameters  = loadflow_parameters.to_c_struct();
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::runFlowDecomposition, flowDecompositionContext, network, c_flow_decomposition_parameters.get(), c_loadflow_parameters.get()));
}

FlowDecompositionParameters* createFlowDecompositionParameters() {
    flow_decomposition_parameters* parameters_ptr = PowsyblCaller::get()->callJava<flow_decomposition_parameters*>(::createFlowDecompositionParameters);
    auto parameters = std::shared_ptr<flow_decomposition_parameters>(parameters_ptr, [](flow_decomposition_parameters* ptr){
       //Memory has been allocated on java side, we need to clean it up on java side
       PowsyblCaller::get()->callJava(::freeFlowDecompositionParameters, ptr);
    });
    return new FlowDecompositionParameters(parameters.get());
}

SeriesArray* getConnectablesOrderPositions(const JavaHandle& network, const std::string voltage_level_id) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getConnectablesOrderPositions, network, (char*) voltage_level_id.c_str()));
}

std::vector<int> getUnusedConnectableOrderPositions(const pypowsybl::JavaHandle network, const std::string busbarSectionId, const std::string beforeOrAfter) {
    auto positionsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getUnusedConnectableOrderPositions, network, (char*) busbarSectionId.c_str(), (char*) beforeOrAfter.c_str());
    ToPrimitiveVector<int> res(positionsArrayPtr);
    return res.get();
}

void removeAliases(pypowsybl::JavaHandle network, dataframe* dataframe) {
    pypowsybl::PowsyblCaller::get()->callJava(::removeAliases, network, dataframe);
}

void removeInternalConnections(pypowsybl::JavaHandle network, dataframe* dataframe) {
    pypowsybl::PowsyblCaller::get()->callJava(::removeInternalConnections, network, dataframe);
}

void closePypowsybl() {
    pypowsybl::PowsyblCaller::get()->callJava(::closePypowsybl);
    freeArgv();
}

SldParameters::SldParameters(sld_parameters* src) {
    use_name = (bool) src->use_name;
    center_name = (bool) src->center_name;
    diagonal_label = (bool) src->diagonal_label;
    nodes_infos = (bool) src->nodes_infos;
    tooltip_enabled = (bool) src->tooltip_enabled;
    topological_coloring = (bool) src->topological_coloring;
    component_library = toString(src->component_library);
    display_current_feeder_info = (bool) src->display_current_feeder_info;
    active_power_unit =  toString(src->active_power_unit);
    reactive_power_unit =  toString(src->reactive_power_unit);
    current_unit =  toString(src->current_unit);
    three_windings_transformer_feeder_info_mode = static_cast<ThreeWindingsTransformerFeederInfoMode>(src->three_windings_transformer_feeder_info_mode);
}

NadParameters::NadParameters(nad_parameters* src) {
    edge_info_along_edge = (bool) src->edge_info_along_edge;
    id_displayed = (bool) src->id_displayed;
    power_value_precision = src->power_value_precision;
    current_value_precision = src->current_value_precision;
    angle_value_precision = src->angle_value_precision;
    voltage_value_precision = src->voltage_value_precision;
    substation_description_displayed = src->substation_description_displayed;
    bus_legend = src->bus_legend;
    layout_type = static_cast<NadLayoutType>(src->layout_type);
    scaling_factor = src->scaling_factor;
    radius_factor = src->radius_factor;
    voltage_level_details = (bool) src->voltage_level_details;
    injections_added = (bool) src->injections_added;
    info_side_external = static_cast<EdgeInfoType>(src->info_side_external);
    info_middle_side1 = static_cast<EdgeInfoType>(src->info_middle_side1);
    info_middle_side2 = static_cast<EdgeInfoType>(src->info_middle_side2);
    info_side_internal = static_cast<EdgeInfoType>(src->info_side_internal);
    scale_factor = src->scale_factor;
    timeout_seconds = src->timeout_seconds;
    edge_info_included = (bool) src->edge_info_included;
    voltage_level_legends_included = (bool) src->voltage_level_legends_included;
}

void SldParameters::sld_to_c_struct(sld_parameters& res) const {
    res.use_name = (unsigned char) use_name;
    res.center_name = (unsigned char) center_name;
    res.diagonal_label = (unsigned char) diagonal_label;
    res.nodes_infos = (unsigned char) nodes_infos;
    res.tooltip_enabled = (unsigned char) tooltip_enabled;
    res.topological_coloring = (unsigned char) topological_coloring;
    res.component_library = copyStringToCharPtr(component_library);
    res.display_current_feeder_info = (unsigned char) display_current_feeder_info;
    res.active_power_unit = copyStringToCharPtr(active_power_unit);
    res.reactive_power_unit = copyStringToCharPtr(reactive_power_unit);
    res.current_unit = copyStringToCharPtr(current_unit);
    res.three_windings_transformer_feeder_info_mode = (int) three_windings_transformer_feeder_info_mode;
}

void NadParameters::nad_to_c_struct(nad_parameters& res) const {
    res.edge_info_along_edge = (unsigned char) edge_info_along_edge;
    res.id_displayed = (unsigned char) id_displayed;
    res.power_value_precision = power_value_precision;
    res.current_value_precision = current_value_precision;
    res.angle_value_precision = angle_value_precision;
    res.voltage_value_precision = voltage_value_precision;
    res.substation_description_displayed = substation_description_displayed;
    res.bus_legend = bus_legend;
    res.layout_type = (int) layout_type;
    res.scaling_factor = scaling_factor;
    res.radius_factor = radius_factor;
    res.voltage_level_details = (unsigned char) voltage_level_details;
    res.injections_added = (unsigned char) injections_added;
    res.info_side_external = (int) info_side_external;
    res.info_middle_side1 = (int) info_middle_side1;
    res.info_middle_side2 = (int) info_middle_side2;
    res.info_side_internal = (int) info_side_internal;
    res.scale_factor = scale_factor;
    res.timeout_seconds = timeout_seconds;
    res.edge_info_included = (unsigned char) edge_info_included;
    res.voltage_level_legends_included = (unsigned char) voltage_level_legends_included;
}

std::shared_ptr<sld_parameters> SldParameters::to_c_struct() const {
    sld_parameters* res = new sld_parameters();
    sld_to_c_struct(*res);
    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<sld_parameters>(res, [](sld_parameters* ptr){
        delete ptr;
    });
}

std::shared_ptr<nad_parameters> NadParameters::to_c_struct() const {
    nad_parameters* res = new nad_parameters();
    nad_to_c_struct(*res);
    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<nad_parameters>(res, [](nad_parameters* ptr){
        delete ptr;
    });
}

SldParameters* createSldParameters() {
    sld_parameters* parameters_ptr = PowsyblCaller::get()->callJava<sld_parameters*>(::createSldParameters);
    auto parameters = std::shared_ptr<sld_parameters>(parameters_ptr, [](sld_parameters* ptr){
       //Memory has been allocated on java side, we need to clean it up on java side
       PowsyblCaller::get()->callJava(::freeSldParameters, ptr);
    });
    return new SldParameters(parameters.get());
}

NadParameters* createNadParameters() {
    nad_parameters* parameters_ptr = PowsyblCaller::get()->callJava<nad_parameters*>(::createNadParameters);
    auto parameters = std::shared_ptr<nad_parameters>(parameters_ptr, [](nad_parameters* ptr){
       //Memory has been allocated on java side, we need to clean it up on java side
       PowsyblCaller::get()->callJava(::freeNadParameters, ptr);
    });
    return new NadParameters(parameters.get());
}

void removeElementsModification(pypowsybl::JavaHandle network, const std::vector<std::string>& connectableIds, dataframe* dataframe, remove_modification_type removeModificationType, bool throwException, JavaHandle* reportNode) {
    ToCharPtrPtr connectableIdsPtr(connectableIds);
    pypowsybl::PowsyblCaller::get()->callJava(::removeElementsModification, network, connectableIdsPtr.get(), connectableIds.size(), dataframe, removeModificationType, throwException, (reportNode == nullptr) ? nullptr : *reportNode);
}

/*---------------------------------DYNAMIC MODELLING WITH DYNAWO---------------------------*/
JavaHandle createDynamicSimulationContext() {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createDynamicSimulationContext);
}

JavaHandle createDynamicModelMapping() {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createDynamicModelMapping);
}

void addDynamicModelsFromFile(JavaHandle dynamicMappingHandle, const std::string& dynamicModelsFile) {
    PowsyblCaller::get()->callJava<>(::addDynamicModelsFromFile, dynamicMappingHandle, (char*) dynamicModelsFile.c_str());
}

JavaHandle createTimeseriesMapping() {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createTimeseriesMapping);
}

JavaHandle createEventMapping() {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createEventMapping);
}

JavaHandle runDynamicSimulation(JavaHandle dynamicModelContext, JavaHandle network, JavaHandle dynamicMapping, JavaHandle* eventMapping, JavaHandle* timeSeriesMapping, DynamicSimulationParameters& parameters, JavaHandle* reportNode) {
    auto c_parameters  = parameters.to_c_struct();
    return PowsyblCaller::get()->callJava<JavaHandle>(::runDynamicSimulation, dynamicModelContext, network, dynamicMapping,
    (eventMapping == nullptr) ? nullptr : *eventMapping, (timeSeriesMapping == nullptr) ? nullptr : *timeSeriesMapping,
    c_parameters.get(), (reportNode == nullptr) ? nullptr : *reportNode);
}

void addDynamicMappings(JavaHandle dynamicMappingHandle, std::string categoryName, dataframe_array* dataframes) {
    PowsyblCaller::get()->callJava<>(::addDynamicMappings, dynamicMappingHandle, (char*) categoryName.c_str(), dataframes);
}

void addEventMappings(JavaHandle eventMappingHandle, std::string eventName, dataframe* mappingDf) {
    PowsyblCaller::get()->callJava<>(::addEventMappings, eventMappingHandle, (char*) eventName.c_str(), mappingDf);
}

void addOutputVariables(JavaHandle outputVariablesHandle, std::string dynamicId, std::vector<std::string>& variables, OutputVariableType variableType) {
    ToCharPtrPtr variablesPtr(variables);
    PowsyblCaller::get()->callJava<>(::addOutputVariables, outputVariablesHandle, (char*) dynamicId.c_str(), variablesPtr.get(), variables.size(), variableType);
}

DynamicSimulationStatus getDynamicSimulationResultsStatus(JavaHandle resultsHandle) {
    return PowsyblCaller::get()->callJava<DynamicSimulationStatus>(::getDynamicSimulationResultsStatus, resultsHandle);
}

std::string getDynamicSimulationResultsStatusText(JavaHandle resultsHandle) {
    return PowsyblCaller::get()->callJava<std::string>(::getDynamicSimulationResultsStatusText, resultsHandle);
}

SeriesArray* getDynamicCurves(JavaHandle resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getDynamicCurves, resultHandle));
}

SeriesArray* getFinalStateValues(JavaHandle resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getFinalStateValues, resultHandle));
}

SeriesArray* getTimeline(JavaHandle resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getTimeline, resultHandle));
}

std::vector<std::string> getCategories() {
    ToStringVector vector(PowsyblCaller::get()->callJava<array*>(::getCategories));
    return vector.get();
}

SeriesArray* getCategoriesInformation() {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCategoriesInformation));
}

std::vector<std::string> getSupportedModels(std::string categoryName) {
    ToStringVector vector(PowsyblCaller::get()->callJava<array*>(::getSupportedModels, (char*) categoryName.c_str()));
    return vector.get();
}

SeriesArray* getSupportedModelsInformation(std::string categoryName) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getSupportedModelsInformation, (char*) categoryName.c_str()));
}

std::vector<std::vector<SeriesMetadata>> getDynamicMappingsMetaData(std::string categoryName) {
    dataframes_metadata* metadata = pypowsybl::PowsyblCaller::get()->callJava<dataframes_metadata*>(::getDynamicMappingsMetaData, (char*) categoryName.c_str());
    std::vector<std::vector<SeriesMetadata>> res;
        for (int i =0; i < metadata->dataframes_count; i++) {
            res.push_back(convertDataframeMetadata(metadata->dataframes_metadata + i));
        }
        pypowsybl::PowsyblCaller::get()->callJava(::freeDataframesMetadata, metadata);
        return res;
}

std::vector<SeriesMetadata> getEventMappingsMetaData(std::string eventName) {
    dataframe_metadata* metadata = pypowsybl::PowsyblCaller::get()->callJava<dataframe_metadata*>(::getEventMappingsMetaData, (char*) eventName.c_str());
    std::vector<SeriesMetadata> res = convertDataframeMetadata(metadata);
    PowsyblCaller::get()->callJava(::freeDataframeMetadata, metadata);
    return res;
}

SeriesArray* getEventsInformation() {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getEventsInformation));
}

std::vector<SeriesMetadata> getModificationMetadata(network_modification_type networkModificationType) {
    dataframe_metadata* metadata = pypowsybl::PowsyblCaller::get()->callJava<dataframe_metadata*>(::getModificationMetadata, networkModificationType);
    std::vector<SeriesMetadata> res = convertDataframeMetadata(metadata);
    PowsyblCaller::get()->callJava(::freeDataframeMetadata, metadata);
    return res;
}

std::vector<std::vector<SeriesMetadata>> getModificationMetadataWithElementType(network_modification_type networkModificationType, element_type elementType) {
    dataframes_metadata* metadata = pypowsybl::PowsyblCaller::get()->callJava<dataframes_metadata*>(::getModificationMetadataWithElementType, networkModificationType, elementType);
    std::vector<std::vector<SeriesMetadata>> res;
    for (int i =0; i < metadata->dataframes_count; i++) {
        res.push_back(convertDataframeMetadata(metadata->dataframes_metadata + i));
    }
    pypowsybl::PowsyblCaller::get()->callJava(::freeDataframesMetadata, metadata);
    return res;
}

void createNetworkModification(pypowsybl::JavaHandle network, dataframe_array* dataframes,  network_modification_type networkModificationType, bool throwException, JavaHandle* reportNode) {
    pypowsybl::PowsyblCaller::get()->callJava(::createNetworkModification, network, dataframes, networkModificationType, throwException, (reportNode == nullptr) ? nullptr : *reportNode);
}

void splitOrMergeTransformers(pypowsybl::JavaHandle network, const std::vector<std::string>& transformerIds, bool merge, JavaHandle* reportNode) {
    ToCharPtrPtr transformerIdsPtr(transformerIds);
    pypowsybl::PowsyblCaller::get()->callJava(::splitOrMergeTransformers, network, transformerIdsPtr.get(), transformerIds.size(), merge, (reportNode == nullptr) ? nullptr : *reportNode);
}

JavaHandle createScalable(int scalableType, const std::string &injectionId, double minValue, double maxValue,
    std::vector<JavaHandle> children, std::vector<double> percentages) {
    std::vector<void*> childrenPtrs;
    childrenPtrs.reserve(children.size());
    for (auto & i : children) {
        void* ptr = i;
        childrenPtrs.push_back(ptr);
    }
    const int childrenCount = childrenPtrs.size();
    void** childrenData = childrenPtrs.data();
    const ToDoublePtr percentagesPtr(percentages);

    return PowsyblCaller::get()->callJava<JavaHandle>(::createScalable, scalableType, copyStringToCharPtr(injectionId),
        minValue, maxValue, childrenData, childrenCount, percentagesPtr.get(), percentages.size());
}

std::vector<double> computeProportionalScalablePercentages(const std::vector<std::string>& injectionIds, distribution_mode mode, JavaHandle network) {
    ToCharPtrPtr injectionIdsPtr(injectionIds);
    auto countriesArrayPtr = PowsyblCaller::get()->callJava<array*>(::computeProportionalScalablePercentages, injectionIdsPtr.get(),
        injectionIds.size(), mode, network);
    ToPrimitiveVector<double> values(countriesArrayPtr);
    return values.get();
}

double scale(JavaHandle network, JavaHandle scalable, const ScalingParameters& scalingParameters, double asked) {
    auto c_scaling_parameters = scalingParameters.to_c_struct();
    return PowsyblCaller::get()->callJava<double>(::scale, network, scalable, c_scaling_parameters.get(), asked);
}

void deleteScalingParameters(scaling_parameters* ptr) {
    pypowsybl::deleteCharPtrPtr(ptr->ignored_injection_ids, ptr->ignored_injection_ids_count);
}

ScalingParameters::ScalingParameters(scaling_parameters* src) {
    scaling_convention = static_cast<ScalingConvention>(src->scaling_convention);
    constant_power_factor = (bool) src->constant_power_factor;
    reconnect = (bool) src->reconnect;
    allows_generator_out_of_active_power_limits = (bool) src->allows_generator_out_of_active_power_limits;
    priority = static_cast<Priority>(src->priority);
    scaling_type = static_cast<ScalingType>(src->scaling_type);
    copyCharPtrPtrToVector(src->ignored_injection_ids, src->ignored_injection_ids_count, ignored_injection_ids);
}

void ScalingParameters::load_to_c_struct(scaling_parameters& res) const {
    res.scaling_convention = scaling_convention;
    res.constant_power_factor = (unsigned char) constant_power_factor;
    res.reconnect = (unsigned char) reconnect;
    res.allows_generator_out_of_active_power_limits = (unsigned char) allows_generator_out_of_active_power_limits;
    res.priority = priority;
    res.scaling_type = scaling_type;
    res.ignored_injection_ids = pypowsybl::copyVectorStringToCharPtrPtr(ignored_injection_ids);
    res.ignored_injection_ids_count = ignored_injection_ids.size();
}

std::shared_ptr<scaling_parameters> ScalingParameters::to_c_struct() const {
    scaling_parameters* res = new scaling_parameters();
    load_to_c_struct(*res);
    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<scaling_parameters>(res, [](scaling_parameters* ptr){
        deleteScalingParameters(ptr);
        delete ptr;
    });
}

 ScalingParameters* createScalingParameters() {
    scaling_parameters* parameters_ptr = PowsyblCaller::get()->callJava<scaling_parameters*>(::createScalingParameters);
    auto parameters = std::shared_ptr<scaling_parameters>(parameters_ptr, [](scaling_parameters* ptr){
       //Memory has been allocated on java side, we need to clean it up on java side
       PowsyblCaller::get()->callJava(::freeScalingParameters, ptr);
    });
    return new ScalingParameters(parameters.get());
}

/*---------------------------------SHORT-CIRCUIT ANALYSIS---------------------------*/

void deleteShortCircuitAnalysisParameters(shortcircuit_analysis_parameters* ptr) {
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_keys, ptr->provider_parameters.provider_parameters_keys_count);
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_values, ptr->provider_parameters.provider_parameters_values_count);
}

ShortCircuitAnalysisParameters::ShortCircuitAnalysisParameters(shortcircuit_analysis_parameters* src)
{
    with_feeder_result = (bool) src->with_feeder_result;
    with_limit_violations = (bool) src->with_limit_violations;
    study_type = static_cast<ShortCircuitStudyType>(src->study_type);
    with_fortescue_result = (bool) src->with_fortescue_result;
    with_voltage_result = (bool) src->with_voltage_result;
    min_voltage_drop_proportional_threshold = (double) src->min_voltage_drop_proportional_threshold;
    initial_voltage_profile_mode = static_cast<InitialVoltageProfileMode>(src->initial_voltage_profile_mode);

    providerParametersFromCStruct(src->provider_parameters, provider_parameters_keys, provider_parameters_values);
}

std::shared_ptr<shortcircuit_analysis_parameters> ShortCircuitAnalysisParameters::to_c_struct() const {
    shortcircuit_analysis_parameters* res = new shortcircuit_analysis_parameters();
    res->with_voltage_result = (bool) with_voltage_result;
    res->with_feeder_result = (bool) with_feeder_result;
    res->with_limit_violations = (bool) with_limit_violations;
    res->study_type = study_type;
    res->with_fortescue_result = (bool) with_fortescue_result;
    res->min_voltage_drop_proportional_threshold = min_voltage_drop_proportional_threshold;
    res->initial_voltage_profile_mode = initial_voltage_profile_mode;

    providerParametersToCStruct(res->provider_parameters, provider_parameters_keys, provider_parameters_values);

    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<shortcircuit_analysis_parameters>(res, [](shortcircuit_analysis_parameters* ptr){
        deleteShortCircuitAnalysisParameters(ptr);
        delete ptr;
    });
}

void setDefaultShortCircuitAnalysisProvider(const std::string& shortCircuitAnalysisProvider) {
    PowsyblCaller::get()->callJava<>(::setDefaultShortCircuitAnalysisProvider, (char*) shortCircuitAnalysisProvider.data());
}

std::string getDefaultShortCircuitAnalysisProvider() {
    return toString(PowsyblCaller::get()->callJava<char*>(::getDefaultShortCircuitAnalysisProvider));
}

std::vector<std::string> getShortCircuitAnalysisProviderNames() {
    auto formatsArrayPtr = PowsyblCaller::get()->callJava<array*>(::getShortCircuitAnalysisProviderNames);
    ToStringVector formats(formatsArrayPtr);
    return formats.get();
}

std::vector<std::string> getShortCircuitAnalysisProviderParametersNames(const std::string& shortCircuitAnalysisProvider) {
    auto providerParametersArrayPtr = pypowsybl::PowsyblCaller::get()->callJava<array*>(::getShortCircuitAnalysisProviderParametersNames, (char*) shortCircuitAnalysisProvider.c_str());
    ToStringVector providerParameters(providerParametersArrayPtr);
    return providerParameters.get();
}

JavaHandle createShortCircuitAnalysis() {
    return PowsyblCaller::get()->callJava<JavaHandle>(::createShortCircuitAnalysis);
}

JavaHandle runShortCircuitAnalysis(const JavaHandle& shortCircuitAnalysisContext, const JavaHandle& network, const ShortCircuitAnalysisParameters& parameters,
    const std::string& provider, JavaHandle* reportNode) {
    auto c_parameters = parameters.to_c_struct();
    return PowsyblCaller::get()->callJava<JavaHandle>(::runShortCircuitAnalysis, shortCircuitAnalysisContext, network, c_parameters.get(), (char *) provider.data(), (reportNode == nullptr) ? nullptr : *reportNode);
}

ShortCircuitAnalysisParameters* createShortCircuitAnalysisParameters() {
    shortcircuit_analysis_parameters* parameters_ptr = PowsyblCaller::get()->callJava<shortcircuit_analysis_parameters*>(::createShortCircuitAnalysisParameters);
    auto parameters = std::shared_ptr<shortcircuit_analysis_parameters>(parameters_ptr, [](shortcircuit_analysis_parameters* ptr){
        PowsyblCaller::get()->callJava(::freeShortCircuitAnalysisParameters, ptr);
    });
    return new ShortCircuitAnalysisParameters(parameters.get());
}

std::vector<SeriesMetadata> getFaultsMetaData() {
    dataframe_metadata* metadata = pypowsybl::PowsyblCaller::get()->callJava<dataframe_metadata*>(::getFaultsDataframeMetaData);
    std::vector<SeriesMetadata> res = convertDataframeMetadata(metadata);
    PowsyblCaller::get()->callJava(::freeDataframeMetadata, metadata);
    return res;
}

void setFaults(pypowsybl::JavaHandle analysisContext, dataframe* dataframe) {
    pypowsybl::PowsyblCaller::get()->callJava<>(::setFaults, analysisContext, dataframe);
}

SeriesArray* getFaultResults(const JavaHandle& shortCircuitAnalysisResult, bool withFortescueResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getShortCircuitAnalysisFaultResults, shortCircuitAnalysisResult, withFortescueResult));
}

SeriesArray* getFeederResults(const JavaHandle& shortCircuitAnalysisResult, bool withFortescueResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getShortCircuitAnalysisFeederResults, shortCircuitAnalysisResult, withFortescueResult));
}

SeriesArray* getShortCircuitLimitViolations(const JavaHandle& shortCircuitAnalysisResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getShortCircuitAnalysisLimitViolationsResults, shortCircuitAnalysisResult));
}

SeriesArray* getShortCircuitBusResults(const JavaHandle& shortCircuitAnalysisResult, bool withFortescueResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getShortCircuitAnalysisBusResults, shortCircuitAnalysisResult, withFortescueResult));
}

/*---------------------------------STATE ESTIMATION---------------------------*/

void deleteStateEstimationParameters(state_estimation_parameters* ptr) {
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_keys, ptr->provider_parameters.provider_parameters_keys_count);
    pypowsybl::deleteCharPtrPtr(ptr->provider_parameters.provider_parameters_values, ptr->provider_parameters.provider_parameters_values_count);
}

StateEstimationParameters::StateEstimationParameters(state_estimation_parameters* src)
{
    voltage_init_mode = static_cast<StateEstimationVoltageInitMode>(src->voltage_init_mode);
    zero_injection_mode = static_cast<ZeroInjectionMode>(src->zero_injection_mode);
    bus_injection_policy = static_cast<BusInjectionPolicy>(src->bus_injection_policy);
    duplicate_measurement_policy = static_cast<DuplicateMeasurementPolicy>(src->duplicate_measurement_policy);
    unobservable_policy = static_cast<UnobservablePolicy>(src->unobservable_policy);
    component_mode = static_cast<StateEstimationComponentMode>(src->component_mode);
    relative_standard_deviation_floor = (double) src->relative_standard_deviation_floor;
    residual_threshold = (double) src->residual_threshold;
    write_results_to_network = (bool) src->write_results_to_network;

    providerParametersFromCStruct(src->provider_parameters, provider_parameters_keys, provider_parameters_values);
}

std::shared_ptr<state_estimation_parameters> StateEstimationParameters::to_c_struct() const {
    state_estimation_parameters* res = new state_estimation_parameters();
    res->voltage_init_mode = static_cast<int>(voltage_init_mode);
    res->zero_injection_mode = static_cast<int>(zero_injection_mode);
    res->bus_injection_policy = static_cast<int>(bus_injection_policy);
    res->duplicate_measurement_policy = static_cast<int>(duplicate_measurement_policy);
    res->unobservable_policy = static_cast<int>(unobservable_policy);
    res->component_mode = static_cast<int>(component_mode);
    res->relative_standard_deviation_floor = relative_standard_deviation_floor;
    res->residual_threshold = residual_threshold;
    res->write_results_to_network = (unsigned char) write_results_to_network;

    providerParametersToCStruct(res->provider_parameters, provider_parameters_keys, provider_parameters_values);

    //Memory has been allocated here on C side, we need to clean it up on C side (not java side)
    return std::shared_ptr<state_estimation_parameters>(res, [](state_estimation_parameters* ptr){
        deleteStateEstimationParameters(ptr);
        delete ptr;
    });
}

void setDefaultStateEstimationProvider(const std::string& stateEstimationProvider) {
    PowsyblCaller::get()->callJava<>(::setDefaultStateEstimationProvider, (char*) stateEstimationProvider.data());
}

std::string getDefaultStateEstimationProvider() {
    return toString(PowsyblCaller::get()->callJava<char*>(::getDefaultStateEstimationProvider));
}

std::vector<std::string> getStateEstimationProviderNames() {
    auto providersArrayPtr = PowsyblCaller::get()->callJava<array*>(::getStateEstimationProviderNames);
    ToStringVector providers(providersArrayPtr);
    return providers.get();
}

std::vector<std::string> getStateEstimationProviderParametersNames(const std::string& stateEstimationProvider) {
    auto providerParametersArrayPtr = pypowsybl::PowsyblCaller::get()->callJava<array*>(::getStateEstimationProviderParametersNames, (char*) stateEstimationProvider.c_str());
    ToStringVector providerParameters(providerParametersArrayPtr);
    return providerParameters.get();
}

StateEstimationParameters* createStateEstimationParameters() {
    state_estimation_parameters* parameters_ptr = PowsyblCaller::get()->callJava<state_estimation_parameters*>(::createStateEstimationParameters);
    auto parameters = std::shared_ptr<state_estimation_parameters>(parameters_ptr, [](state_estimation_parameters* ptr){
        PowsyblCaller::get()->callJava(::freeStateEstimationParameters, ptr);
    });
    return new StateEstimationParameters(parameters.get());
}

JavaHandle runStateEstimation(const JavaHandle& network, const StateEstimationParameters& parameters, const std::string& provider, JavaHandle* reportNode) {
    auto c_parameters = parameters.to_c_struct();
    return PowsyblCaller::get()->callJava<JavaHandle>(::runStateEstimation, network, c_parameters.get(), (char *) provider.data(), (reportNode == nullptr) ? nullptr : *reportNode);
}

std::string getStateEstimationResultStatus(const JavaHandle& stateEstimationResult) {
    return toString(PowsyblCaller::get()->callJava<char*>(::getStateEstimationResultStatus, stateEstimationResult));
}

SeriesArray* getStateEstimationComponentResults(const JavaHandle& stateEstimationResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getStateEstimationComponentResults, stateEstimationResult));
}

SeriesArray* getStateEstimationBusResults(const JavaHandle& stateEstimationResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getStateEstimationBusResults, stateEstimationResult));
}

SeriesArray* getStateEstimationMeasurementResults(const JavaHandle& stateEstimationResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getStateEstimationMeasurementResults, stateEstimationResult));
}

SeriesArray* getStateEstimationQuantityAccuracies(const JavaHandle& stateEstimationResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getStateEstimationQuantityAccuracies, stateEstimationResult));
}

JavaHandle runObservabilityAnalysis(const JavaHandle& network, const StateEstimationParameters& parameters, const std::string& provider, JavaHandle* reportNode) {
    auto c_parameters = parameters.to_c_struct();
    return PowsyblCaller::get()->callJava<JavaHandle>(::runObservabilityAnalysis, network, c_parameters.get(), (char *) provider.data(), (reportNode == nullptr) ? nullptr : *reportNode);
}

std::string getObservabilityResultStatus(const JavaHandle& observabilityResult) {
    return toString(PowsyblCaller::get()->callJava<char*>(::getObservabilityResultStatus, observabilityResult));
}

std::string getObservabilityResultStatusText(const JavaHandle& observabilityResult) {
    return toString(PowsyblCaller::get()->callJava<char*>(::getObservabilityResultStatusText, observabilityResult));
}

SeriesArray* getObservabilityIslands(const JavaHandle& observabilityResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getObservabilityIslands, observabilityResult));
}

SeriesArray* getObservabilityElements(const JavaHandle& observabilityResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getObservabilityElements, observabilityResult));
}

SeriesArray* getObservabilityRedundancies(const JavaHandle& observabilityResult) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getObservabilityRedundancies, observabilityResult));
}

JavaHandle createVoltageInitializerParams() {
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::createVoltageInitializerParams);
}

void voltageInitializerAddSpecificLowVoltageLimits(const JavaHandle& paramsHandle, const std::string& voltageLevelId, bool isRelative, double limit) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerAddSpecificLowVoltageLimits, paramsHandle, (char*) voltageLevelId.c_str(), isRelative, limit);
}

void voltageInitializerAddSpecificHighVoltageLimits(const JavaHandle& paramsHandle, const std::string& voltageLevelId, bool isRelative, double limit) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerAddSpecificHighVoltageLimits, paramsHandle, (char*) voltageLevelId.c_str(), isRelative, limit);
}

void voltageInitializerAddVariableShuntCompensators(const JavaHandle& paramsHandle, const std::string& idPtr) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerAddVariableShuntCompensators, paramsHandle, (char*) idPtr.c_str());
}

void voltageInitializerAddConstantQGenerators(const JavaHandle& paramsHandle, const std::string& idPtr) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerAddConstantQGenerators, paramsHandle, (char*) idPtr.c_str());
}

void voltageInitializerAddVariableTwoWindingsTransformers(const JavaHandle& paramsHandle, const std::string& idPtr) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerAddVariableTwoWindingsTransformers, paramsHandle, (char*) idPtr.c_str());
}

void voltageInitializerAddConfiguredReactiveSlackBuses(const JavaHandle& paramsHandle, const std::string& idPtr) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerAddConfiguredReactiveSlackBuses, paramsHandle, (char*) idPtr.c_str());
}

void voltageInitializerSetObjectiveDistance(const JavaHandle& paramsHandle, double dist) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetObjectiveDistance, paramsHandle, dist);
}

void voltageInitializerSetLogLevelAmpl(const JavaHandle& paramsHandle, VoltageInitializerLogLevelAmpl logLevelAmpl) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetLogLevelAmpl, paramsHandle, logLevelAmpl);
}

void voltageInitializerSetLogLevelSolver(const JavaHandle& paramsHandle, VoltageInitializerLogLevelSolver logLevelSolver) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetLogLevelSolver, paramsHandle, logLevelSolver);
}

void voltageInitializerSetReactiveSlackBusesMode(const JavaHandle& paramsHandle, VoltageInitializerReactiveSlackBusesMode reactiveSlackBusesMode) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetReactiveSlackBusesMode, paramsHandle, reactiveSlackBusesMode);
}

void voltageInitializerSetMinPlausibleLowVoltageLimit(const JavaHandle& paramsHandle, double min_plausible_low_voltage_limit) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetMinPlausibleLowVoltageLimit, paramsHandle, min_plausible_low_voltage_limit);
}

void voltageInitializerSetMaxPlausibleHighVoltageLimit(const JavaHandle& paramsHandle, double max_plausible_high_voltage_limit) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetMaxPlausibleHighVoltageLimit, paramsHandle, max_plausible_high_voltage_limit);
}

void voltageInitializerSetActivePowerVariationRate(const JavaHandle& paramsHandle, double active_power_variation_rate) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetActivePowerVariationRate, paramsHandle, active_power_variation_rate);
}

void voltageInitializerSetMinPlausibleActivePowerThreshold(const JavaHandle& paramsHandle, double min_plausible_active_power_threshold) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetMinPlausibleActivePowerThreshold, paramsHandle, min_plausible_active_power_threshold);
}

void voltageInitializerSetLowImpedanceThreshold(const JavaHandle& paramsHandle, double low_impedance_threshold) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetLowImpedanceThreshold, paramsHandle, low_impedance_threshold);
}

void voltageInitializerSetMinNominalVoltageIgnoredBus(const JavaHandle& paramsHandle, double min_nominal_voltage_ignored_bus) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetMinNominalVoltageIgnoredBus, paramsHandle, min_nominal_voltage_ignored_bus);
}

void voltageInitializerSetMinNominalVoltageIgnoredVoltageBounds(const JavaHandle& paramsHandle, double min_nominal_voltage_ignored_voltage_bounds) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetMinNominalVoltageIgnoredVoltageBounds, paramsHandle, min_nominal_voltage_ignored_voltage_bounds);
}

void voltageInitializerSetMaxPlausiblePowerLimit(const JavaHandle& paramsHandle, double max_plausible_power_limit) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetMaxPlausiblePowerLimit, paramsHandle, max_plausible_power_limit);
}

void voltageInitializerSetDefaultMinimalQPRange(const JavaHandle& paramsHandle, double default_minimal_qp_range) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetDefaultMinimalQPRange, paramsHandle, default_minimal_qp_range);
}

void voltageInitializerSetHighActivePowerDefaultLimit(const JavaHandle& paramsHandle, double high_active_power_default_limit) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetHighActivePowerDefaultLimit, paramsHandle, high_active_power_default_limit);
}

void voltageInitializerSetLowActivePowerDefaultLimit(const JavaHandle& paramsHandle, double low_active_power_default_limit) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetLowActivePowerDefaultLimit, paramsHandle, low_active_power_default_limit);
}

void voltageInitializerSetDefaultQmaxPmaxRatio(const JavaHandle& paramsHandle, double default_qmax_pmax_ratio) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetDefaultQmaxPmaxRatio, paramsHandle, default_qmax_pmax_ratio);
}

void voltageInitializerSetDefaultVariableScalingFactor(const JavaHandle& paramsHandle, double defaultVariableScalingFactor) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetDefaultVariableScalingFactor, paramsHandle, defaultVariableScalingFactor);
}

void voltageInitializerSetDefaultConstraintScalingFactor(const JavaHandle& paramsHandle, double defaultConstraintScalingFactor) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetDefaultConstraintScalingFactor, paramsHandle, defaultConstraintScalingFactor);
}

void voltageInitializerSetReactiveSlackVariableScalingFactor(const JavaHandle& paramsHandle, double reactiveSlackVariableScalingFactor) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetReactiveSlackVariableScalingFactor, paramsHandle, reactiveSlackVariableScalingFactor);
}

void voltageInitializerSetTwoWindingTransformerRatioVariableScalingFactor(const JavaHandle& paramsHandle, double twoWindingTransformerRatioVariableScalingFactor) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetTwoWindingTransformerRatioVariableScalingFactor, paramsHandle, twoWindingTransformerRatioVariableScalingFactor);
}

void voltageInitializerSetPenaltyInvestReaNeg(const JavaHandle& paramsHandle, double penaltyInvestReaNeg) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetPenaltyInvestReaNeg, paramsHandle, penaltyInvestReaNeg);
}

void voltageInitializerSetPenaltyInvestReaPos(const JavaHandle& paramsHandle, double penaltyInvestReaPos) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetPenaltyInvestReaPos, paramsHandle, penaltyInvestReaPos);
}

void voltageInitializerSetPenaltyActivePower(const JavaHandle& paramsHandle, double penaltyActivePower) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetPenaltyActivePower, paramsHandle, penaltyActivePower);
}

void voltageInitializerSetPenaltyUnitsReactive(const JavaHandle& paramsHandle, double penaltyUnitsReactive) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetPenaltyUnitsReactive, paramsHandle, penaltyUnitsReactive);
}

void voltageInitializerSetPenaltyTransfoRatio(const JavaHandle& paramsHandle, double penaltyTransfoRatio) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetPenaltyTransfoRatio, paramsHandle, penaltyTransfoRatio);
}

void voltageInitializerSetPenaltyVoltageTargetRatio(const JavaHandle& paramsHandle, double penaltyVoltageTargetRatio) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetPenaltyVoltageTargetRatio, paramsHandle, penaltyVoltageTargetRatio);
}

void voltageInitializerSetPenaltyVoltageTargetData(const JavaHandle& paramsHandle, double penaltyVoltageTargetData) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerSetPenaltyVoltageTargetData, paramsHandle, penaltyVoltageTargetData);
}

void voltageInitializerApplyAllModifications(const JavaHandle& resultHandle, const JavaHandle& networkHandle) {
    pypowsybl::PowsyblCaller::get()->callJava(::voltageInitializerApplyAllModifications, resultHandle, networkHandle);
}

VoltageInitializerStatus voltageInitializerGetStatus(const JavaHandle& resultHandle) {
    return pypowsybl::PowsyblCaller::get()->callJava<VoltageInitializerStatus>(::voltageInitializerGetStatus, resultHandle);
}

std::map<std::string, std::string> voltageInitializerGetIndicators(const JavaHandle& resultHandle) {
    string_map* indicators = pypowsybl::PowsyblCaller::get()->callJava<string_map*>(::voltageInitializerGetIndicators, resultHandle);
    return convertMapStructToStdMap(indicators);
}

JavaHandle runVoltageInitializer(bool debug, const JavaHandle& networkHandle, const JavaHandle& paramsHandle) {
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::runVoltageInitializer, debug, networkHandle, paramsHandle);
}

JavaHandle createRao() {
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::createRao);
}

RaoComputationStatus getRaoResultStatus(const JavaHandle& raoResult) {
    return pypowsybl::PowsyblCaller::get()->callJava<RaoComputationStatus>(::getRaoResultStatus, raoResult);
}

SeriesArray* getFlowCnecResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getFlowCnecResults, cracHandle, resultHandle));
}

SeriesArray* getAngleCnecResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getAngleCnecResults, cracHandle, resultHandle));
}

SeriesArray* getVoltageCnecResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getVoltageCnecResults, cracHandle, resultHandle));
}

SeriesArray* getRemedialActionResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getRemedialActionResults, cracHandle, resultHandle));
}

SeriesArray* getNetworkActionResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNetworkActionResults, cracHandle, resultHandle));
}

SeriesArray* getPstRangeActionResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getPstRangeActionResults, cracHandle, resultHandle));
}

SeriesArray* getRangeActionResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getRangeActionResults, cracHandle, resultHandle));
}

SeriesArray* getCostResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCostResults, cracHandle, resultHandle));
}

SeriesArray* getGlobalCostResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getGlobalCostResults, cracHandle, resultHandle));
}

SeriesArray* getCostResultsForTimestamp(const JavaHandle& cracHandle, const JavaHandle& resultHandle, const std::string& timestamp) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCostResultsForTimestamp, cracHandle, resultHandle, (char*) timestamp.c_str()));
}

std::vector<std::string> getVirtualCostNames(const JavaHandle& resultHandle) {
    auto virtulCostArrayPtr = pypowsybl::PowsyblCaller::get()->callJava<array*>(::getVirtualCostNames, resultHandle);
    ToStringVector virtalCosts(virtulCostArrayPtr);
    return virtalCosts.get();
}

SeriesArray* getVirtualCostsResults(const JavaHandle& cracHandle, const JavaHandle& resultHandle, const std::string& virtualCostName) {
    return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getVirtualCostResults, cracHandle, resultHandle, (char*) virtualCostName.c_str()));
}

SeriesArray* getInstants(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getInstants, cracHandle));
}

SeriesArray* getMaxRemedialActionsUsageLimits(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getMaxRemedialActionsUsageLimits, cracHandle));
}

SeriesArray* getMaxTopologicalActionsPerTsoUsageLimits(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getMaxTopologicalActionsPerTsoUsageLimits, cracHandle));
}

SeriesArray* getMaxPstActionsPerTsoUsageLimits(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getMaxPstActionsPerTsoUsageLimits, cracHandle));
}

SeriesArray* getMaxRemedialActionsPerTsoUsageLimits(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getMaxRemedialActionsPerTsoUsageLimits, cracHandle));
}

SeriesArray* getMaxElementaryActionsPerTsoUsageLimits(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getMaxElementaryActionsPerTsoUsageLimits, cracHandle));
}

SeriesArray* getCracContingencies(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracContingencies, cracHandle));
}

SeriesArray* getCracContingencyElements(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracContingencyElements, cracHandle));
}

SeriesArray* getFlowCnecs(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getFlowCnecs, cracHandle));
}

SeriesArray* getAngleCnecs(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getAngleCnecs, cracHandle));
}

SeriesArray* getVoltageCnecs(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getVoltageCnecs, cracHandle));
}

SeriesArray* getThresholds(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getThresholds, cracHandle));
}

SeriesArray* getCracPstRangeActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracPstRangeActions, cracHandle));
}

SeriesArray* getCracHvdcRangeActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracHvdcRangeActions, cracHandle));
}

SeriesArray* getCracInjectionRangeActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracInjectionRangeActions, cracHandle));
}

SeriesArray* getNetworkElementIdsAndKeys(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getNetworkElementIdsAndKeys, cracHandle));
}

SeriesArray* getCracCounterTradeRangeActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracCounterTradeRangeActions, cracHandle));
}

SeriesArray* getCracCounterTradeConnectedAreas(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracCounterTradeConnectedAreas, cracHandle));
}

SeriesArray* getCracRangeActionRanges(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracRangeActionRanges, cracHandle));
}

SeriesArray* getCracNetworkActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracNetworkActions, cracHandle));
}

SeriesArray* getCracTerminalConnectionActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracTerminalConnectionActions, cracHandle));
}

SeriesArray* getCracPstTapPositionActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracPstTapPositionActions, cracHandle));
}

SeriesArray* getCracGeneratorActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracGeneratorActions, cracHandle));
}

SeriesArray* getCracLoadActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracLoadActions, cracHandle));
}

SeriesArray* getCracBoundaryLineActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracBoundaryLineActions, cracHandle));
}

SeriesArray* getCracShuntCompensatorPositionActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracShuntCompensatorPositionActions, cracHandle));
}

SeriesArray* getCracSwitchActions(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracSwitchActions, cracHandle));
}

SeriesArray* getCracSwitchPairs(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getCracSwitchPairs, cracHandle));
}

SeriesArray* getOnInstantUsageRules(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getOnInstantUsageRules, cracHandle));
}

SeriesArray* getOnContingencyStateUsageRules(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getOnContingencyStateUsageRules, cracHandle));
}

SeriesArray* getOnConstraintUsageRules(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getOnConstraintUsageRules, cracHandle));
}

SeriesArray* getOnFlowConstraintInCountryUsageRules(const JavaHandle& cracHandle) {
  return new SeriesArray(PowsyblCaller::get()->callJava<array*>(::getOnFlowConstraintInCountryUsageRules, cracHandle));
}

JavaHandle getCrac(const JavaHandle& raoContext) {
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::getCrac, raoContext);
}

void setLoopFlowGlsk(const JavaHandle& raoContext, const JavaHandle& glsk) {
    pypowsybl::PowsyblCaller::get()->callJava(::setLoopFlowGlsk, raoContext, glsk);
}

void setMonitoringGlsk(const JavaHandle& raoContext, const JavaHandle& glsk) {
    pypowsybl::PowsyblCaller::get()->callJava(::setMonitoringGlsk, raoContext, glsk);
}

JavaHandle runRaoWithParameters(const JavaHandle& networkHandle, const JavaHandle& cracHandle, const JavaHandle& raoHandle, const RaoParameters& parameters) {
    auto c_parameters = parameters.to_c_struct();
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::runRao, networkHandle, cracHandle, raoHandle, c_parameters.get());
}

JavaHandle runVoltageMonitoring(const JavaHandle& networkHandle, const JavaHandle& resultHandle, const JavaHandle& cracHandle, const JavaHandle& contextHandle, const RaoParameters& parameters, const std::string& provider) {
    auto c_rao_parameters = parameters.to_c_struct();
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::runVoltageMonitoring, networkHandle, resultHandle, cracHandle, contextHandle, c_rao_parameters.get(), (char *) provider.data());
}

JavaHandle runAngleMonitoring(const JavaHandle& networkHandle, const JavaHandle& resultHandle, const JavaHandle& cracHandle, const JavaHandle& contextHandle, const RaoParameters& parameters, const std::string& provider) {
    auto c_rao_parameters = parameters.to_c_struct();
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::runAngleMonitoring, networkHandle, resultHandle, cracHandle, contextHandle, c_rao_parameters.get(), (char *) provider.data());
}

JavaHandle runMarmot(const std::vector<std::string>& timestamps, std::vector<JavaHandle>& networks, std::vector<JavaHandle>& cracs,
                     const RaoParameters& parameters, const JavaHandle& constraints) {
    auto c_parameters = parameters.to_c_struct();
    int count = timestamps.size();
    ToCharPtrPtr timestampsPtr(timestamps);
    std::vector<void*> networksPtrs = objectHandleVectorToPtrs(networks);
    std::vector<void*> cracPtrs = objectHandleVectorToPtrs(cracs);
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::runMarmot, timestampsPtr.get(), (void**) networksPtrs.data(), (void**) cracPtrs.data(), count, c_parameters.get(), constraints);
}


JavaHandle createDefaultRaoParameters() {
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::createDefaultRaoParameters);
}

JavaHandle createGrid2opBackend(const JavaHandle& networkHandle, bool considerOpenBranchReactiveFlow, bool checkIsolatedAndDisconnectedInjections, int busesPerVoltageLevel, bool connectAllElementsToFirstBus) {
    return pypowsybl::PowsyblCaller::get()->callJava<JavaHandle>(::createGrid2opBackend, networkHandle, considerOpenBranchReactiveFlow, checkIsolatedAndDisconnectedInjections, busesPerVoltageLevel, connectAllElementsToFirstBus);
}

void freeGrid2opBackend(const JavaHandle& backendHandle) {
    pypowsybl::PowsyblCaller::get()->callJava(::freeGrid2opBackend, backendHandle);
}

std::vector<std::string> getGrid2opStringValue(const JavaHandle& backendHandle, Grid2opStringValueType valueType) {
    auto stringValueArrayPtr = pypowsybl::PowsyblCaller::get()->callJava<array*>(::getGrid2opStringValue, backendHandle, valueType);
    return toVector<std::string>(stringValueArrayPtr); // do not release, will be done when freeing backend
}

array* getGrid2opIntegerValue(const JavaHandle& backendHandle, Grid2opIntegerValueType valueType) {
    return pypowsybl::PowsyblCaller::get()->callJava<array*>(::getGrid2opIntegerValue, backendHandle, valueType); // do not release, will be done when freeing backend
}

array* getGrid2opDoubleValue(const JavaHandle& backendHandle, Grid2opDoubleValueType valueType) {
    return pypowsybl::PowsyblCaller::get()->callJava<array*>(::getGrid2opDoubleValue, backendHandle, valueType); // do not release, will be done when freeing backend
}

void updateGrid2opDoubleValue(const JavaHandle& backendHandle, Grid2opUpdateDoubleValueType valueType, double* valuePtr, int* changedPtr) {
    pypowsybl::PowsyblCaller::get()->callJava(::updateGrid2opDoubleValue, backendHandle, valueType, valuePtr, changedPtr);
}

void updateGrid2opIntegerValue(const JavaHandle& backendHandle, Grid2opUpdateIntegerValueType valueType, int* valuePtr, int* changedPtr) {
    pypowsybl::PowsyblCaller::get()->callJava(::updateGrid2opIntegerValue, backendHandle, valueType, valuePtr, changedPtr);
}

bool checkGrid2opIsolatedAndDisconnectedInjections(const JavaHandle& backendHandle) {
    return pypowsybl::PowsyblCaller::get()->callJava<bool>(::checkGrid2opIsolatedAndDisconnectedInjections, backendHandle);
}

LoadFlowComponentResultArray* runGrid2opLoadFlow(const JavaHandle& network, const LoadFlowParameters& parameters, JavaHandle* reportNode) {
    auto c_parameters = parameters.to_c_struct();
    return new LoadFlowComponentResultArray(PowsyblCaller::get()->callJava<array*>(::runGrid2opLoadFlow, network, c_parameters.get(),
        (reportNode == nullptr) ? nullptr : *reportNode));
}

}
