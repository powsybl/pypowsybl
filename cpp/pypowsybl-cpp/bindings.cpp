/**
 * Copyright (c) 2020-2022, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <pybind11/numpy.h>

//Necessary for PyPowsyblError, declared in a seperated shared library, to be correctly registered in pybind11
//Otherwise PyPowsyblError are not catched properly on python side
//see https://github.com/pybind/pybind11/issues/1272
namespace pypowsybl {
class PYBIND11_EXPORT PyPowsyblError;
}
#include "powsybl-cpp.h"
#include "pylogging.h"
#include <iostream>

namespace py = pybind11;

//Explicitly update log level on java side
void setLogLevelFromPythonLogger(pypowsybl::GraalVmGuard* guard, exception_handler* exc);

pypowsybl::JavaHandle loadNetworkFromBinaryBuffersPython(std::vector<py::buffer> byteBuffers, const std::map<std::string, std::string>& parameters, const std::vector<std::string>& postProcessors, pypowsybl::JavaHandle* reportNode, bool allowVariantMultiThreadAccess);
py::bytes saveNetworkToBinaryBufferPython(const pypowsybl::JavaHandle& network, const std::string& format, const std::map<std::string, std::string>& parameters, pypowsybl::JavaHandle* reportNode);
void updateNetworkFromBinaryBuffersPython(const pypowsybl::JavaHandle& network, std::vector<py::buffer> byteBuffers, const std::map<std::string, std::string>& parameters, const std::vector<std::string>& postProcessors, pypowsybl::JavaHandle* reportNode);


pypowsybl::JavaHandle loadCracSourceWithParameters(const pypowsybl::JavaHandle& networkHandle, const py::buffer& crac, const std::string& filename, const py::buffer& parameters);
pypowsybl::JavaHandle loadGlskSource(const py::buffer& glsk);
pypowsybl::JavaHandle loadResultSource(const pypowsybl::JavaHandle& cracHandle, const py::buffer& result);
pypowsybl::RaoParameters* loadRaoParametersFromBuffer(const py::buffer& parameters);
pypowsybl::JavaHandle loadTimeCoupledConstraintsSource(const py::buffer& timeCoupledConstraintsBuffer);

py::bytes saveRaoParametersToBinaryBuffer(const pypowsybl::RaoParameters& rao_parameters);
py::bytes saveRaoResultsToBinaryBuffer(const pypowsybl::JavaHandle& raoContext, const pypowsybl::JavaHandle& crac);

void runLoadFlowAsyncPython(const pypowsybl::JavaHandle& network, const std::string& variantId,
                            const pypowsybl::LoadFlowParameters& parameters, const std::string& provider,
                            pypowsybl::JavaHandle* reportNode, py::object resultsFuture);

template<typename T>
void bindArray(py::module_& m, const std::string& className) {
    py::class_<T>(m, className.c_str())
            .def("__len__", [](const T& a) {
                return a.length();
            })
            .def("__iter__", [](T& a) {
                return py::make_iterator(a.begin(), a.end());
            }, py::keep_alive<0, 1>())
            .def("__getitem__", [](T& a, size_t index) {
                if (index >= a.length()) {
                    throw pypowsybl::PyPowsyblError("Index out of bounds.");
                }
                return *(a.begin() + index);
            }, py::keep_alive<0, 1>());
}

void deleteDataframe(dataframe* df) {
    for (int indice = 0 ; indice < df->series_count; indice ++) {
        series* column = df->series + indice;
        if (column->type == 0) {
            pypowsybl::deleteCharPtrPtr((char**) column->data.ptr, column->data.length);
        } else if (column->type == 1) {
            delete[] (double*) column->data.ptr;
        } else if (column->type == 2 || column->type == 3) {
            delete[] (int*) column->data.ptr;
        }
        delete[] column->name;
    }
    delete[] df->series;
    delete df;
}

std::shared_ptr<dataframe> createDataframe(py::list columnsValues, const std::vector<std::string>& columnsNames, const std::vector<int>& columnsTypes, const std::vector<bool>& isIndex) {
    int columnsNumber = columnsNames.size();
    std::shared_ptr<dataframe> dataframe(new ::dataframe(), ::deleteDataframe);
    series* columns = new series[columnsNumber]();
    for (int indice = 0 ; indice < columnsNumber ; indice ++ ) {
        series* column = columns + indice;
        py::str name = (py::str) columnsNames[indice];
        column->name = strdup(((std::string) name).c_str());
        column->index = int(isIndex[indice]);
        int type = columnsTypes[indice];
        column->type = type;
        if (type == 0) {
            try {
                std::vector<std::string> values = py::cast<std::vector<std::string>>(columnsValues[indice]);
                column->data.length = values.size();
                column->data.ptr = pypowsybl::copyVectorStringToCharPtrPtr(values);
            }
            catch(const py::cast_error& e) {
                throw pypowsybl::PyPowsyblError("Data of column \"" + columnsNames[indice] + "\" has the wrong type, expected string");
            }
        } else if (type == 1) {
            try {
                std::vector<double> values = py::cast<std::vector<double>>(columnsValues[indice]);
                column->data.length = values.size();
                column->data.ptr = pypowsybl::copyVectorDouble(values);
            }
            catch(const py::cast_error& e) {
                throw pypowsybl::PyPowsyblError("Data of column \"" + columnsNames[indice] + "\" has the wrong type, expected float");
            }
        } else if (type == 2 || type == 3) {
            try {
                std::vector<int> values = py::cast<std::vector<int>>(columnsValues[indice]);
                column->data.length = values.size();
                column->data.ptr = pypowsybl::copyVectorInt(values);
            }
            catch(const py::cast_error& e) {
                std::string expected = type == 2 ? "int" : "bool";
                throw pypowsybl::PyPowsyblError("Data of column \"" + columnsNames[indice] + "\" has the wrong type, expected " + expected);
            }
        }
    }
    dataframe->series_count = columnsNumber;
    dataframe->series = columns;
    return dataframe;
}

std::shared_ptr<dataframe_array> createDataframeArray(const std::vector<dataframe*>& dataframes) {
    std::shared_ptr<dataframe_array> dataframeArray(new dataframe_array(), [](dataframe_array* dataframeToDestroy){
        delete[] dataframeToDestroy->dataframes;
        delete dataframeToDestroy;
    });
    dataframe* dataframesFinal = new dataframe[dataframes.size()];
    for (int indice = 0 ; indice < dataframes.size() ; indice ++) {
        dataframesFinal[indice] = *dataframes[indice];
    }
    dataframeArray->dataframes = dataframesFinal;
    dataframeArray->dataframes_count = dataframes.size();
    return dataframeArray;
}

void createElementBind(pypowsybl::JavaHandle network, const std::vector<dataframe*>& dataframes, element_type elementType) {
    std::shared_ptr<dataframe_array> dataframeArray = ::createDataframeArray(dataframes);
    pypowsybl::createElement(network, dataframeArray.get(), elementType);
}

void createNetworkModificationBind(pypowsybl::JavaHandle network, const std::vector<dataframe*>& dataframes, network_modification_type networkModificationType, bool throwException, pypowsybl::JavaHandle* reportNode) {
    std::shared_ptr<dataframe_array> dataframeArray = ::createDataframeArray(dataframes);
    pypowsybl::createNetworkModification(network, dataframeArray.get(), networkModificationType, throwException, reportNode);
}

void createExtensionsBind(pypowsybl::JavaHandle network, const std::vector<dataframe*>& dataframes, std::string& name) {
    std::shared_ptr<dataframe_array> dataframeArray = ::createDataframeArray(dataframes);
    pypowsybl::createExtensions(network, dataframeArray.get(), name);
}

void addDynamicMappingsBind(pypowsybl::JavaHandle dynamic_mapping_handle, std::string category_name, const std::vector<dataframe*>& dataframes) {
    std::shared_ptr<dataframe_array> dataframeArray = ::createDataframeArray(dataframes);
    pypowsybl::addDynamicMappings(dynamic_mapping_handle, category_name, dataframeArray.get());
}

template<typename T>
py::array seriesAsNumpyArray(const series& series) {
	//Last argument is to bind lifetime of series to the returned array
    return py::array(py::dtype::of<T>(), series.data.length, series.data.ptr, py::cast(series));
}

py::memoryview pyGetGrid2opIntegerValue(const pypowsybl::JavaHandle& backendHandle, Grid2opIntegerValueType valueType) {
    ::array* array = pypowsybl::getGrid2opIntegerValue(backendHandle, valueType);
    return py::memoryview::from_buffer(
            static_cast<int*>(array->ptr),
            { array->length },
            { sizeof(int) }
    );
}

py::memoryview pyGetGrid2opDoubleValue(const pypowsybl::JavaHandle& backendHandle, Grid2opDoubleValueType valueType) {
    ::array* array = pypowsybl::getGrid2opDoubleValue(backendHandle, valueType);
    return py::memoryview::from_buffer(
            static_cast<double*>(array->ptr),
            { array->length },
            { sizeof(double) }
    );
}

void pyUpdateGrid2opDoubleValue(const pypowsybl::JavaHandle& backendHandle, Grid2opUpdateDoubleValueType valueType,
                                py::array_t<double, py::array::c_style | py::array::forcecast> value_array,
                                py::array_t<int, py::array::c_style | py::array::forcecast> changed_array) {
    pypowsybl::updateGrid2opDoubleValue(backendHandle, valueType, value_array.mutable_data(), changed_array.mutable_data());
}

void pyUpdateGrid2opIntegerValue(const pypowsybl::JavaHandle& backendHandle, Grid2opUpdateIntegerValueType valueType,
                                 py::array_t<int, py::array::c_style | py::array::forcecast> value_array,
                                 py::array_t<int, py::array::c_style | py::array::forcecast> changed_array) {
    pypowsybl::updateGrid2opIntegerValue(backendHandle, valueType, value_array.mutable_data(), changed_array.mutable_data());
}

void dynamicSimulationBindings(py::module_& m) {

    py::enum_<OutputVariableType>(m, "OutputVariableType")
             .value("CURVE", OutputVariableType::CURVE)
             .value("FINAL_STATE", OutputVariableType::FINAL_STATE);

    py::enum_<DynamicSimulationStatus>(m, "DynamicSimulationStatus")
                 .value("SUCCESS", DynamicSimulationStatus::DYNAMIC_SIMULATION_SUCCESS)
                 .value("FAILURE", DynamicSimulationStatus::DYNAMIC_SIMULATION_FAILURE);

    //entrypoints for constructors
    m.def("create_dynamic_simulation_context", &pypowsybl::createDynamicSimulationContext);
    m.def("create_dynamic_model_mapping", &pypowsybl::createDynamicModelMapping);
    m.def("create_timeseries_mapping", &pypowsybl::createTimeseriesMapping);
    m.def("create_event_mapping", &pypowsybl::createEventMapping);

    //running simulations
    m.def("run_dynamic_simulation", &pypowsybl::runDynamicSimulation, py::call_guard<py::gil_scoped_release>(),
        py::arg("dynamic_model"), py::arg("network"), py::arg("dynamic_mapping"), py::arg("event_mapping"), py::arg("timeseries_mapping"), py::arg("parameters"), py::arg("report_node"));

    //model mapping
    m.def("add_dynamic_models_from_file", &pypowsybl::addDynamicModelsFromFile,
          py::arg("dynamic_mapping_handle"), py::arg("dynamic_models_file"));
    m.def("add_all_dynamic_mappings", ::addDynamicMappingsBind, py::arg("dynamic_mapping_handle"), py::arg("category_name"), py::arg("dataframes"));
    m.def("get_dynamic_mappings_meta_data", &pypowsybl::getDynamicMappingsMetaData, py::arg("category_name"));
    m.def("get_categories", &pypowsybl::getCategories);
    m.def("get_categories_information", &pypowsybl::getCategoriesInformation);
    m.def("get_supported_models", &pypowsybl::getSupportedModels, py::arg("category_name"));
    m.def("get_supported_models_information", &pypowsybl::getSupportedModelsInformation, py::arg("category_name"));

    // timeseries mapping
    m.def("add_output_variables", &pypowsybl::addOutputVariables, py::arg("output_variables_handle"), py::arg("dynamic_id"), py::arg("variables"), py::arg("output_variable_type"));

    // events mapping
    m.def("add_all_event_mappings", &pypowsybl::addEventMappings, py::arg("event_mapping_handle"), py::arg("event_name"), py::arg("mapping_df"));
    m.def("get_event_mappings_meta_data", &pypowsybl::getEventMappingsMetaData, py::arg("event_name"));
    m.def("get_events_information", &pypowsybl::getEventsInformation);

    // Simulation results
    m.def("get_dynamic_simulation_results_status", &pypowsybl::getDynamicSimulationResultsStatus, py::arg("result_handle"));
    m.def("get_dynamic_simulation_results_status_text", &pypowsybl::getDynamicSimulationResultsStatusText, py::arg("result_handle"));
    m.def("get_dynamic_curves", &pypowsybl::getDynamicCurves, py::arg("report_handle"));
    m.def("get_final_state_values", &pypowsybl::getFinalStateValues, py::arg("result_handle"));
    m.def("get_timeline", &pypowsybl::getTimeline, py::arg("result_handle"));
}

void voltageInitializerBinding(py::module_& m) {
    py::enum_<VoltageInitializerStatus>(m, "VoltageInitializerStatus")
        .value("OK", VoltageInitializerStatus::OK)
        .value("NOT_OK", VoltageInitializerStatus::NOT_OK);

    py::enum_<VoltageInitializerLogLevelAmpl>(m, "VoltageInitializerLogLevelAmpl")
        .value("DEBUG", VoltageInitializerLogLevelAmpl::LOG_AMPL_DEBUG)
        .value("INFO", VoltageInitializerLogLevelAmpl::LOG_AMPL_INFO)
        .value("WARNING", VoltageInitializerLogLevelAmpl::LOG_AMPL_WARNING)
        .value("ERROR", VoltageInitializerLogLevelAmpl::LOG_AMPL_ERROR);

    py::enum_<VoltageInitializerLogLevelSolver>(m, "VoltageInitializerLogLevelSolver")
        .value("NOTHING", VoltageInitializerLogLevelSolver::NOTHING)
        .value("ONLY_RESULTS", VoltageInitializerLogLevelSolver::ONLY_RESULTS)
        .value("EVERYTHING", VoltageInitializerLogLevelSolver::EVERYTHING);

    py::enum_<VoltageInitializerReactiveSlackBusesMode>(m, "VoltageInitializerReactiveSlackBusesMode")
        .value("CONFIGURED", VoltageInitializerReactiveSlackBusesMode::CONFIGURED)
        .value("NO_GENERATION", VoltageInitializerReactiveSlackBusesMode::NO_GENERATION)
        .value("ALL_BUSES", VoltageInitializerReactiveSlackBusesMode::ALL_BUSES);

    m.def("create_voltage_initializer_params", &pypowsybl::createVoltageInitializerParams);

    m.def("voltage_initializer_add_variable_shunt_compensators", &pypowsybl::voltageInitializerAddVariableShuntCompensators, py::arg("params_handle"), py::arg("id_ptr"));
    m.def("voltage_initializer_add_constant_q_generators", &pypowsybl::voltageInitializerAddConstantQGenerators, py::arg("params_handle"), py::arg("id_ptr"));
    m.def("voltage_initializer_add_variable_two_windings_transformers", &pypowsybl::voltageInitializerAddVariableTwoWindingsTransformers, py::arg("params_handle"), py::arg("id_ptr"));
    m.def("voltage_initializer_add_specific_low_voltage_limits", &pypowsybl::voltageInitializerAddSpecificLowVoltageLimits, py::arg("params_handle"), py::arg("voltage_level_id"), py::arg("is_relative"), py::arg("limit"));
    m.def("voltage_initializer_add_specific_high_voltage_limits", &pypowsybl::voltageInitializerAddSpecificHighVoltageLimits, py::arg("params_handle"), py::arg("voltage_level_id"), py::arg("is_relative"), py::arg("limit"));
    m.def("voltage_initializer_add_configured_reactive_slack_buses", &pypowsybl::voltageInitializerAddConfiguredReactiveSlackBuses, py::arg("params_handle"), py::arg("id_ptr"));

    m.def("voltage_initializer_set_objective_distance", &pypowsybl::voltageInitializerSetObjectiveDistance, py::arg("params_handle"), py::arg("dist"));

    m.def("voltage_initializer_set_default_variable_scaling_factor", &pypowsybl::voltageInitializerSetDefaultVariableScalingFactor, py::arg("params_handle"), py::arg("default_variable_scaling_factor"));
    m.def("voltage_initializer_set_default_constraint_scaling_factor", &pypowsybl::voltageInitializerSetDefaultConstraintScalingFactor, py::arg("params_handle"), py::arg("default_constraint_scaling_factor"));
    m.def("voltage_initializer_set_reactive_slack_variable_scaling_factor", &pypowsybl::voltageInitializerSetReactiveSlackVariableScalingFactor, py::arg("params_handle"), py::arg("reactive_slack_variable_scaling_factor"));
    m.def("voltage_initializer_set_twt_ratio_variable_scaling_factor", &pypowsybl::voltageInitializerSetTwoWindingTransformerRatioVariableScalingFactor, py::arg("params_handle"), py::arg("twt_ratio_variable_scaling_factor"));

    m.def("voltage_initializer_set_penalty_invest_rea_neg", &pypowsybl::voltageInitializerSetPenaltyInvestReaNeg, py::arg("params_handle"), py::arg("penalty_invest_rea_neg"));
    m.def("voltage_initializer_set_penalty_invest_rea_pos", &pypowsybl::voltageInitializerSetPenaltyInvestReaPos, py::arg("params_handle"), py::arg("penalty_invest_rea_pos"));
    m.def("voltage_initializer_set_penalty_active_power", &pypowsybl::voltageInitializerSetPenaltyActivePower, py::arg("params_handle"), py::arg("penalty_active_power"));
    m.def("voltage_initializer_set_penalty_units_reactive", &pypowsybl::voltageInitializerSetPenaltyUnitsReactive, py::arg("params_handle"), py::arg("penalty_units_reactive"));
    m.def("voltage_initializer_set_penalty_transfo_ratio", &pypowsybl::voltageInitializerSetPenaltyTransfoRatio, py::arg("params_handle"), py::arg("penalty_transfo_ratio"));
    m.def("voltage_initializer_set_penalty_voltage_target_ratio", &pypowsybl::voltageInitializerSetPenaltyVoltageTargetRatio, py::arg("params_handle"), py::arg("penalty_voltage_target_ratio"));
    m.def("voltage_initializer_set_penalty_voltage_target_data", &pypowsybl::voltageInitializerSetPenaltyVoltageTargetData, py::arg("params_handle"), py::arg("penalty_voltage_target_data"));

    m.def("run_voltage_initializer", &pypowsybl::runVoltageInitializer, py::arg("debug"), py::arg("network_handle"), py::arg("params_handle"));

    m.def("voltage_initializer_set_log_level_ampl", &pypowsybl::voltageInitializerSetLogLevelAmpl, py::arg("params_handle"), py::arg("log_level_ampl"));
    m.def("voltage_initializer_set_log_level_solver", &pypowsybl::voltageInitializerSetLogLevelSolver, py::arg("params_handle"), py::arg("log_level_solver"));
    m.def("voltage_initializer_set_reactive_slack_buses_mode", &pypowsybl::voltageInitializerSetReactiveSlackBusesMode, py::arg("params_handle"), py::arg("reactive_slack_buses_mode"));
    m.def("voltage_initializer_set_min_plausible_low_voltage_limit", &pypowsybl::voltageInitializerSetMinPlausibleLowVoltageLimit, py::arg("params_handle"), py::arg("min_plausible_low_voltage_limit"));
    m.def("voltage_initializer_set_max_plausible_high_voltage_limit", &pypowsybl::voltageInitializerSetMaxPlausibleHighVoltageLimit, py::arg("params_handle"), py::arg("max_plausible_high_voltage_limit"));
    m.def("voltage_initializer_set_active_power_variation_rate", &pypowsybl::voltageInitializerSetActivePowerVariationRate, py::arg("params_handle"), py::arg("active_power_variation_rate"));
    m.def("voltage_initializer_set_min_plausible_active_power_threshold", &pypowsybl::voltageInitializerSetMinPlausibleActivePowerThreshold, py::arg("params_handle"), py::arg("min_plausible_active_power_threshold"));
    m.def("voltage_initializer_set_low_impedance_threshold", &pypowsybl::voltageInitializerSetLowImpedanceThreshold, py::arg("params_handle"), py::arg("low_impedance_threshold"));
    m.def("voltage_initializer_set_min_nominal_voltage_ignored_bus", &pypowsybl::voltageInitializerSetMinNominalVoltageIgnoredBus, py::arg("params_handle"), py::arg("min_nominal_voltage_ignored_bus"));
    m.def("voltage_initializer_set_min_nominal_voltage_ignored_voltage_bounds", &pypowsybl::voltageInitializerSetMinNominalVoltageIgnoredVoltageBounds, py::arg("params_handle"), py::arg("min_nominal_voltage_ignored_voltage_bounds"));
    m.def("voltage_initializer_set_max_plausible_power_limit", &pypowsybl::voltageInitializerSetMaxPlausiblePowerLimit, py::arg("params_handle"), py::arg("max_plausible_power_limit"));
    m.def("voltage_initializer_set_high_active_power_default_limit", &pypowsybl::voltageInitializerSetHighActivePowerDefaultLimit, py::arg("params_handle"), py::arg("high_active_power_default_limit"));
    m.def("voltage_initializer_set_low_active_power_default_limit", &pypowsybl::voltageInitializerSetLowActivePowerDefaultLimit, py::arg("params_handle"), py::arg("low_active_power_default_limit"));
    m.def("voltage_initializer_set_default_minimal_qp_range", &pypowsybl::voltageInitializerSetDefaultMinimalQPRange, py::arg("params_handle"), py::arg("default_minimal_qp_range"));
    m.def("voltage_initializer_set_default_qmax_pmax_ratio", &pypowsybl::voltageInitializerSetDefaultQmaxPmaxRatio, py::arg("params_handle"), py::arg("default_qmax_pmax_ratio"));

    m.def("voltage_initializer_apply_all_modifications", &pypowsybl::voltageInitializerApplyAllModifications, py::arg("result_handle"), py::arg("network_handle"));
    m.def("voltage_initializer_get_status", &pypowsybl::voltageInitializerGetStatus, py::arg("result_handle"));
    m.def("voltage_initializer_get_indicators", &pypowsybl::voltageInitializerGetIndicators, py::arg("result_handle"));
}

PYBIND11_MODULE(_pypowsybl, m) {
    auto preJavaCall = [](pypowsybl::GraalVmGuard* guard, exception_handler* exc){
      setLogLevelFromPythonLogger(guard, exc);
    };
    auto postJavaCall = [](){
      py::gil_scoped_acquire acquire;
      if (PyErr_Occurred() != nullptr) {
        throw py::error_already_set();
      }
    };
    pypowsybl::init(preJavaCall, postJavaCall);
    m.doc() = "PowSyBl Python API";

    py::register_exception<pypowsybl::PyPowsyblError>(m, "PyPowsyblError");

    py::class_<pypowsybl::JavaHandle>(m, "JavaHandle");

    m.def("log_max_memory", &pypowsybl::logMaxMemory, "Log JVM max memory");

    m.def("set_java_library_path", &pypowsybl::setJavaLibraryPath, "Set java.library.path JVM property");

    m.def("set_config_read", &pypowsybl::setConfigRead, "Set config read mode");

    m.def("set_default_loadflow_provider", &pypowsybl::setDefaultLoadFlowProvider, "Set default loadflow provider", py::arg("provider"));

    m.def("set_default_security_analysis_provider", &pypowsybl::setDefaultSecurityAnalysisProvider, "Set default security analysis provider", py::arg("provider"));

    m.def("set_default_sensitivity_analysis_provider", &pypowsybl::setDefaultSensitivityAnalysisProvider, "Set default sensitivity analysis provider", py::arg("provider"));

    m.def("is_config_read", &pypowsybl::isConfigRead, "Get config read mode");

    m.def("get_default_loadflow_provider", &pypowsybl::getDefaultLoadFlowProvider, "Get default loadflow provider");

    m.def("get_default_security_analysis_provider", &pypowsybl::getDefaultSecurityAnalysisProvider, "Get default security analysis provider");

    m.def("get_default_sensitivity_analysis_provider", &pypowsybl::getDefaultSensitivityAnalysisProvider, "Get default sensitivity analysis provider");

    m.def("get_version_table", &pypowsybl::getVersionTable, "Get an ASCII table with all PowSybBl modules version");

    m.def("create_network", &pypowsybl::createNetwork, "Create an example network", py::arg("name"), py::arg("id"), py::arg("allow_variant_multi_thread_access"));

    m.def("update_switch_position", &pypowsybl::updateSwitchPosition, "Update a switch position");

    m.def("update_dc_switch_position", &pypowsybl::updateDcSwitchPosition, "Update a DC switch position");

    m.def("merge", &pypowsybl::merge, "Merge several networks");

    m.def("get_sub_network", &pypowsybl::getSubNetwork, "Get a sub network from its ID", py::arg("network"), py::arg("sub_network_id"));

    m.def("detach_sub_network", &pypowsybl::detachSubNetwork, "Detach a sub network from its parent", py::arg("sub_network"));

    m.def("flatten", &pypowsybl::flatten, "Remove the subnetworks structure from the current network", py::arg("network"));

    m.def("apply_solved_values", &pypowsybl::applySolvedValues, "Copy solved values to input", py::arg("network"));

    m.def("apply_solved_tap_and_section_count_values", &pypowsybl::applySolvedTapPositionAndSolvedSectionCount, "Copy solved values of tap position and section count to input", py::arg("network"));

    m.def("update_connectable_status", &pypowsybl::updateConnectableStatus, "Update a connectable (branch or injection) status");

    py::enum_<element_type>(m, "ElementType")
            .value("BUS", element_type::BUS)
            .value("BUS_FROM_BUS_BREAKER_VIEW", element_type::BUS_FROM_BUS_BREAKER_VIEW)
            .value("LINE", element_type::LINE)
            .value("TWO_WINDINGS_TRANSFORMER", element_type::TWO_WINDINGS_TRANSFORMER)
            .value("THREE_WINDINGS_TRANSFORMER", element_type::THREE_WINDINGS_TRANSFORMER)
            .value("GENERATOR", element_type::GENERATOR)
            .value("LOAD", element_type::LOAD)
            .value("GROUND", element_type::GROUND)
            .value("BATTERY", element_type::BATTERY)
            .value("SHUNT_COMPENSATOR", element_type::SHUNT_COMPENSATOR)
            .value("NON_LINEAR_SHUNT_COMPENSATOR_SECTION", element_type::NON_LINEAR_SHUNT_COMPENSATOR_SECTION)
            .value("LINEAR_SHUNT_COMPENSATOR_SECTION", element_type::LINEAR_SHUNT_COMPENSATOR_SECTION)
            .value("BOUNDARY_LINE", element_type::BOUNDARY_LINE)
            .value("BOUNDARY_LINE_GENERATION", element_type::BOUNDARY_LINE_GENERATION)
            .value("TIE_LINE", element_type::TIE_LINE)
            .value("LCC_CONVERTER_STATION", element_type::LCC_CONVERTER_STATION)
            .value("VSC_CONVERTER_STATION", element_type::VSC_CONVERTER_STATION)
            .value("STATIC_VAR_COMPENSATOR", element_type::STATIC_VAR_COMPENSATOR)
            .value("SWITCH", element_type::SWITCH)
            .value("VOLTAGE_LEVEL", element_type::VOLTAGE_LEVEL)
            .value("SUBSTATION", element_type::SUBSTATION)
            .value("BUSBAR_SECTION", element_type::BUSBAR_SECTION)
            .value("HVDC_LINE", element_type::HVDC_LINE)
            .value("RATIO_TAP_CHANGER_STEP", element_type::RATIO_TAP_CHANGER_STEP)
            .value("PHASE_TAP_CHANGER_STEP", element_type::PHASE_TAP_CHANGER_STEP)
            .value("RATIO_TAP_CHANGER", element_type::RATIO_TAP_CHANGER)
            .value("PHASE_TAP_CHANGER", element_type::PHASE_TAP_CHANGER)
            .value("REACTIVE_CAPABILITY_CURVE_POINT", element_type::REACTIVE_CAPABILITY_CURVE_POINT)
            .value("LOADING_LIMITS", element_type::LOADING_LIMITS)
            .value("VOLTAGE_ANGLE_LIMITS", element_type::VOLTAGE_ANGLE_LIMITS)
            .value("SELECTED_LOADING_LIMITS", element_type::SELECTED_LOADING_LIMITS)
            .value("MINMAX_REACTIVE_LIMITS", element_type::MINMAX_REACTIVE_LIMITS)
            .value("ALIAS", element_type::ALIAS)
            .value("IDENTIFIABLE", element_type::IDENTIFIABLE)
            .value("INJECTION", element_type::INJECTION)
            .value("BRANCH", element_type::BRANCH)
            .value("TERMINAL", element_type::TERMINAL)
            .value("SUB_NETWORK", element_type::SUB_NETWORK)
            .value("AREA", element_type::AREA)
            .value("AREA_VOLTAGE_LEVELS", element_type::AREA_VOLTAGE_LEVELS)
            .value("AREA_BOUNDARIES", element_type::AREA_BOUNDARIES)
            .value("INTERNAL_CONNECTION", element_type::INTERNAL_CONNECTION)
            .value("PROPERTIES", element_type::PROPERTIES)
            .value("DC_LINE", element_type::DC_LINE)
            .value("DC_NODE", element_type::DC_NODE)
            .value("VOLTAGE_SOURCE_CONVERTER", element_type::VOLTAGE_SOURCE_CONVERTER)
            .value("DC_GROUND", element_type::DC_GROUND)
            .value("DC_SWITCH", element_type::DC_SWITCH)
            .value("DC_BUS", element_type::DC_BUS)
            .value("OVERLOAD_MANAGEMENT_SYSTEM", element_type::OVERLOAD_MANAGEMENT_SYSTEM)
            .value("OVERLOAD_MANAGEMENT_SYSTEM_TRIPPING", element_type::OVERLOAD_MANAGEMENT_SYSTEM_TRIPPING)
            .value("DROOP_CURVE_SEGMENT", element_type::DROOP_CURVE_SEGMENT);

    py::enum_<filter_attributes_type>(m, "FilterAttributesType")
            .value("ALL_ATTRIBUTES", filter_attributes_type::ALL_ATTRIBUTES)
            .value("DEFAULT_ATTRIBUTES", filter_attributes_type::DEFAULT_ATTRIBUTES)
            .value("SELECTION_ATTRIBUTES", filter_attributes_type::SELECTION_ATTRIBUTES);

    py::enum_<validation_type>(m, "ValidationType")
            .value("FLOWS", validation_type::FLOWS)
            .value("GENERATORS", validation_type::GENERATORS)
            .value("BUSES", validation_type::BUSES)
            .value("SVCS", validation_type::SVCS)
            .value("SHUNTS", validation_type::SHUNTS)
            .value("TWTS", validation_type::TWTS)
            .value("TWTS3W", validation_type::TWTS3W);

    py::enum_<network_modification_type>(m, "NetworkModificationType")
            .value("VOLTAGE_LEVEL_TOPOLOGY_CREATION", network_modification_type::VOLTAGE_LEVEL_TOPOLOGY_CREATION)
            .value("CREATE_COUPLING_DEVICE", network_modification_type::CREATE_COUPLING_DEVICE)
            .value("CREATE_FEEDER_BAY", network_modification_type::CREATE_FEEDER_BAY)
            .value("CREATE_LINE_FEEDER", network_modification_type::CREATE_LINE_FEEDER)
            .value("CREATE_TWO_WINDINGS_TRANSFORMER_FEEDER", network_modification_type::CREATE_TWO_WINDINGS_TRANSFORMER_FEEDER)
            .value("CREATE_LINE_ON_LINE", network_modification_type::CREATE_LINE_ON_LINE)
            .value("REVERT_CREATE_LINE_ON_LINE", network_modification_type::REVERT_CREATE_LINE_ON_LINE)
            .value("CONNECT_VOLTAGE_LEVEL_ON_LINE", network_modification_type::CONNECT_VOLTAGE_LEVEL_ON_LINE)
            .value("REVERT_CONNECT_VOLTAGE_LEVEL_ON_LINE", network_modification_type::REVERT_CONNECT_VOLTAGE_LEVEL_ON_LINE)
            .value("REPLACE_TEE_POINT_BY_VOLTAGE_LEVEL_ON_LINE", network_modification_type::REPLACE_TEE_POINT_BY_VOLTAGE_LEVEL_ON_LINE);

    py::enum_<remove_modification_type>(m, "RemoveModificationType")
        .value("REMOVE_FEEDER", remove_modification_type::REMOVE_FEEDER)
        .value("REMOVE_VOLTAGE_LEVEL", remove_modification_type::REMOVE_VOLTAGE_LEVEL)
        .value("REMOVE_HVDC_LINE", remove_modification_type::REMOVE_HVDC_LINE);

    m.def("get_network_elements_ids", &pypowsybl::getNetworkElementsIds, "Get network elements ids for a given element type",
          py::arg("network"), py::arg("element_type"), py::arg("nominal_voltages"),
          py::arg("countries"), py::arg("main_connected_component"), py::arg("main_synchronous_component"),
          py::arg("not_connected_to_same_bus_at_both_sides"));

    m.def("get_network_import_formats", &pypowsybl::getNetworkImportFormats, "Get supported import formats");
    m.def("get_network_import_supported_extensions", &pypowsybl::getNetworkImportSupportedExtensions, "Get supported import extensions");
    m.def("get_network_export_formats", &pypowsybl::getNetworkExportFormats, "Get supported export formats");
    m.def("get_network_import_post_processors", &pypowsybl::getNetworkImportPostProcessors, "Get supported import post processors");

    m.def("get_loadflow_provider_names", &pypowsybl::getLoadFlowProviderNames, "Get supported loadflow providers");
    m.def("get_security_analysis_provider_names", &pypowsybl::getSecurityAnalysisProviderNames, "Get supported security analysis providers");
    m.def("get_sensitivity_analysis_provider_names", &pypowsybl::getSensitivityAnalysisProviderNames, "Get supported sensitivity analysis providers");

    m.def("create_importer_parameters_series_array", &pypowsybl::createImporterParametersSeriesArray, "Create a parameters series array for a given import format",
          py::arg("format"));

    m.def("create_exporter_parameters_series_array", &pypowsybl::createExporterParametersSeriesArray, "Create a parameters series array for a given export format",
          py::arg("format"));

    m.def("is_network_loadable", &pypowsybl::isNetworkLoadable, "Check if a file is a loadable network", py::call_guard<py::gil_scoped_release>(),
          py::arg("file"));

    m.def("load_network", &pypowsybl::loadNetwork, "Load a network from a file", py::call_guard<py::gil_scoped_release>(),
          py::arg("file"), py::arg("parameters"), py::arg("post_processors"), py::arg("report_node"), py::arg("allow_variant_multi_thread_access"));

    m.def("load_network_from_string", &pypowsybl::loadNetworkFromString, "Load a network from a string", py::call_guard<py::gil_scoped_release>(),
              py::arg("file_name"), py::arg("file_content"),py::arg("parameters"), py::arg("post_processors"), py::arg("report_node"), py::arg("allow_variant_multi_thread_access"));

    m.def("load_network_from_binary_buffers", loadNetworkFromBinaryBuffersPython, "Load a network from a list of binary buffer", py::call_guard<py::gil_scoped_release>(),
              py::arg("buffers"), py::arg("parameters"), py::arg("post_processors"), py::arg("report_node"), py::arg("allow_variant_multi_thread_access"));

    m.def("update_network", &pypowsybl::updateNetwork, "Update a network from a file", py::call_guard<py::gil_scoped_release>(),
          py::arg("network"), py::arg("file"), py::arg("parameters"), py::arg("post_processors"), py::arg("report_node"));

    m.def("update_network_from_binary_buffers", updateNetworkFromBinaryBuffersPython, "Update a network from a list of binary buffers",
        py::arg("network"), py::arg("buffers"), py::arg("parameters"), py::arg("post_processors"), py::arg("report_node"));

    m.def("save_network", &pypowsybl::saveNetwork, "Save network to a file in a given format", py::call_guard<py::gil_scoped_release>(),
          py::arg("network"), py::arg("file"),py::arg("format"), py::arg("parameters"), py::arg("report_node"));

    m.def("save_network_to_string", &pypowsybl::saveNetworkToString, "Save network in a given format to a string", py::call_guard<py::gil_scoped_release>(),
          py::arg("network"), py::arg("format"), py::arg("parameters"), py::arg("report_node"));

    m.def("save_network_to_binary_buffer", saveNetworkToBinaryBufferPython, "Save network in a given format to a binary buffer", py::call_guard<py::gil_scoped_release>(),
          py::arg("network"), py::arg("format"), py::arg("parameters"), py::arg("report_node"));

    m.def("reduce_network", &pypowsybl::reduceNetwork, "Reduce network", py::call_guard<py::gil_scoped_release>(),
          py::arg("network"), py::arg("v_min"), py::arg("v_max"),
          py::arg("ids"), py::arg("vls"), py::arg("depths"), py::arg("with_boundary_lines"));

    py::enum_<pypowsybl::LoadFlowComponentStatus>(m, "LoadFlowComponentStatus", "Loadflow status for one connected component.")
            .value("CONVERGED", pypowsybl::LoadFlowComponentStatus::CONVERGED, "The loadflow has converged.")
            .value("FAILED", pypowsybl::LoadFlowComponentStatus::FAILED, "The loadflow has failed.")
            .value("MAX_ITERATION_REACHED", pypowsybl::LoadFlowComponentStatus::MAX_ITERATION_REACHED, "The loadflow has reached its maximum iterations count.")
            .value("NO_CALCULATION", pypowsybl::LoadFlowComponentStatus::NO_CALCULATION, "The component was not calculated.")
            .def("__bool__", [](const pypowsybl::LoadFlowComponentStatus& status) {
                return status == pypowsybl::LoadFlowComponentStatus::CONVERGED;
            });

    py::enum_<pypowsybl::PostContingencyComputationStatus>(m, "PostContingencyComputationStatus", "Loadflow status for one connected component after contingency for security analysis.")
            .value("CONVERGED", pypowsybl::PostContingencyComputationStatus::CONVERGED, "The loadflow has converged.")
            .value("FAILED", pypowsybl::PostContingencyComputationStatus::FAILED, "The loadflow has failed.")
            .value("MAX_ITERATION_REACHED", pypowsybl::PostContingencyComputationStatus::MAX_ITERATION_REACHED, "The loadflow has reached its maximum iterations count.")
            .value("SOLVER_FAILED", pypowsybl::PostContingencyComputationStatus::SOLVER_FAILED, "The loadflow numerical solver has failed.")
            .value("NO_IMPACT", pypowsybl::PostContingencyComputationStatus::NO_IMPACT, "The contingency has no impact.");

    py::class_<slack_bus_result>(m, "SlackBusResult")
            .def_property_readonly("id", [](const slack_bus_result& v) {
                return v.id;
            })
            .def_property_readonly("active_power_mismatch", [](const slack_bus_result& v) {
                return v.active_power_mismatch;
            });

    bindArray<pypowsybl::SlackBusResultArray>(m, "SlackBusResultArray");

    py::class_<loadflow_component_result>(m, "LoadFlowComponentResult", "Loadflow result for one connected component of the network.")
            .def_property_readonly("connected_component_num", [](const loadflow_component_result& r) {
                return r.connected_component_num;
            })
            .def_property_readonly("synchronous_component_num", [](const loadflow_component_result& r) {
                return r.synchronous_component_num;
            })
            .def_property_readonly("status", [](const loadflow_component_result& r) {
                return static_cast<pypowsybl::LoadFlowComponentStatus>(r.status);
            })
            .def_property_readonly("status_text", [](const loadflow_component_result& r) {
                return r.status_text;
            })
            .def_property_readonly("iteration_count", [](const loadflow_component_result& r) {
                return r.iteration_count;
            })
            .def_property_readonly("slack_bus_results", [](const loadflow_component_result& r) {
                return pypowsybl::SlackBusResultArray((array *) & r.slack_bus_results);
            })
            .def_property_readonly("reference_bus_id", [](const loadflow_component_result& r) {
                return r.reference_bus_id;
            })
            .def_property_readonly("distributed_active_power", [](const loadflow_component_result& r) {
                return r.distributed_active_power;
            });

    bindArray<pypowsybl::LoadFlowComponentResultArray>(m, "LoadFlowComponentResultArray");

    py::enum_<pypowsybl::VoltageInitMode>(m, "VoltageInitMode", "Define the computation starting point.")
            .value("UNIFORM_VALUES", pypowsybl::VoltageInitMode::UNIFORM_VALUES, "Initialize voltages to uniform values based on nominale voltage.")
            .value("PREVIOUS_VALUES", pypowsybl::VoltageInitMode::PREVIOUS_VALUES, "Use previously computed voltage values as as starting point.")
            .value("DC_VALUES", pypowsybl::VoltageInitMode::DC_VALUES, "Use values computed by a DC loadflow as a starting point.");

    py::enum_<pypowsybl::BalanceType>(m, "BalanceType", "Define how to distribute slack bus imbalance.")
            .value("PROPORTIONAL_TO_GENERATION_P", pypowsybl::BalanceType::PROPORTIONAL_TO_GENERATION_P,
                   "Distribute slack on generators, in proportion of target P")
            .value("PROPORTIONAL_TO_GENERATION_P_MAX", pypowsybl::BalanceType::PROPORTIONAL_TO_GENERATION_P_MAX,
                   "Distribute slack on generators, in proportion of max P")
            .value("PROPORTIONAL_TO_GENERATION_REMAINING_MARGIN", pypowsybl::BalanceType::PROPORTIONAL_TO_GENERATION_REMAINING_MARGIN,
                   "Distribute slack on generators, in proportion of max P - target P")
            .value("PROPORTIONAL_TO_GENERATION_PARTICIPATION_FACTOR", pypowsybl::BalanceType::PROPORTIONAL_TO_GENERATION_PARTICIPATION_FACTOR,
                   "Distribute slack on generators, in proportion of participationFactor (see ActivePowerControl extension)")
            .value("PROPORTIONAL_TO_LOAD", pypowsybl::BalanceType::PROPORTIONAL_TO_LOAD,
                   "Distribute slack on loads, in proportion of load")
            .value("PROPORTIONAL_TO_CONFORM_LOAD", pypowsybl::BalanceType::PROPORTIONAL_TO_CONFORM_LOAD,
                   "Distribute slack on loads, in proportion of conform load");

    py::enum_<pypowsybl::ConnectedComponentMode>(m, "ConnectedComponentMode", "Define which connected components to run on.")
            .value("ALL", pypowsybl::ConnectedComponentMode::ALL, "Run on all connected components")
            .value("MAIN", pypowsybl::ConnectedComponentMode::MAIN, "Run only on the main connected component");

    py::enum_<pypowsybl::ComponentMode>(m, "ComponentMode", "Define which network components to run on.")
                .value("ALL_CONNECTED", pypowsybl::ComponentMode::ALL_CONNECTED, "Run on all connected components")
                .value("MAIN_CONNECTED", pypowsybl::ComponentMode::MAIN_CONNECTED, "Run only on the main connected component")
                .value("MAIN_SYNCHRONOUS", pypowsybl::ComponentMode::MAIN_SYNCHRONOUS, "Run only on the main synchronous component");

    py::class_<array_struct, std::shared_ptr<array_struct>>(m, "ArrayStruct")
            .def(py::init());

    py::class_<dataframe, std::shared_ptr<dataframe>>(m, "Dataframe");

    py::class_<pypowsybl::LoadFlowParameters>(m, "LoadFlowParameters")
            .def(py::init(&pypowsybl::createLoadFlowParameters))
            .def_readwrite("voltage_init_mode", &pypowsybl::LoadFlowParameters::voltage_init_mode)
            .def_readwrite("transformer_voltage_control_on", &pypowsybl::LoadFlowParameters::transformer_voltage_control_on)
            .def_readwrite("use_reactive_limits", &pypowsybl::LoadFlowParameters::use_reactive_limits)
            .def_readwrite("phase_shifter_regulation_on", &pypowsybl::LoadFlowParameters::phase_shifter_regulation_on)
            .def_readwrite("twt_split_shunt_admittance", &pypowsybl::LoadFlowParameters::twt_split_shunt_admittance)
            .def_readwrite("shunt_compensator_voltage_control_on", &pypowsybl::LoadFlowParameters::shunt_compensator_voltage_control_on)
            .def_readwrite("read_slack_bus", &pypowsybl::LoadFlowParameters::read_slack_bus)
            .def_readwrite("write_slack_bus", &pypowsybl::LoadFlowParameters::write_slack_bus)
            .def_readwrite("distributed_slack", &pypowsybl::LoadFlowParameters::distributed_slack)
            .def_readwrite("balance_type", &pypowsybl::LoadFlowParameters::balance_type)
            .def_readwrite("dc_use_transformer_ratio", &pypowsybl::LoadFlowParameters::dc_use_transformer_ratio)
            .def_readwrite("countries_to_balance", &pypowsybl::LoadFlowParameters::countries_to_balance)
            .def_readwrite("component_mode", &pypowsybl::LoadFlowParameters::component_mode)
            .def_readwrite("hvdc_ac_emulation", &pypowsybl::LoadFlowParameters::hvdc_ac_emulation)
            .def_readwrite("dc_power_factor", &pypowsybl::LoadFlowParameters::dc_power_factor)
            .def_readwrite("dc", &pypowsybl::LoadFlowParameters::dc)
            .def_readwrite("provider_parameters_keys", &pypowsybl::LoadFlowParameters::provider_parameters_keys)
            .def_readwrite("provider_parameters_values", &pypowsybl::LoadFlowParameters::provider_parameters_values);

    py::class_<pypowsybl::LoadFlowValidationParameters>(m, "LoadFlowValidationParameters")
            .def(py::init(&pypowsybl::createValidationConfig))
            .def_readwrite("threshold", &pypowsybl::LoadFlowValidationParameters::threshold)
            .def_readwrite("verbose", &pypowsybl::LoadFlowValidationParameters::verbose)
            .def_readwrite("loadflow_name", &pypowsybl::LoadFlowValidationParameters::loadflow_name)
            .def_readwrite("epsilon_x", &pypowsybl::LoadFlowValidationParameters::epsilon_x)
            .def_readwrite("apply_reactance_correction", &pypowsybl::LoadFlowValidationParameters::apply_reactance_correction)
            .def_readwrite("loadflow_parameters", &pypowsybl::LoadFlowValidationParameters::loadflow_parameters)
            .def_readwrite("ok_missing_values", &pypowsybl::LoadFlowValidationParameters::ok_missing_values)
            .def_readwrite("no_requirement_if_reactive_bound_inversion", &pypowsybl::LoadFlowValidationParameters::no_requirement_if_reactive_bound_inversion)
            .def_readwrite("compare_results", &pypowsybl::LoadFlowValidationParameters::compare_results)
            .def_readwrite("check_main_component_only", &pypowsybl::LoadFlowValidationParameters::check_main_component_only)
            .def_readwrite("no_requirement_if_setpoint_outside_power_bounds", &pypowsybl::LoadFlowValidationParameters::no_requirement_if_setpoint_outside_power_bounds);

    py::class_<pypowsybl::SecurityAnalysisParameters>(m, "SecurityAnalysisParameters")
            .def(py::init(&pypowsybl::createSecurityAnalysisParameters))
            .def_readwrite("loadflow_parameters", &pypowsybl::SecurityAnalysisParameters::loadflow_parameters)
            .def_readwrite("flow_proportional_threshold", &pypowsybl::SecurityAnalysisParameters::flow_proportional_threshold)
            .def_readwrite("low_voltage_proportional_threshold", &pypowsybl::SecurityAnalysisParameters::low_voltage_proportional_threshold)
            .def_readwrite("low_voltage_absolute_threshold", &pypowsybl::SecurityAnalysisParameters::low_voltage_absolute_threshold)
            .def_readwrite("high_voltage_proportional_threshold", &pypowsybl::SecurityAnalysisParameters::high_voltage_proportional_threshold)
            .def_readwrite("high_voltage_absolute_threshold", &pypowsybl::SecurityAnalysisParameters::high_voltage_absolute_threshold)
            .def_readwrite("monitored_element_power_modification_threshold", &pypowsybl::SecurityAnalysisParameters::monitored_element_power_modification_threshold)
            .def_readwrite("monitored_element_voltage_modification_absolute_threshold", &pypowsybl::SecurityAnalysisParameters::monitored_element_voltage_modification_absolute_threshold)
            .def_readwrite("monitored_element_voltage_modification_proportional_threshold", &pypowsybl::SecurityAnalysisParameters::monitored_element_voltage_modification_proportional_threshold)
            .def_readwrite("provider_parameters_keys", &pypowsybl::SecurityAnalysisParameters::provider_parameters_keys)
            .def_readwrite("provider_parameters_values", &pypowsybl::SecurityAnalysisParameters::provider_parameters_values);

    py::class_<pypowsybl::SensitivityAnalysisParameters>(m, "SensitivityAnalysisParameters")
            .def(py::init(&pypowsybl::createSensitivityAnalysisParameters))
            .def_readwrite("flow_flow_sensitivity_value_threshold", &pypowsybl::SensitivityAnalysisParameters::flow_flow_sensitivity_value_threshold)
            .def_readwrite("voltage_voltage_sensitivity_value_threshold", &pypowsybl::SensitivityAnalysisParameters::voltage_voltage_sensitivity_value_threshold)
            .def_readwrite("flow_voltage_sensitivity_value_threshold", &pypowsybl::SensitivityAnalysisParameters::flow_voltage_sensitivity_value_threshold)
            .def_readwrite("angle_flow_sensitivity_value_threshold", &pypowsybl::SensitivityAnalysisParameters::angle_flow_sensitivity_value_threshold)
            .def_readwrite("loadflow_parameters", &pypowsybl::SensitivityAnalysisParameters::loadflow_parameters)
            .def_readwrite("provider_parameters_keys", &pypowsybl::SensitivityAnalysisParameters::provider_parameters_keys)
            .def_readwrite("provider_parameters_values", &pypowsybl::SensitivityAnalysisParameters::provider_parameters_values);

    py::class_<pypowsybl::DynamicSimulationParameters>(m, "DynamicSimulationParameters")
            .def(py::init(&pypowsybl::createDynamicSimulationParameters))
            .def_readwrite("start_time", &pypowsybl::DynamicSimulationParameters::start_time)
            .def_readwrite("stop_time", &pypowsybl::DynamicSimulationParameters::stop_time)
            .def_readwrite("provider_parameters_keys", &pypowsybl::DynamicSimulationParameters::provider_parameters_keys)
            .def_readwrite("provider_parameters_values", &pypowsybl::DynamicSimulationParameters::provider_parameters_values);

    m.def("check_loadflow_parameters", &pypowsybl::checkLoadFlowParameters, "Check load flow parameters",
        py::arg("parameters"), py::arg("provider"), py::arg("report_node"));

    m.def("run_loadflow", &pypowsybl::runLoadFlow, "Run a load flow", py::call_guard<py::gil_scoped_release>(),
          py::arg("network"), py::arg("parameters"), py::arg("provider"), py::arg("report_node"));

    m.def("run_loadflow_async", &runLoadFlowAsyncPython, "Run a load flow asynchronously", py::call_guard<py::gil_scoped_release>(),
          py::arg("network"), py::arg("variant_id"), py::arg("parameters"), py::arg("provider"), py::arg("report_node"),
          py::arg("results_future"));

    m.def("run_loadflow_validation", &pypowsybl::runLoadFlowValidation, "Run a load flow validation", py::arg("network"),
          py::arg("validation_type"), py::arg("validation_parameters"));

    py::enum_<pypowsybl::ThreeWindingsTransformerFeederInfoMode>(m, "ThreeWindingsTransformerFeederInfoMode")
        .value("ONLY_INSIDE_VOLTAGE_LEVEL", pypowsybl::ThreeWindingsTransformerFeederInfoMode::ONLY_INSIDE_VOLTAGE_LEVEL)
        .value("ONLY_OUTSIDE_VOLTAGE_LEVEL", pypowsybl::ThreeWindingsTransformerFeederInfoMode::ONLY_OUTSIDE_VOLTAGE_LEVEL)
        .value("FULL_3WT", pypowsybl::ThreeWindingsTransformerFeederInfoMode::FULL_3WT);

    py::class_<pypowsybl::SldParameters>(m, "SldParameters")
        .def(py::init(&pypowsybl::createSldParameters))
        .def_readwrite("use_name", &pypowsybl::SldParameters::use_name)
        .def_readwrite("center_name", &pypowsybl::SldParameters::center_name)
        .def_readwrite("diagonal_label", &pypowsybl::SldParameters::diagonal_label)
        .def_readwrite("nodes_infos", &pypowsybl::SldParameters::nodes_infos)
        .def_readwrite("tooltip_enabled", &pypowsybl::SldParameters::tooltip_enabled)
        .def_readwrite("topological_coloring", &pypowsybl::SldParameters::topological_coloring)
        .def_readwrite("component_library", &pypowsybl::SldParameters::component_library)
        .def_readwrite("display_current_feeder_info", &pypowsybl::SldParameters::display_current_feeder_info)
        .def_readwrite("active_power_unit", &pypowsybl::SldParameters::active_power_unit)
        .def_readwrite("reactive_power_unit", &pypowsybl::SldParameters::reactive_power_unit)
        .def_readwrite("current_unit", &pypowsybl::SldParameters::current_unit)
        .def_readwrite("three_windings_transformer_feeder_info_mode", &pypowsybl::SldParameters::three_windings_transformer_feeder_info_mode);

    py::enum_<pypowsybl::NadLayoutType>(m, "NadLayoutType")
            .value("FORCE_LAYOUT", pypowsybl::NadLayoutType::FORCE_LAYOUT)
            .value("GEOGRAPHICAL", pypowsybl::NadLayoutType::GEOGRAPHICAL);

    py::enum_<pypowsybl::EdgeInfoType>(m, "EdgeInfoType")
            .value("ACTIVE_POWER", pypowsybl::EdgeInfoType::ACTIVE_POWER)
            .value("REACTIVE_POWER", pypowsybl::EdgeInfoType::REACTIVE_POWER)
            .value("CURRENT", pypowsybl::EdgeInfoType::CURRENT)
            .value("NAME", pypowsybl::EdgeInfoType::NAME)
            .value("VALUE_PERMANENT_LIMIT_PERCENTAGE", pypowsybl::EdgeInfoType::VALUE_PERMANENT_LIMIT_PERCENTAGE)
            .value("EMPTY", pypowsybl::EdgeInfoType::EMPTY);

    py::class_<pypowsybl::NadParameters>(m, "NadParameters")
        .def(py::init(&pypowsybl::createNadParameters))
        .def_readwrite("edge_info_along_edge", &pypowsybl::NadParameters::edge_info_along_edge)
        .def_readwrite("power_value_precision", &pypowsybl::NadParameters::power_value_precision)
        .def_readwrite("current_value_precision", &pypowsybl::NadParameters::current_value_precision)
        .def_readwrite("angle_value_precision", &pypowsybl::NadParameters::angle_value_precision)
        .def_readwrite("voltage_value_precision", &pypowsybl::NadParameters::voltage_value_precision)
        .def_readwrite("id_displayed", &pypowsybl::NadParameters::id_displayed)
        .def_readwrite("bus_legend", &pypowsybl::NadParameters::bus_legend)
        .def_readwrite("substation_description_displayed", &pypowsybl::NadParameters::substation_description_displayed)
        .def_readwrite("layout_type", &pypowsybl::NadParameters::layout_type)
        .def_readwrite("scaling_factor", &pypowsybl::NadParameters::scaling_factor)
        .def_readwrite("radius_factor", &pypowsybl::NadParameters::radius_factor)
        .def_readwrite("voltage_level_details", &pypowsybl::NadParameters::voltage_level_details)
        .def_readwrite("injections_added", &pypowsybl::NadParameters::injections_added)
        .def_readwrite("info_side_external", &pypowsybl::NadParameters::info_side_external)
        .def_readwrite("info_middle_side1", &pypowsybl::NadParameters::info_middle_side1)
        .def_readwrite("info_middle_side2", &pypowsybl::NadParameters::info_middle_side2)
        .def_readwrite("info_side_internal", &pypowsybl::NadParameters::info_side_internal)
        .def_readwrite("scale_factor", &pypowsybl::NadParameters::scale_factor)
        .def_readwrite("timeout_seconds", &pypowsybl::NadParameters::timeout_seconds)
        .def_readwrite("edge_info_included", &pypowsybl::NadParameters::edge_info_included)
        .def_readwrite("voltage_level_legends_included", &pypowsybl::NadParameters::voltage_level_legends_included);

    m.def("write_single_line_diagram_svg", &pypowsybl::writeSingleLineDiagramSvg, "Write single line diagram SVG",
          py::arg("network"), py::arg("container_id"), py::arg("svg_file"), py::arg("metadata_file"), py::arg("sld_parameters"), py::arg("labels"), py::arg("feeders_info"), py::arg("styles"));

    m.def("write_matrix_multi_substation_single_line_diagram_svg", &pypowsybl::writeMatrixMultiSubstationSingleLineDiagramSvg, "Write matrix multi-substation single line diagram SVG",
          py::arg("network"), py::arg("matrix_ids"), py::arg("svg_file"), py::arg("metadata_file"), py::arg("sld_parameters"), py::arg("labels"), py::arg("feeders_info"), py::arg("styles"));

    m.def("get_single_line_diagram_svg", &pypowsybl::getSingleLineDiagramSvg, "Get single line diagram SVG as a string",
          py::arg("network"), py::arg("container_id"));

    m.def("get_single_line_diagram_svg_and_metadata", &pypowsybl::getSingleLineDiagramSvgAndMetadata, "Get single line diagram SVG and its metadata as a list of strings",
          py::arg("network"), py::arg("container_id"), py::arg("sld_parameters"), py::arg("labels"), py::arg("feeders_info"), py::arg("styles"));

    m.def("get_matrix_multi_substation_single_line_diagram_svg_and_metadata", &pypowsybl::getMatrixMultiSubstationSvgAndMetadata, "Get matrix multi-substation single line diagram SVG and its metadata as a list of strings",
          py::arg("network"), py::arg("matrix_ids"), py::arg("sld_parameters"), py::arg("labels"), py::arg("feeders_info"), py::arg("styles"));

    m.def("get_single_line_diagram_component_library_names", &pypowsybl::getSingleLineDiagramComponentLibraryNames, "Get supported component library providers for single line diagram");

    m.def("write_network_area_diagram_svg", &pypowsybl::writeNetworkAreaDiagramSvg, "Write network area diagram SVG",
          py::arg("network"), py::arg("svg_file"), py::arg("metadata_file"), py::arg("voltage_level_ids"),
          py::arg("depth"), py::arg("high_nominal_voltage_bound"), py::arg("low_nominal_voltage_bound"), py::arg("nad_parameters"), py::arg("fixed_positions"),
          py::arg("branch_labels"), py::arg("three_wt_labels"), py::arg("injections_labels"), py::arg("bus_descriptions"), py::arg("vl_descriptions"),
          py::arg("bus_node_styles"), py::arg("edge_styles"), py::arg("three_wt_styles"));

    m.def("get_network_area_diagram_svg", &pypowsybl::getNetworkAreaDiagramSvg, "Get network area diagram SVG as a string",
          py::arg("network"), py::arg("voltage_level_ids"), py::arg("depth"), py::arg("high_nominal_voltage_bound"), py::arg("low_nominal_voltage_bound"), py::arg("nad_parameters"));

    m.def("get_network_area_diagram_svg_and_metadata", &pypowsybl::getNetworkAreaDiagramSvgAndMetadata, "Get network area diagram SVG and its metadata as a list of strings",
          py::arg("network"), py::arg("voltage_level_ids"), py::arg("depth"), py::arg("high_nominal_voltage_bound"), py::arg("low_nominal_voltage_bound"), py::arg("nad_parameters"), py::arg("fixed_positions"),
          py::arg("branch_labels"), py::arg("three_wt_labels"), py::arg("injections_labels"), py::arg("bus_descriptions"), py::arg("vl_descriptions"), py::arg("bus_node_styles"), py::arg("edge_styles"), py::arg("three_wt_styles"));

    m.def("get_network_area_diagram_displayed_voltage_levels", &pypowsybl::getNetworkAreaDiagramDisplayedVoltageLevels, "Get network area diagram displayed voltage level",
          py::arg("network"), py::arg("voltage_level_ids"), py::arg("depth"));

    m.def("get_default_branch_labels_nad", &pypowsybl::getNetworkAreaDiagramDefaultBranchLabels, "Get network area diagram default branch labels",
        py::arg("network"));

    m.def("get_default_twt_labels_nad", &pypowsybl::getNetworkAreaDiagramDefaultTwtLabels, "Get network area diagram default twt labels",
            py::arg("network"));

    m.def("get_default_injections_labels_nad", &pypowsybl::getNetworkAreaDiagramDefaultInjectionsLabels, "Get network area diagram default injections labels",
            py::arg("network"));

    m.def("get_default_bus_descriptions_nad", &pypowsybl::getNetworkAreaDiagramDefaultBusDescriptions, "Get network area diagram default bus descriptions",
        py::arg("network"));

    m.def("get_default_voltage_level_descriptions_nad", &pypowsybl::getNetworkAreaDiagramDefaultVoltageLevelDescriptions, "Get network area diagram default voltage level descriptions",
        py::arg("network"));

    m.def("create_security_analysis", &pypowsybl::createSecurityAnalysis, "Create a security analysis");

    m.def("add_contingency", &pypowsybl::addContingency, "Add a contingency to a security analysis or sensitivity analysis",
          py::arg("analysis_context"), py::arg("contingency_id"), py::arg("elements_ids"));

    m.def("add_contingency_from_json_file", &pypowsybl::addContingencyFromJsonFile, "Add contingencies from JSON file.",
          py::arg("analysis_context"), py::arg("path_to_json_file"));

    m.def("export_to_json", &pypowsybl::exportToJson, "Add the security analysis' output to the specified path in a JSON file.",
          py::arg("security_analysis_result"), py::arg("path"));

    m.def("add_load_active_power_action", &pypowsybl::addLoadActivePowerAction, "Add a load active power remedial action",
          py::arg("analysis_context"), py::arg("action_id"), py::arg("load_id"), py::arg("is_relative"), py::arg("active_power"));

    m.def("add_load_reactive_power_action", &pypowsybl::addLoadReactivePowerAction, "Add a load reactive power remedial action",
          py::arg("analysis_context"), py::arg("action_id"), py::arg("load_id"), py::arg("is_relative"), py::arg("reactive_power"));

    m.def("add_generator_active_power_action", &pypowsybl::addGeneratorActivePowerAction, "Add a generator active power remedial action",
          py::arg("analysis_context"), py::arg("action_id"), py::arg("generator_id"), py::arg("is_relative"), py::arg("active_power"));

    m.def("add_switch_action", &pypowsybl::addSwitchAction, "Add a switch action",
          py::arg("analysis_context"), py::arg("action_id"), py::arg("switch_id"), py::arg("open"));

    m.def("add_phase_tap_changer_position_action", &pypowsybl::addPhaseTapChangerPositionAction, "Add a phase tap changer position action",
           py::arg("analysis_context"), py::arg("action_id"), py::arg("transformer_id"), py::arg("is_relative"), py::arg("tap_position"), py::arg("side"));

    m.def("add_ratio_tap_changer_position_action", &pypowsybl::addRatioTapChangerPositionAction, "Add a ratio tap changer position action",
           py::arg("analysis_context"), py::arg("action_id"), py::arg("transformer_id"), py::arg("is_relative"), py::arg("tap_position"), py::arg("side"));

    m.def("add_shunt_compensator_position_action", &pypowsybl::addShuntCompensatorPositionAction, "Add a shunt compensator position action",
              py::arg("analysis_context"), py::arg("action_id"), py::arg("shunt_id"), py::arg("section_count"));

    m.def("add_terminals_connection_action", &pypowsybl::addTerminalsConnectionAction, "Add a terminals connection action",
                  py::arg("analysis_context"), py::arg("action_id"), py::arg("element_id"), py::arg("side"), py::arg("open"));

    m.def("add_operator_strategy", &pypowsybl::addOperatorStrategy, "Add an operator strategy",
          py::arg("analysis_context"), py::arg("operator_strategy_id"), py::arg("contingency_id"), py::arg("action_ids"),
          py::arg("condition_type"), py::arg("subject_ids"), py::arg("violation_types"));

    m.def("add_action_from_json_file", &pypowsybl::addActionFromJsonFile, "Add actions from JSON file.",
          py::arg("analysis_context"), py::arg("path_to_json_file"));

    m.def("add_operator_strategy_from_json_file", &pypowsybl::addOperatorStrategyFromJsonFile, "Add operator strategies from JSON file.",
          py::arg("analysis_context"), py::arg("path_to_json_file"));

    m.def("get_limit_reduction_dataframe_metadata", &pypowsybl::getLimitReductionDataframeMetadata, "Get limit reduction dataframe metadata");
    m.def("add_limit_reductions", &pypowsybl::addLimitReductions, "Add limit reductions to security analysis",
          py::arg("analysis_context"), py::arg("dataframe"));

    py::enum_<pypowsybl::LimitType>(m, "LimitType")
            .value("ACTIVE_POWER", pypowsybl::LimitType::ACTIVE_POWER)
            .value("APPARENT_POWER", pypowsybl::LimitType::APPARENT_POWER)
            .value("CURRENT", pypowsybl::LimitType::CURRENT)
            .value("LOW_VOLTAGE", pypowsybl::LimitType::LOW_VOLTAGE)
            .value("HIGH_VOLTAGE", pypowsybl::LimitType::HIGH_VOLTAGE)
            .value("LOW_VOLTAGE_ANGLE", pypowsybl::LimitType::LOW_VOLTAGE_ANGLE)
            .value("HIGH_VOLTAGE_ANGLE", pypowsybl::LimitType::HIGH_VOLTAGE_ANGLE)
            .value("LOW_SHORT_CIRCUIT_CURRENT", pypowsybl::LimitType::LOW_SHORT_CIRCUIT_CURRENT)
            .value("HIGH_SHORT_CIRCUIT_CURRENT", pypowsybl::LimitType::HIGH_SHORT_CIRCUIT_CURRENT)
            .value("OTHER", pypowsybl::LimitType::OTHER);

    py::enum_<ThreeSide>(m, "Side")
            .value("NONE", ThreeSide::UNDEFINED)
            .value("ONE", ThreeSide::ONE)
            .value("TWO", ThreeSide::TWO)
            .value("THREE", ThreeSide::THREE);

    py::enum_<violation_type>(m, "ViolationType")
            .value("ACTIVE_POWER", violation_type::ACTIVE_POWER)
            .value("APPARENT_POWER", violation_type::APPARENT_POWER)
            .value("CURRENT", violation_type::CURRENT)
            .value("LOW_VOLTAGE", violation_type::LOW_VOLTAGE)
            .value("HIGH_VOLTAGE", violation_type::HIGH_VOLTAGE)
            .value("LOW_SHORT_CIRCUIT_CURRENT", violation_type::LOW_SHORT_CIRCUIT_CURRENT)
            .value("HIGH_SHORT_CIRCUIT_CURRENT", violation_type::HIGH_SHORT_CIRCUIT_CURRENT)
            .value("OTHER", violation_type::OTHER);

    py::enum_<condition_type>(m, "ConditionType")
            .value("TRUE_CONDITION", condition_type::TRUE_CONDITION)
            .value("ALL_VIOLATION_CONDITION", condition_type::ALL_VIOLATION_CONDITION)
            .value("ANY_VIOLATION_CONDITION", condition_type::ANY_VIOLATION_CONDITION)
            .value("AT_LEAST_ONE_VIOLATION_CONDITION", condition_type::AT_LEAST_ONE_VIOLATION_CONDITION);

    py::enum_<RaoComputationStatus>(m, "RaoComputationStatus")
            .value("DEFAULT", RaoComputationStatus::DEFAULT)
            .value("FAILURE", RaoComputationStatus::FAILURE)
            .value("PARTIAL_FAILURE", RaoComputationStatus::PARTIAL_FAILURE);

    py::enum_<pypowsybl::ObjectiveFunctionType>(m, "ObjectiveFunctionType", "")
            .value("SECURE_FLOW", pypowsybl::ObjectiveFunctionType::SECURE_FLOW, "")
            .value("MAX_MIN_MARGIN", pypowsybl::ObjectiveFunctionType::MAX_MIN_MARGIN, "")
            .value("MAX_MIN_RELATIVE_MARGIN", pypowsybl::ObjectiveFunctionType::MAX_MIN_RELATIVE_MARGIN, "")
            .value("MIN_COST", pypowsybl::ObjectiveFunctionType::MIN_COST, "");

    py::enum_<pypowsybl::Solver>(m, "Solver")
            .value("CBC", pypowsybl::Solver::CBC)
            .value("SCIP", pypowsybl::Solver::SCIP)
            .value("XPRESS", pypowsybl::Solver::XPRESS);

    py::enum_<pypowsybl::PstModel>(m, "PstModel")
            .value("CONTINUOUS", pypowsybl::PstModel::CONTINUOUS)
            .value("APPROXIMATED_INTEGERS", pypowsybl::PstModel::APPROXIMATED_INTEGERS);

    py::enum_<pypowsybl::RaRangeShrinking>(m, "RaRangeShrinking")
            .value("DISABLED", pypowsybl::RaRangeShrinking::DISABLED)
            .value("ENABLED", pypowsybl::RaRangeShrinking::ENABLED)
            .value("ENABLED_IN_FIRST_PRAO_AND_CRAO", pypowsybl::RaRangeShrinking::ENABLED_IN_FIRST_PRAO_AND_CRAO);

    py::enum_<pypowsybl::ExecutionCondition>(m, "ExecutionCondition")
            .value("DISABLED", pypowsybl::ExecutionCondition::DISABLED)
            .value("POSSIBLE_CURATIVE_IMPROVEMENT", pypowsybl::ExecutionCondition::POSSIBLE_CURATIVE_IMPROVEMENT)
            .value("COST_INCREASE", pypowsybl::ExecutionCondition::COST_INCREASE);

    py::class_<pypowsybl::RaoParameters>(m, "RaoParameters")
            .def(py::init(&pypowsybl::createRaoParameters))
            .def_readwrite("objective_function_type", &pypowsybl::RaoParameters::objective_function_type)
            .def_readwrite("curative_min_obj_improvement", &pypowsybl::RaoParameters::curative_min_obj_improvement)
            .def_readwrite("enforce_curative_security", &pypowsybl::RaoParameters::enforce_curative_security)
            .def_readwrite("solver", &pypowsybl::RaoParameters::solver)
            .def_readwrite("relative_mip_gap", &pypowsybl::RaoParameters::relative_mip_gap)
            .def_readwrite("solver_specific_parameters", &pypowsybl::RaoParameters::solver_specific_parameters)
            .def_readwrite("pst_ra_min_impact_threshold", &pypowsybl::RaoParameters::pst_ra_min_impact_threshold)
            .def_readwrite("hvdc_ra_min_impact_threshold", &pypowsybl::RaoParameters::hvdc_ra_min_impact_threshold)
            .def_readwrite("injection_ra_min_impact_threshold", &pypowsybl::RaoParameters::injection_ra_min_impact_threshold)
            .def_readwrite("max_mip_iterations", &pypowsybl::RaoParameters::max_mip_iterations)
            .def_readwrite("pst_sensitivity_threshold", &pypowsybl::RaoParameters::pst_sensitivity_threshold)
            .def_readwrite("hvdc_sensitivity_threshold", &pypowsybl::RaoParameters::hvdc_sensitivity_threshold)
            .def_readwrite("injection_ra_sensitivity_threshold", &pypowsybl::RaoParameters::injection_ra_sensitivity_threshold)
            .def_readwrite("pst_model", &pypowsybl::RaoParameters::pst_model)
            .def_readwrite("ra_range_shrinking", &pypowsybl::RaoParameters::ra_range_shrinking)
            .def_readwrite("max_preventive_search_tree_depth", &pypowsybl::RaoParameters::max_preventive_search_tree_depth)
            .def_readwrite("max_curative_search_tree_depth", &pypowsybl::RaoParameters::max_curative_search_tree_depth)
            .def_readwrite("predefined_combinations", &pypowsybl::RaoParameters::predefined_combinations)
            .def_readwrite("relative_min_impact_threshold", &pypowsybl::RaoParameters::relative_min_impact_threshold)
            .def_readwrite("absolute_min_impact_threshold", &pypowsybl::RaoParameters::absolute_min_impact_threshold)
            .def_readwrite("skip_actions_far_from_most_limiting_element", &pypowsybl::RaoParameters::skip_actions_far_from_most_limiting_element)
            .def_readwrite("max_number_of_boundaries_for_skipping_actions", &pypowsybl::RaoParameters::max_number_of_boundaries_for_skipping_actions)
            .def_readwrite("available_cpus", &pypowsybl::RaoParameters::available_cpus)
            .def_readwrite("execution_condition", &pypowsybl::RaoParameters::execution_condition)
            .def_readwrite("hint_from_first_preventive_rao", &pypowsybl::RaoParameters::hint_from_first_preventive_rao)
            .def_readwrite("do_not_optimize_curative_cnecs_for_tsos_without_cras", &pypowsybl::RaoParameters::do_not_optimize_curative_cnecs_for_tsos_without_cras)
            .def_readwrite("load_flow_provider", &pypowsybl::RaoParameters::load_flow_provider)
            .def_readwrite("sensitivity_provider", &pypowsybl::RaoParameters::sensitivity_provider)
            .def_readwrite("sensitivity_parameters", &pypowsybl::RaoParameters::sensitivity_parameters)
            .def_readwrite("sensitivity_failure_overcost", &pypowsybl::RaoParameters::sensitivity_failure_overcost)
            .def_readwrite("provider_parameters_keys", &pypowsybl::RaoParameters::provider_parameters_keys)
            .def_readwrite("provider_parameters_values", &pypowsybl::RaoParameters::provider_parameters_values)
            .def_readwrite("fast_rao_ext", &pypowsybl::RaoParameters::fast_rao_ext)
            .def_readwrite("number_of_cnecs_to_add", &pypowsybl::RaoParameters::number_of_cnecs_to_add)
            .def_readwrite("add_unsecure_cnecs", &pypowsybl::RaoParameters::add_unsecure_cnecs)
            .def_readwrite("margin_limit", &pypowsybl::RaoParameters::margin_limit)
            .def_readwrite("search_tree_parameters_ext", &pypowsybl::RaoParameters::search_tree_parameters_ext);

    py::class_<network_metadata, std::shared_ptr<network_metadata>>(m, "NetworkMetadata")
            .def_property_readonly("id", [](const network_metadata& att) {
                return att.id;
            })
            .def_property_readonly("name", [](const network_metadata& att) {
                return att.name;
            })
            .def_property_readonly("source_format", [](const network_metadata& att) {
                return att.source_format;
            })
            .def_property_readonly("forecast_distance", [](const network_metadata& att) {
                return att.forecast_distance;
            })
            .def_property_readonly("case_date", [](const network_metadata& att) {
                return att.case_date;
            });

    py::class_<limit_violation>(m, "LimitViolation")
            .def_property_readonly("subject_id", [](const limit_violation& v) {
                return v.subject_id;
            })
            .def_property_readonly("subject_name", [](const limit_violation& v) {
                return v.subject_name;
            })
            .def_property_readonly("limit_type", [](const limit_violation& v) {
                return static_cast<pypowsybl::LimitType>(v.limit_type);
            })
            .def_property_readonly("limit", [](const limit_violation& v) {
                return v.limit;
            })
            .def_property_readonly("limit_name", [](const limit_violation& v) {
                return v.limit_name;
            })
            .def_property_readonly("acceptable_duration", [](const limit_violation& v) {
                return v.acceptable_duration;
            })
            .def_property_readonly("limit_reduction", [](const limit_violation& v) {
                return v.limit_reduction;
            })
            .def_property_readonly("value", [](const limit_violation& v) {
                return v.value;
            })
            .def_property_readonly("side", [](const limit_violation& v) {
                return static_cast<ThreeSide>(v.side);
            });

    bindArray<pypowsybl::LimitViolationArray>(m, "LimitViolationArray");

    py::class_<post_contingency_result>(m, "PostContingencyResult")
            .def_property_readonly("contingency_id", [](const post_contingency_result& r) {
                return r.contingency_id;
            })
            .def_property_readonly("status", [](const post_contingency_result& r) {
                return static_cast<pypowsybl::PostContingencyComputationStatus>(r.status);
            })
            .def_property_readonly("limit_violations", [](const post_contingency_result& r) {
                return pypowsybl::LimitViolationArray((array *) & r.limit_violations);
            })
            .def_property_readonly("disconnected_elements", [](const post_contingency_result& r) {
                return pypowsybl::toVector<std::string>((array *) & r.disconnected_elements);
            });
    bindArray<pypowsybl::PostContingencyResultArray>(m, "PostContingencyResultArray");

    py::class_<operator_strategy_result>(m, "OperatorStrategyResult")
            .def_property_readonly("operator_strategy_id", [](const operator_strategy_result& r) {
                return r.operator_strategy_id;
            })
            .def_property_readonly("status", [](const operator_strategy_result& r) {
                return static_cast<pypowsybl::PostContingencyComputationStatus>(r.status);
            })
            .def_property_readonly("limit_violations", [](const operator_strategy_result& r) {
                return pypowsybl::LimitViolationArray((array *) & r.limit_violations);
            });
    bindArray<pypowsybl::OperatorStrategyResultArray>(m, "OperatorStrategyResultArray");

    py::class_<pre_contingency_result>(m, "PreContingencyResult")
            .def_property_readonly("status", [](const pre_contingency_result& r) {
                return static_cast<pypowsybl::LoadFlowComponentStatus>(r.status);
            })
            .def_property_readonly("limit_violations", [](const pre_contingency_result& r) {
                return pypowsybl::LimitViolationArray((array *) & r.limit_violations);
            });

    m.def("run_security_analysis", &pypowsybl::runSecurityAnalysis, "Run a security analysis", py::call_guard<py::gil_scoped_release>(),
          py::arg("security_analysis_context"), py::arg("network"), py::arg("parameters"),
          py::arg("provider"), py::arg("report_node"));

    m.def("create_sensitivity_analysis", &pypowsybl::createSensitivityAnalysis, "Create run_sea sensitivity analysis");

    py::class_<::zone>(m, "Zone")
            .def(py::init([](const std::string& id, const std::vector<std::string>& injectionsIds, const std::vector<double>& injectionsShiftKeys) {
                return pypowsybl::createZone(id, injectionsIds, injectionsShiftKeys);
            }), py::arg("id"), py::arg("injections_ids"), py::arg("injections_shift_keys"));

    m.def("set_zones", &pypowsybl::setZones, "Add zones to sensitivity analysis",
          py::arg("sensitivity_analysis_context"), py::arg("zones"));

    m.def("add_factor_matrix", &pypowsybl::addFactorMatrix, "Add a factor matrix to a sensitivity analysis",
          py::arg("sensitivity_analysis_context"), py::arg("matrix_id"), py::arg("branches_ids"), py::arg("variables_ids"),
          py::arg("contingencies_ids"), py::arg("contingency_context_type"), py::arg("sensitivity_function_type"),
          py::arg("sensitivity_variable_type"));

    m.def("run_sensitivity_analysis", &pypowsybl::runSensitivityAnalysis, "Run a sensitivity analysis", py::call_guard<py::gil_scoped_release>(),
          py::arg("sensitivity_analysis_context"), py::arg("network"), py::arg("parameters"), py::arg("provider"), py::arg("report_node"));

    py::class_<matrix, std::shared_ptr<matrix>>(m, "Matrix", py::buffer_protocol())
            .def_buffer([](matrix& m) -> py::buffer_info {
                return py::buffer_info(m.values,
                                       sizeof(double),
                                       py::format_descriptor<double>::format(),
                                       2,
                                       { m.row_count, m.column_count },
                                       { sizeof(double) * m.column_count, sizeof(double) });
            });

    m.def("get_sensitivity_matrix", &pypowsybl::getSensitivityMatrix, "Get sensitivity analysis result matrix for a given contingency",
              py::arg("sensitivity_analysis_result_context"), py::arg("matrix_id"), py::arg("contingency_id"));

    m.def("get_reference_matrix", &pypowsybl::getReferenceMatrix, "Get sensitivity analysis result reference matrix for a given contingency",
          py::arg("sensitivity_analysis_result_context"), py::arg("matrix_id"), py::arg("contingency_id"));

    m.def("run_sensitivity_analysis_adjoint", &pypowsybl::runSensitivityAnalysisAdjoint, "Run a reverse-mode (adjoint / VJP) sensitivity analysis", py::call_guard<py::gil_scoped_release>(),
          py::arg("sensitivity_analysis_context"), py::arg("network"), py::arg("cotangents"), py::arg("parameters"), py::arg("provider"));

    m.def("get_gradient", &pypowsybl::getGradient, "Get the adjoint (dL/dvariable) column for a given factor matrix",
          py::arg("sensitivity_analysis_adjoint_result_context"), py::arg("matrix_id"));

    py::class_<series>(m, "Series")
            .def_property_readonly("name", [](const series& s) {
                return s.name;
            })
            .def_property_readonly("index", [](const series& s) {
                return (bool) s.index;
            })
            .def_property_readonly("data", [](const series& s) -> py::object {
                switch(s.type) {
                    case 0: {
                        if (s.mask == nullptr) {
                            return py::cast(pypowsybl::toVector<std::string>((array *) & s.data));
                        }
                        // optional string series: masked (null) values are exposed as None
                        py::list values(s.data.length);
                        for (int i = 0; i < s.data.length; i++) {
                            char* value = *((char**) s.data.ptr + i);
                            values[i] = (s.mask[i] || value == nullptr) ? py::object(py::none()) : py::object(py::str(value));
                        }
                        return values;
                    }
                    case 1:
                        return seriesAsNumpyArray<double>(s);
                    case 2:
                        return seriesAsNumpyArray<int>(s);
                    case 3:
                        return seriesAsNumpyArray<bool>(s);
                    case 4: // dictionary-encoded strings: the codes
                        return seriesAsNumpyArray<int>(s);
                    default:
                        throw pypowsybl::PyPowsyblError("Series type not supported: " + std::to_string(s.type));
                }
            })
            .def_property_readonly("dictionary", [](const series& s) -> py::object {
                // distinct values of a dictionary-encoded string series (data holds the codes), None otherwise
                if (s.type == 4) {
                    return py::cast(pypowsybl::toVector<std::string>((array *) & s.dictionary));
                }
                return py::none();
            })
            .def_property_readonly("mask", [](const series& s) {
                // optional string series already carry None in their data, no mask needed on python side
                if (s.mask != nullptr && s.type != 0) {
                    return py::array(py::dtype::of<int>(), s.data.length, s.mask, py::cast(s.mask));
                } else {
                    return py::array();
                }
            });
    bindArray<pypowsybl::SeriesArray>(m, "SeriesArray");

    py::class_<pypowsybl::SeriesMetadata>(m, "SeriesMetadata", "Metadata about one series")
            .def(py::init<const std::string&, int, bool, bool, bool, bool>())
            .def(py::init<const std::string&, int, bool, bool, bool>())
            .def_property_readonly("name", &pypowsybl::SeriesMetadata::name, "Name of this series.")
            .def_property_readonly("type", &pypowsybl::SeriesMetadata::type)
            .def_property_readonly("is_index", &pypowsybl::SeriesMetadata::isIndex)
            .def_property_readonly("is_modifiable", &pypowsybl::SeriesMetadata::isModifiable)
            .def_property_readonly("is_default", &pypowsybl::SeriesMetadata::isDefault)
            .def_property_readonly("is_deprecated", &pypowsybl::SeriesMetadata::isDeprecated);

    m.def("get_network_elements_dataframe_metadata", &pypowsybl::getNetworkDataframeMetadata, "Get dataframe metadata for a given network element type",
          py::arg("element_type"));

    m.def("get_network_elements_creation_dataframes_metadata", &pypowsybl::getNetworkElementCreationDataframesMetadata, "Get network elements creation tables metadata",
        py::arg("element_type"));

    m.def("create_network_elements_series_array", &pypowsybl::createNetworkElementsSeriesArray, "Create a network elements series array for a given element type",
          py::call_guard<py::gil_scoped_release>(), py::arg("network"), py::arg("element_type"), py::arg("filter_attributes_type"), py::arg("attributes"), py::arg("array"), py::arg("per_unit"), py::arg("nominal_apparent_power"));

    m.def("create_network_elements_extension_series_array", &pypowsybl::createNetworkElementsExtensionSeriesArray, "Create a network elements extensions series array for a given extension name",
          py::call_guard<py::gil_scoped_release>(), py::arg("network"), py::arg("extension_name"), py::arg("table_name"));

    m.def("get_extensions_names", &pypowsybl::getExtensionsNames, "get all the extensions names available");

    m.def("get_extensions_information", &pypowsybl::getExtensionsInformation, "get more information about all extensions");

    m.def("update_network_elements_with_series", pypowsybl::updateNetworkElementsWithSeries, "Update network elements for a given element type with a series",
          py::call_guard<py::gil_scoped_release>(), py::arg("network"), py::arg("dataframe"), py::arg("element_type"), py::arg("per_unit"), py::arg("nominal_apparent_power"));

    m.def("create_dataframe", ::createDataframe, "create dataframe to update or create new elements", py::arg("columns_values"), py::arg("columns_names"), py::arg("columns_types"),
          py::arg("is_index"));

    m.def("get_network_metadata", &pypowsybl::getNetworkMetadata, "get attributes", py::arg("network"));
    m.def("set_network_case_date", &pypowsybl::setNetworkCaseDate, "set case date (seconds since epoch)", py::arg("network"), py::arg("case_date"));
    m.def("set_network_name", &pypowsybl::setNetworkName, "set network name", py::arg("network"), py::arg("name"));
    m.def("get_working_variant_id", &pypowsybl::getWorkingVariantId, "get the current working variant id", py::arg("network"));
    m.def("set_working_variant", &pypowsybl::setWorkingVariant, "set working variant", py::arg("network"), py::arg("variant"));
    m.def("remove_variant", &pypowsybl::removeVariant, "remove a variant", py::arg("network"), py::arg("variant"));
    m.def("clone_variant", &pypowsybl::cloneVariant, "clone a variant", py::arg("network"), py::arg("src"), py::arg("variant"), py::arg("may_overwrite"));
    m.def("get_variant_ids", &pypowsybl::getVariantsIds, "get all variant ids from a network", py::arg("network"));
    m.def("get_outage_groups", [](const pypowsybl::JavaHandle& network, const std::vector<std::string>& elementIds) {
        py::gil_scoped_release release;
        return pypowsybl::getOutageGroups(network, elementIds);
    }, "get outage groups for the provided element ids", py::arg("network"), py::arg("element_ids"));
    m.def("add_monitored_elements", &pypowsybl::addMonitoredElements, "Add monitors to get specific results on network after security analysis process", py::arg("security_analysis_context"),
          py::arg("contingency_context_type"), py::arg("branch_ids"), py::arg("voltage_level_ids"), py::arg("three_windings_transformer_ids"),
          py::arg("contingency_ids"));

    py::enum_<contingency_context_type>(m, "ContingencyContextType")
            .value("ALL", contingency_context_type::ALL)
            .value("NONE", contingency_context_type::NONE)
            .value("SPECIFIC", contingency_context_type::SPECIFIC)
            .value("ONLY_CONTINGENCIES", contingency_context_type::ONLY_CONTINGENCIES);

    py::enum_<sensitivity_function_type>(m, "SensitivityFunctionType")
            .value("BRANCH_ACTIVE_POWER_1", sensitivity_function_type::BRANCH_ACTIVE_POWER_1)
            .value("BRANCH_CURRENT_1",sensitivity_function_type::BRANCH_CURRENT_1)
            .value("BRANCH_REACTIVE_POWER_1",sensitivity_function_type::BRANCH_REACTIVE_POWER_1)
            .value("BRANCH_ACTIVE_POWER_2",sensitivity_function_type::BRANCH_ACTIVE_POWER_2)
            .value("BRANCH_CURRENT_2",sensitivity_function_type::BRANCH_CURRENT_2)
            .value("BRANCH_REACTIVE_POWER_2",sensitivity_function_type::BRANCH_REACTIVE_POWER_2)
            .value("BRANCH_ACTIVE_POWER_3",sensitivity_function_type::BRANCH_ACTIVE_POWER_3)
            .value("BRANCH_CURRENT_3",sensitivity_function_type::BRANCH_CURRENT_3)
            .value("BRANCH_REACTIVE_POWER_3",sensitivity_function_type::BRANCH_REACTIVE_POWER_3)
            .value("BUS_REACTIVE_POWER",sensitivity_function_type::BUS_REACTIVE_POWER)
            .value("BUS_VOLTAGE",sensitivity_function_type::BUS_VOLTAGE);

    py::enum_<sensitivity_variable_type>(m, "SensitivityVariableType")
            .value("AUTO_DETECT", sensitivity_variable_type::AUTO_DETECT)
            .value("INJECTION_ACTIVE_POWER", sensitivity_variable_type::INJECTION_ACTIVE_POWER)
            .value("INJECTION_REACTIVE_POWER", sensitivity_variable_type::INJECTION_REACTIVE_POWER)
            .value("TRANSFORMER_PHASE", sensitivity_variable_type::TRANSFORMER_PHASE)
            .value("BUS_TARGET_VOLTAGE", sensitivity_variable_type::BUS_TARGET_VOLTAGE)
            .value("HVDC_LINE_ACTIVE_POWER", sensitivity_variable_type::HVDC_LINE_ACTIVE_POWER)
            .value("TRANSFORMER_PHASE_1", sensitivity_variable_type::TRANSFORMER_PHASE_1)
            .value("TRANSFORMER_PHASE_2", sensitivity_variable_type::TRANSFORMER_PHASE_2)
            .value("TRANSFORMER_PHASE_3", sensitivity_variable_type::TRANSFORMER_PHASE_3)
            .value("SHUNT_COMPENSATOR_SUSCEPTANCE", sensitivity_variable_type::SHUNT_COMPENSATOR_SUSCEPTANCE)
            .value("BRANCH_RESISTANCE", sensitivity_variable_type::BRANCH_RESISTANCE)
            .value("BRANCH_REACTANCE", sensitivity_variable_type::BRANCH_REACTANCE)
            .value("BRANCH_ADMITTANCE", sensitivity_variable_type::BRANCH_ADMITTANCE)
            .value("SVC_PILOT_POINT_TARGET_VOLTAGE", sensitivity_variable_type::SVC_PILOT_POINT_TARGET_VOLTAGE);

    m.def("get_post_contingency_results", &pypowsybl::getPostContingencyResults, "get post contingency results of a security analysis", py::arg("result"));
    m.def("get_pre_contingency_result", &pypowsybl::getPreContingencyResult, "get pre contingency result of a security analysis", py::arg("result"));
    m.def("get_operator_strategy_results", &pypowsybl::getOperatorStrategyResults, "get operator strategy results of a security analysis", py::arg("result"));
    m.def("get_node_breaker_view_nodes", &pypowsybl::getNodeBreakerViewNodes, "get all nodes for a voltage level", py::arg("network"), py::arg("voltage_level"));
    m.def("get_node_breaker_view_internal_connections", &pypowsybl::getNodeBreakerViewInternalConnections,
    "get all internal connections for a voltage level", py::arg("network"), py::arg("voltage_level"));
    m.def("get_node_breaker_view_switches", &pypowsybl::getNodeBreakerViewSwitches, "get all switches for a voltage level in bus breaker view", py::arg("network"), py::arg("voltage_level"));
    m.def("get_bus_breaker_view_elements", &pypowsybl::getBusBreakerViewElements, "get all elements for a voltage level in bus breaker view", py::arg("network"), py::arg("voltage_level"));
    m.def("get_bus_breaker_view_buses", &pypowsybl::getBusBreakerViewBuses,
    "get all buses for a voltage level in bus breaker view", py::arg("network"), py::arg("voltage_level"));
    m.def("get_bus_breaker_view_switches", &pypowsybl::getBusBreakerViewSwitches, "get all switches for a voltage level", py::arg("network"), py::arg("voltage_level"));
    m.def("get_switch_flows", &pypowsybl::getSwitchFlows, "get active and reactive flows for the provided switches", py::arg("network"), py::arg("switch_ids"));
    m.def("get_limit_violations", &pypowsybl::getLimitViolations, "get limit violations of a security analysis", py::arg("result"));

    m.def("get_branch_results", &pypowsybl::getBranchResults, "create a table with all branch results computed after security analysis",
          py::arg("result"));
    m.def("get_bus_results", &pypowsybl::getBusResults, "create a table with all bus results computed after security analysis",
          py::arg("result"));
    m.def("get_three_windings_transformer_results", &pypowsybl::getThreeWindingsTransformerResults,
          "create a table with all three windings transformer results computed after security analysis", py::arg("result"));
    m.def("create_element", ::createElementBind, "create a new element on the network", py::arg("network"),  py::arg("dataframes"),  py::arg("elementType"));

    py::enum_<validation_level_type>(m, "ValidationLevel")
        .value("EQUIPMENT", validation_level_type::EQUIPMENT)
        .value("STEADY_STATE_HYPOTHESIS", validation_level_type::STEADY_STATE_HYPOTHESIS)
        .export_values();

    m.def("get_validation_level", &pypowsybl::getValidationLevel, "get the validation level", py::arg("network"));

    m.def("validate", &pypowsybl::validate, "validate", py::arg("network"), py::arg("report_node"));

    m.def("set_min_validation_level", pypowsybl::setMinValidationLevel, "set minimum validation level",
          py::call_guard<py::gil_scoped_release>(), py::arg("network"), py::arg("validation_level"));
    m.def("set_logger", &setLogger, "Setup the logger", py::arg("logger"));
    m.def("get_logger", &getLogger, "Retrieve the logger");
    m.def("remove_elements", &pypowsybl::removeNetworkElements, "delete elements on the network", py::arg("network"),  py::arg("elementIds"));
    m.def("add_network_element_properties", &pypowsybl::addNetworkElementProperties, "add properties on network elements", py::arg("network"), py::arg("dataframe"));
    m.def("remove_network_element_properties", &pypowsybl::removeNetworkElementProperties, "remove properties on network elements", py::arg("network"), py::arg("ids"), py::arg("properties"));
    m.def("get_loadflow_provider_parameters_names", &pypowsybl::getLoadFlowProviderParametersNames, "get provider parameters for a loadflow provider", py::arg("provider"));
    m.def("create_loadflow_parameters_from_json", &pypowsybl::createLoadFlowParametersFromJson, "create loadflow parameters from a JSON string", py::arg("parameters_json"));
    m.def("write_loadflow_parameters_to_json", &pypowsybl::writeLoadFlowParametersToJson, "write loadflow parameters to a JSON string", py::arg("parameters"));
    m.def("create_loadflow_provider_parameters_series_array", &pypowsybl::createLoadFlowProviderParametersSeriesArray, "Create a parameters series array for a given loadflow provider",
          py::arg("provider"));
    m.def("get_security_analysis_provider_parameters_names", &pypowsybl::getSecurityAnalysisProviderParametersNames, "get provider parameters for a security analysis provider", py::arg("provider"));
    m.def("get_sensitivity_analysis_provider_parameters_names", &pypowsybl::getSensitivityAnalysisProviderParametersNames, "get provider parameters for a sensitivity analysis provider", py::arg("provider"));
    m.def("get_dynamic_simulation_provider_parameters_names", &pypowsybl::getDynamicSimulationProviderParametersNames, "get dynamic simulation provider parameters for Dynawo");
    m.def("create_dynamic_simulation_provider_parameters_series_array", &pypowsybl::createDynamicSimulationProviderParametersSeriesArray, "Create a parameters series array for Dynawo");
    m.def("update_extensions", pypowsybl::updateNetworkElementsExtensionsWithSeries, "Update extensions of network elements for a given element type with a series",
          py::call_guard<py::gil_scoped_release>(), py::arg("network"), py::arg("name"), py::arg("table_name"), py::arg("dataframe"));
    m.def("remove_extensions", &pypowsybl::removeExtensions, "Remove extensions from network elements",
          py::call_guard<py::gil_scoped_release>(), py::arg("network"), py::arg("name"), py::arg("ids"));
    m.def("get_network_extensions_dataframe_metadata", &pypowsybl::getNetworkExtensionsDataframeMetadata, "Get dataframe metadata for a given network element extension",
          py::arg("name"), py::arg("table_name"));
    m.def("get_network_extensions_creation_dataframes_metadata", &pypowsybl::getNetworkExtensionsCreationDataframesMetadata, "Get network extension creation tables metadata for a given network element extension",
          py::arg("name"));
    m.def("create_extensions", ::createExtensionsBind, "create extensions of network elements given the extension name",
          py::call_guard<py::gil_scoped_release>(), py::arg("network"),  py::arg("dataframes"),  py::arg("name"));
    m.def("create_report_node", &pypowsybl::createReportNode, "Create a report node", py::arg("task_key"));
    m.def("print_report", &pypowsybl::printReport, "Print a report", py::arg("report_node"));
	m.def("json_report", &pypowsybl::jsonReport, "Print a report in json format", py::arg("report_node"));
    m.def("create_glsk_document", &pypowsybl::createGLSKdocument, "Create a glsk importer.", py::arg("filename"));

    m.def("get_glsk_injection_keys", &pypowsybl::getGLSKinjectionkeys, "Get glsk injection keys available for a country", py::arg("network"), py::arg("importer"), py::arg("country"), py::arg("instant"));

    m.def("get_glsk_countries", &pypowsybl::getGLSKcountries, "Get glsk countries", py::arg("importer"));

    m.def("get_glsk_factors", &pypowsybl::getGLSKInjectionFactors, "Get glsk factors", py::arg("network"), py::arg("importer"), py::arg("country"), py::arg("instant"));

    m.def("get_glsk_factors_start_timestamp", &pypowsybl::getInjectionFactorStartTimestamp, "Get glsk start timestamp", py::arg("importer"));

    m.def("get_glsk_factors_end_timestamp", &pypowsybl::getInjectionFactorEndTimestamp, "Get glsk end timestamp", py::arg("importer"));

    m.def("create_flow_decomposition", &pypowsybl::createFlowDecomposition, "Create a security analysis");

    m.def("add_contingency_for_flow_decomposition", &pypowsybl::addContingencyForFlowDecomposition, "Add a contingency for flow decomposition",
          py::arg("flow_decomposition_context"), py::arg("contingency_id"), py::arg("elements_ids"));

    m.def("add_precontingency_monitored_elements_for_flow_decomposition", &pypowsybl::addPrecontingencyMonitoredElementsForFlowDecomposition, "Add elements before contingency to be monitored for a flow decomposition",
          py::arg("flow_decomposition_context"), py::arg("branch_ids"));

    m.def("add_postcontingency_monitored_elements_for_flow_decomposition", &pypowsybl::addPostcontingencyMonitoredElementsForFlowDecomposition, "Add elements after contingency to be monitored for a flow decomposition",
          py::arg("flow_decomposition_context"), py::arg("branch_ids"), py::arg("contingency_ids"));

    m.def("add_additional_xnec_provider_for_flow_decomposition", &pypowsybl::addAdditionalXnecProviderForFlowDecomposition, "Add an additional default xnec provider for a flow decomposition",
          py::arg("flow_decomposition_context"), py::arg("default_xnec_provider"));

    m.def("run_flow_decomposition", &pypowsybl::runFlowDecomposition, "Run flow decomposition on a network",
          py::call_guard<py::gil_scoped_release>(), py::arg("flow_decomposition_context"), py::arg("network"), py::arg("flow_decomposition_parameters"), py::arg("loadflow_parameters"));

    py::enum_<pypowsybl::RescaleMode>(m, "RescaleMode")
            .value("NONE", pypowsybl::RescaleMode::NONE)
            .value("ACER_METHODOLOGY", pypowsybl::RescaleMode::ACER_METHODOLOGY)
            .value("PROPORTIONAL", pypowsybl::RescaleMode::PROPORTIONAL)
            .value("MAX_CURRENT_OVERLOAD", pypowsybl::RescaleMode::MAX_CURRENT_OVERLOAD);

    py::class_<pypowsybl::FlowDecompositionParameters>(m, "FlowDecompositionParameters")
                .def(py::init(&pypowsybl::createFlowDecompositionParameters))
                .def_readwrite("enable_losses_compensation", &pypowsybl::FlowDecompositionParameters::enable_losses_compensation)
                .def_readwrite("losses_compensation_epsilon", &pypowsybl::FlowDecompositionParameters::losses_compensation_epsilon)
                .def_readwrite("sensitivity_epsilon", &pypowsybl::FlowDecompositionParameters::sensitivity_epsilon)
                .def_readwrite("rescale_mode", &pypowsybl::FlowDecompositionParameters::rescale_mode)
                .def_readwrite("dc_fallback_enabled_after_ac_divergence", &pypowsybl::FlowDecompositionParameters::dc_fallback_enabled_after_ac_divergence)
                .def_readwrite("sensitivity_variable_batch_size", &pypowsybl::FlowDecompositionParameters::sensitivity_variable_batch_size);

    py::enum_<pypowsybl::DefaultXnecProvider>(m, "DefaultXnecProvider", "Define the default xnec providers")
            .value("GT_5_PERC_ZONE_TO_ZONE_PTDF", pypowsybl::DefaultXnecProvider::GT_5_PERC_ZONE_TO_ZONE_PTDF, "Select branches on base case with greater than 5 perc zone to zone PTDF or that is an interconnection.")
            .value("ALL_BRANCHES", pypowsybl::DefaultXnecProvider::ALL_BRANCHES, "Select all branches in a network.")
            .value("INTERCONNECTIONS", pypowsybl::DefaultXnecProvider::INTERCONNECTIONS, "Select all the interconnections in a network.");

    m.def("get_connectables_order_positions", &pypowsybl::getConnectablesOrderPositions, "Get connectables order positions", py::arg("network"), py::arg("voltage_level_id"));

    m.def("get_unused_order_positions", &pypowsybl::getUnusedConnectableOrderPositions, "Get unused order positions before or after", py::arg("network"), py::arg("busbar_section_id"), py::arg("before_or_after"));

    m.def("remove_aliases", &pypowsybl::removeAliases, "remove specified aliases on a network", py::arg("network"), py::arg("dataframe"));

    m.def("remove_internal_connections", &pypowsybl::removeInternalConnections, "remove specified internal connections", py::arg("network"), py::arg("dataframe"));

    m.def("close", &pypowsybl::closePypowsybl, "Closes pypowsybl module.");

    m.def("remove_elements_modification", &pypowsybl::removeElementsModification, "remove a list of feeder bays", py::arg("network"), py::arg("connectable_ids"), py::arg("extraDataDf"), py::arg("remove_modification_type"), py::arg("raise_exception"), py::arg("report_node"));

    dynamicSimulationBindings(m);
    voltageInitializerBinding(m);

    m.def("get_network_modification_metadata", &pypowsybl::getModificationMetadata, "Get network modification metadata", py::arg("network_modification_type"));

    m.def("get_network_modification_metadata_with_element_type", &pypowsybl::getModificationMetadataWithElementType, "Get network modification metadata with element type", py::arg("network_modification_type"), py::arg("element_type"));

    m.def("create_network_modification", ::createNetworkModificationBind, "Create and apply network modification", py::arg("network"), py::arg("dataframe"), py::arg("network_modification_type"), py::arg("raise_exception"), py::arg("report_node"));

    m.def("split_or_merge_transformers", &pypowsybl::splitOrMergeTransformers, "Replace 3-windings transformers with 3 2-windings transformers",
          py::arg("network"), py::arg("transformer_ids"), py::arg("merge"), py::arg("report_node"));

    m.def("create_scalable", &pypowsybl::createScalable, "Create a Scalable", py::arg("type"), py::arg("injection_id"),
        py::arg("min_value"), py::arg("max_value"), py::arg("children"), py::arg("percentages"));

    m.def("scale", &pypowsybl::scale, "Scale active power according to the provided Scalable", py::arg("network"), py::arg("scalable"),
          py::arg("scaling_parameters"), py::arg("asked"));

    m.def("compute_proportional_scalable_percentages", &pypowsybl::computeProportionalScalablePercentages, "Computes distribution percentages",
        py::arg("injection_id"), py::arg("mode"), py::arg("network"));

    py::enum_<pypowsybl::ScalingType>(m, "ScalingType")
            .value("DELTA_P", pypowsybl::ScalingType::DELTA_P)
            .value("TARGET_P", pypowsybl::ScalingType::TARGET_P);

    py::enum_<pypowsybl::Priority>(m, "Priority")
            .value("RESPECT_OF_VOLUME_ASKED", pypowsybl::Priority::RESPECT_OF_VOLUME_ASKED)
            .value("RESPECT_OF_DISTRIBUTION", pypowsybl::Priority::RESPECT_OF_DISTRIBUTION)
            .value("ONESHOT", pypowsybl::Priority::ONESHOT);

    py::enum_<pypowsybl::ScalingConvention>(m, "ScalingConvention")
            .value("GENERATOR_SCALING_CONVENTION", pypowsybl::ScalingConvention::GENERATOR_SCALING_CONVENTION)
            .value("LOAD_SCALING_CONVENTION", pypowsybl::ScalingConvention::LOAD_SCALING_CONVENTION);

    py::class_<pypowsybl::ScalingParameters>(m, "ScalingParameters")
        .def(py::init(&pypowsybl::createScalingParameters))
        .def_readwrite("scaling_convention", &pypowsybl::ScalingParameters::scaling_convention)
        .def_readwrite("constant_power_factor", &pypowsybl::ScalingParameters::constant_power_factor)
        .def_readwrite("reconnect", &pypowsybl::ScalingParameters::reconnect)
        .def_readwrite("allows_generator_out_of_active_power_limits", &pypowsybl::ScalingParameters::allows_generator_out_of_active_power_limits)
        .def_readwrite("priority", &pypowsybl::ScalingParameters::priority)
        .def_readwrite("scaling_type", &pypowsybl::ScalingParameters::scaling_type)
        .def_readwrite("ignored_injection_ids", &pypowsybl::ScalingParameters::ignored_injection_ids);

    py::enum_<distribution_mode>(m, "DistributionMode")
            .value("PROPORTIONAL_TO_TARGETP", PROPORTIONAL_TO_TARGETP)
            .value("PROPORTIONAL_TO_PMAX", PROPORTIONAL_TO_PMAX)
            .value("PROPORTIONAL_TO_DIFF_PMAX_TARGETP", PROPORTIONAL_TO_DIFF_PMAX_TARGETP)
            .value("PROPORTIONAL_TO_DIFF_TARGETP_PMIN", PROPORTIONAL_TO_DIFF_TARGETP_PMIN)
            .value("PROPORTIONAL_TO_P0", PROPORTIONAL_TO_P0)
            .value("UNIFORM_DISTRIBUTION", UNIFORM_DISTRIBUTION);

    py::enum_<pypowsybl::InitialVoltageProfileMode>(m, "InitialVoltageProfileMode", "configure the voltage profile to use for the short-circuit study")
            .value("NOMINAL", pypowsybl::InitialVoltageProfileMode::NOMINAL,
                   "Nominal voltages are used for the calculation.")
            .value("PREVIOUS_VALUE", pypowsybl::InitialVoltageProfileMode::PREVIOUS_VALUE,
                   "Voltage profile calculated by the load flow is used for the calculation.");

    py::enum_<pypowsybl::ShortCircuitStudyType>(m, "ShortCircuitStudyType", "Indicates the type of short circuit study")
            .value("SUB_TRANSIENT", pypowsybl::ShortCircuitStudyType::SUB_TRANSIENT,
                   "It is the first stage of the short circuit, right when the fault happens. The subtransient reactance of generators will be used.")
            .value("TRANSIENT", pypowsybl::ShortCircuitStudyType::TRANSIENT,
                   "The second stage of the short circuit, before the system stabilizes. The transient reactance of generators will be used.")
            .value("STEADY_STATE", pypowsybl::ShortCircuitStudyType::STEADY_STATE,
                   "The last stage of the short circuit, once all transient effects are gone.");

    py::class_<pypowsybl::ShortCircuitAnalysisParameters>(m, "ShortCircuitAnalysisParameters")
        .def(py::init(&pypowsybl::createShortCircuitAnalysisParameters))
        .def_readwrite("with_voltage_result", &pypowsybl::ShortCircuitAnalysisParameters::with_voltage_result)
        .def_readwrite("with_feeder_result", &pypowsybl::ShortCircuitAnalysisParameters::with_feeder_result)
        .def_readwrite("with_limit_violations", &pypowsybl::ShortCircuitAnalysisParameters::with_limit_violations)
        .def_readwrite("study_type", &pypowsybl::ShortCircuitAnalysisParameters::study_type)
        .def_readwrite("with_fortescue_result", &pypowsybl::ShortCircuitAnalysisParameters::with_fortescue_result)
        .def_readwrite("min_voltage_drop_proportional_threshold", &pypowsybl::ShortCircuitAnalysisParameters::min_voltage_drop_proportional_threshold)
        .def_readwrite("initial_voltage_profile_mode", &pypowsybl::ShortCircuitAnalysisParameters::initial_voltage_profile_mode)
        .def_readwrite("provider_parameters_keys", &pypowsybl::ShortCircuitAnalysisParameters::provider_parameters_keys)
        .def_readwrite("provider_parameters_values", &pypowsybl::ShortCircuitAnalysisParameters::provider_parameters_values);

    m.def("set_default_shortcircuit_analysis_provider", &pypowsybl::setDefaultShortCircuitAnalysisProvider, "Set default short-circuit analysis provider", py::arg("provider"));
    m.def("get_default_shortcircuit_analysis_provider", &pypowsybl::getDefaultShortCircuitAnalysisProvider, "Get default short-circuit analysis provider");
    m.def("get_shortcircuit_provider_names", &pypowsybl::getShortCircuitAnalysisProviderNames, "Get supported short-circuit analysis providers");
    m.def("get_shortcircuit_provider_parameters_names", &pypowsybl::getShortCircuitAnalysisProviderParametersNames, "get provider parameters for a short-circuit analysis provider", py::arg("provider"));
    m.def("create_shortcircuit_analysis", &pypowsybl::createShortCircuitAnalysis, "Create a short-circuit analysis");
    m.def("run_shortcircuit_analysis", &pypowsybl::runShortCircuitAnalysis, "Run a short-circuit analysis", py::call_guard<py::gil_scoped_release>(),
          py::arg("shortcircuit_analysis_context"), py::arg("network"), py::arg("parameters"),
          py::arg("provider"), py::arg("report_node"));

    m.def("get_faults_dataframes_metadata", &pypowsybl::getFaultsMetaData, "Get faults metadata");
    m.def("set_faults", &pypowsybl::setFaults, "define faults for a short-circuit analysis", py::arg("analysisContext"),  py::arg("dataframe"));
    m.def("get_fault_results", &pypowsybl::getFaultResults, "gets the fault results computed after short-circuit analysis",
          py::arg("result"), py::arg("with_fortescue_result"));
    m.def("get_feeder_results", &pypowsybl::getFeederResults, "gets the feeder results computed after short-circuit analysis",
          py::arg("result"), py::arg("with_fortescue_result"));
    m.def("get_short_circuit_limit_violations", &pypowsybl::getShortCircuitLimitViolations, "gets the limit violations of a short-circuit analysis", py::arg("result"));
    m.def("get_short_circuit_bus_results", &pypowsybl::getShortCircuitBusResults, "gets the bus results of a short-circuit analysis", py::arg("result"), py::arg("with_fortescue_result"));

    py::enum_<pypowsybl::StateEstimationVoltageInitMode>(m, "StateEstimationVoltageInitMode", "The voltages that a state estimation starts from")
            .value("UNIFORM_VALUES", pypowsybl::StateEstimationVoltageInitMode::UNIFORM_VALUES, "a magnitude of 1 per unit and an angle of 0 at every bus")
            .value("PREVIOUS_VALUES", pypowsybl::StateEstimationVoltageInitMode::PREVIOUS_VALUES, "the voltages that are stored in the network")
            .value("DC_VALUES", pypowsybl::StateEstimationVoltageInitMode::DC_VALUES, "the angles of a DC load flow, with magnitudes of 1 per unit");

    py::enum_<pypowsybl::ZeroInjectionMode>(m, "ZeroInjectionMode", "The handling of a bus without equipment that injects power. The injection of such a bus is zero")
            .value("IGNORED", pypowsybl::ZeroInjectionMode::IGNORED, "the estimation does not use the zero injection of the bus")
            .value("HIGH_CONFIDENCE_MEASUREMENT", pypowsybl::ZeroInjectionMode::HIGH_CONFIDENCE_MEASUREMENT, "the estimation adds a measurement of value zero with a very small standard deviation")
            .value("EQUALITY_CONSTRAINT", pypowsybl::ZeroInjectionMode::EQUALITY_CONSTRAINT, "the estimation enforces an injection of exactly zero");

    py::enum_<pypowsybl::BusInjectionPolicy>(m, "BusInjectionPolicy", "The handling of a bus where some of the equipment that injects power has no power measurement")
            .value("REQUIRE_ALL_METERED", pypowsybl::BusInjectionPolicy::REQUIRE_ALL_METERED, "the power measurements of the equipment of a bus are used only when all the equipment that injects power at the bus has a power measurement")
            .value("SUM_METERED", pypowsybl::BusInjectionPolicy::SUM_METERED, "the power measurements of the equipment of a bus are summed, and the power of equipment without a measurement is taken as zero");

    py::enum_<pypowsybl::DuplicateMeasurementPolicy>(m, "DuplicateMeasurementPolicy", "The handling of several measurements of the same quantity at the same place")
            .value("MERGE_INVERSE_VARIANCE", pypowsybl::DuplicateMeasurementPolicy::MERGE_INVERSE_VARIANCE, "the measurements are merged into one, weighted by the inverse of their variances")
            .value("KEEP_ALL", pypowsybl::DuplicateMeasurementPolicy::KEEP_ALL, "each measurement is used separately")
            .value("THROW", pypowsybl::DuplicateMeasurementPolicy::THROW, "the estimation raises an error");

    py::enum_<pypowsybl::UnobservablePolicy>(m, "UnobservablePolicy", "The handling of a synchronous component that the measurements do not make fully observable")
            .value("THROW", pypowsybl::UnobservablePolicy::THROW, "the estimation raises an error")
            .value("SKIP_COMPONENT", pypowsybl::UnobservablePolicy::SKIP_COMPONENT, "the component is not estimated, and its status is UNOBSERVABLE")
            .value("ESTIMATE_OBSERVABLE_ISLANDS", pypowsybl::UnobservablePolicy::ESTIMATE_OBSERVABLE_ISLANDS, "each observable island of the component is estimated separately");

    py::enum_<pypowsybl::StateEstimationComponentMode>(m, "StateEstimationComponentMode", "The synchronous components that are estimated")
            .value("MAIN_CONNECTED", pypowsybl::StateEstimationComponentMode::MAIN_CONNECTED, "every synchronous component of the main connected component")
            .value("ALL", pypowsybl::StateEstimationComponentMode::ALL, "every synchronous component of the network")
            .value("MAIN_SYNCHRONOUS", pypowsybl::StateEstimationComponentMode::MAIN_SYNCHRONOUS, "the main synchronous component only");

    py::class_<pypowsybl::StateEstimationParameters>(m, "StateEstimationParameters")
        .def(py::init(&pypowsybl::createStateEstimationParameters))
        .def_readwrite("voltage_init_mode", &pypowsybl::StateEstimationParameters::voltage_init_mode)
        .def_readwrite("zero_injection_mode", &pypowsybl::StateEstimationParameters::zero_injection_mode)
        .def_readwrite("bus_injection_policy", &pypowsybl::StateEstimationParameters::bus_injection_policy)
        .def_readwrite("duplicate_measurement_policy", &pypowsybl::StateEstimationParameters::duplicate_measurement_policy)
        .def_readwrite("unobservable_policy", &pypowsybl::StateEstimationParameters::unobservable_policy)
        .def_readwrite("component_mode", &pypowsybl::StateEstimationParameters::component_mode)
        .def_readwrite("relative_standard_deviation_floor", &pypowsybl::StateEstimationParameters::relative_standard_deviation_floor)
        .def_readwrite("residual_threshold", &pypowsybl::StateEstimationParameters::residual_threshold)
        .def_readwrite("write_results_to_network", &pypowsybl::StateEstimationParameters::write_results_to_network)
        .def_readwrite("provider_parameters_keys", &pypowsybl::StateEstimationParameters::provider_parameters_keys)
        .def_readwrite("provider_parameters_values", &pypowsybl::StateEstimationParameters::provider_parameters_values);

    m.def("set_default_state_estimation_provider", &pypowsybl::setDefaultStateEstimationProvider, "Set default state estimation provider", py::arg("provider"));
    m.def("get_default_state_estimation_provider", &pypowsybl::getDefaultStateEstimationProvider, "Get default state estimation provider");
    m.def("get_state_estimation_provider_names", &pypowsybl::getStateEstimationProviderNames, "Get supported state estimation providers");
    m.def("get_state_estimation_provider_parameters_names", &pypowsybl::getStateEstimationProviderParametersNames, "get provider parameters for a state estimation provider", py::arg("provider"));
    m.def("run_state_estimation", &pypowsybl::runStateEstimation, "Run a state estimation", py::call_guard<py::gil_scoped_release>(),
          py::arg("network"), py::arg("parameters"), py::arg("provider"), py::arg("report_node"));
    m.def("get_state_estimation_result_status", &pypowsybl::getStateEstimationResultStatus, "gets the status of a state estimation", py::arg("result"));
    m.def("get_state_estimation_component_results", &pypowsybl::getStateEstimationComponentResults, "gets the component results of a state estimation", py::arg("result"));
    m.def("get_state_estimation_bus_results", &pypowsybl::getStateEstimationBusResults, "gets the bus results of a state estimation", py::arg("result"));
    m.def("get_state_estimation_measurement_results", &pypowsybl::getStateEstimationMeasurementResults, "gets the measurement results of a state estimation", py::arg("result"));
    m.def("get_state_estimation_quantity_accuracies", &pypowsybl::getStateEstimationQuantityAccuracies, "gets the accuracies of the quantities estimated by a state estimation", py::arg("result"));
    m.def("run_observability_analysis", &pypowsybl::runObservabilityAnalysis, "Run an observability analysis", py::call_guard<py::gil_scoped_release>(),
          py::arg("network"), py::arg("parameters"), py::arg("provider"), py::arg("report_node"));
    m.def("get_observability_result_status", &pypowsybl::getObservabilityResultStatus, "gets the status of an observability analysis", py::arg("result"));
    m.def("get_observability_result_status_text", &pypowsybl::getObservabilityResultStatusText, "gets the status text of an observability analysis", py::arg("result"));
    m.def("get_observability_islands", &pypowsybl::getObservabilityIslands, "gets the islands of an observability analysis", py::arg("result"));
    m.def("get_observability_elements", &pypowsybl::getObservabilityElements, "gets the observability of the elements", py::arg("result"));
    m.def("get_observability_redundancies", &pypowsybl::getObservabilityRedundancies, "gets the redundancy of the measured quantities", py::arg("result"));

    m.def("create_rao", &pypowsybl::createRao, "Create rao context");
    m.def("run_rao", &pypowsybl::runRaoWithParameters, py::call_guard<py::gil_scoped_release>(), "Run a rao from buffered inputs",
        py::arg("network"), py::arg("crac"), py::arg("rao_context"), py::arg("parameters"));
    m.def("load_crac_source_with_parameters", ::loadCracSourceWithParameters, py::call_guard<py::gil_scoped_release>(), "Load crac source",
                        py::arg("network"), py::arg("crac_source"), py::arg("filename"), py::arg("parameters_source"));
    m.def("load_glsk_source", ::loadGlskSource, py::call_guard<py::gil_scoped_release>(), "Set glsk source", py::arg("glsk_source"));
    m.def("get_crac", &pypowsybl::getCrac, "Get crac associated to the rao context", py::arg("rao_context"));
    m.def("set_loopflow_glsk", &pypowsybl::setLoopFlowGlsk, "Set the glsk used for loop flow in rao run", py::arg("rao_context"), py::arg("glsk"));
    m.def("set_monitoring_glsk", &pypowsybl::setMonitoringGlsk, "Set the glsk used for the rao angle monitoring", py::arg("rao_context"), py::arg("glsk"));
    m.def("load_result_source", ::loadResultSource, py::call_guard<py::gil_scoped_release>(), "Load result source",
            py::arg("crac"), py::arg("result_source"));
    m.def("create_default_rao_parameters", &pypowsybl::createDefaultRaoParameters, "Create a default rao parameter");
    m.def("load_rao_parameters", ::loadRaoParametersFromBuffer, "Load rao parameters from a buffer", py::arg("parameters_buffer"));
    m.def("serialize_rao_parameters", ::saveRaoParametersToBinaryBuffer, "Serialize rao parameters to a buffer", py::arg("rao_parameters"));
    m.def("serialize_rao_results_to_buffer", ::saveRaoResultsToBinaryBuffer, "Run a rao", py::arg("rao_result"), py::arg("crac"));
    m.def("get_rao_result_status", &pypowsybl::getRaoResultStatus, "Get the status of a rao result", py::arg("rao_result"));
    m.def("get_flow_cnec_results", &pypowsybl::getFlowCnecResults, "Get rao flow cnec results", py::arg("crac"), py::arg("rao_result"));
    m.def("get_angle_cnec_results", &pypowsybl::getAngleCnecResults, "Get rao angle cnec results", py::arg("crac"), py::arg("rao_result"));
    m.def("get_voltage_cnec_results", &pypowsybl::getVoltageCnecResults, "Get rao voltage cnec results", py::arg("crac"), py::arg("rao_result"));
    m.def("get_remedial_action_results", &pypowsybl::getRemedialActionResults, "Get rao remedial actions results", py::arg("crac"), py::arg("rao_result"));
    m.def("get_network_action_results", &pypowsybl::getNetworkActionResults, "Get RAO network actions results", py::arg("crac"), py::arg("rao_result"));
    m.def("get_pst_range_action_results", &pypowsybl::getPstRangeActionResults, "Get RAO PST range actions results", py::arg("crac"), py::arg("rao_result"));
    m.def("get_range_action_results", &pypowsybl::getRangeActionResults, "Get RAO range actions results (non-PST)", py::arg("crac"), py::arg("rao_result"));
    m.def("get_cost_results", &pypowsybl::getCostResults, "Get rao cost results", py::arg("crac"), py::arg("rao_result"));
    m.def("get_global_cost_results", &pypowsybl::getGlobalCostResults, "Get global rao cost results", py::arg("crac"), py::arg("rao_result"));
    m.def("get_cost_results_for_timestamp", &pypowsybl::getCostResultsForTimestamp, "Get rao cost results for a timestamp", py::arg("crac"), py::arg("rao_result"), py::arg("timestamp"));
    m.def("get_virtual_cost_names", &pypowsybl::getVirtualCostNames, "Get virtual cost names", py::arg("rao_result"));
    m.def("get_virtual_cost_results", &pypowsybl::getVirtualCostsResults, "Get rao virtual cost results", py::arg("crac"), py::arg("rao_result"), py::arg("virtual_cost_name"));
    m.def("run_voltage_monitoring", &pypowsybl::runVoltageMonitoring, py::call_guard<py::gil_scoped_release>(), "Run voltage monitoring", py::arg("network"), py::arg("result_handle"), py::arg("crac_handle"), py::arg("context_handle"), py::arg("rao_parameters"), py::arg("provider"));
    m.def("run_angle_monitoring", &pypowsybl::runAngleMonitoring, py::call_guard<py::gil_scoped_release>(), "Run angle monitoring", py::arg("network"), py::arg("result_handle"), py::arg("crac_handle"), py::arg("context_handle"), py::arg("rao_parameters"), py::arg("provider"));
    m.def("run_marmot", &pypowsybl::runMarmot, py::call_guard<py::gil_scoped_release>(), "Run marmot", py::arg("timestamps"), py::arg("networks"), py::arg("cracs"), py::arg("parameters"), py::arg("constraints"));
    m.def("load_time_coupled_constraints", ::loadTimeCoupledConstraintsSource, py::call_guard<py::gil_scoped_release>(), "Load time coupled constraints", py::arg("constraints_source"));

    m.def("get_instants", &pypowsybl::getInstants, "Get crac instants", py::arg("crac"));
    m.def("get_max_remedial_actions_usage_limits", &pypowsybl::getMaxRemedialActionsUsageLimits, "Get max remedial actions usage limit", py::arg("crac"));
    m.def("get_max_topological_actions_per_tso_usage_limits", &pypowsybl::getMaxTopologicalActionsPerTsoUsageLimits, "Get max topological action per tso usage limit", py::arg("crac"));
    m.def("get_max_pst_actions_per_tso_usage_limits", &pypowsybl::getMaxPstActionsPerTsoUsageLimits, "Get max pst action per tso usage limit", py::arg("crac"));
    m.def("get_max_remedial_actions_per_tso_usage_limits", &pypowsybl::getMaxRemedialActionsPerTsoUsageLimits, "Get max remedial action per tso usage limit", py::arg("crac"));
    m.def("get_max_elementary_actions_per_tso_usage_limits", &pypowsybl::getMaxElementaryActionsPerTsoUsageLimits, "Get max elementary action per tso usage limit", py::arg("crac"));
    m.def("get_crac_contingencies", &pypowsybl::getCracContingencies, "Get crac contingencies", py::arg("crac"));
    m.def("get_crac_contingency_elements", &pypowsybl::getCracContingencyElements, "Get crac contingency elements", py::arg("crac"));
    m.def("get_flow_cnecs", &pypowsybl::getFlowCnecs, "Get crac flow cnecs", py::arg("crac"));
    m.def("get_angle_cnecs", &pypowsybl::getAngleCnecs, "Get crac angle cnecs", py::arg("crac"));
    m.def("get_voltage_cnecs", &pypowsybl::getVoltageCnecs, "Get crac voltage cnecs", py::arg("crac"));
    m.def("get_thresholds", &pypowsybl::getThresholds, "Get crac thresholds", py::arg("crac"));
    m.def("get_crac_pst_range_actions", &pypowsybl::getCracPstRangeActions, "Get crac pst range actions", py::arg("crac"));
    m.def("get_crac_hvdc_range_actions", &pypowsybl::getCracHvdcRangeActions, "Get crac hvdc range actions", py::arg("crac"));
    m.def("get_crac_injection_range_actions", &pypowsybl::getCracInjectionRangeActions, "Get crac injection range actions", py::arg("crac"));
    m.def("get_network_element_ids_and_keys", &pypowsybl::getNetworkElementIdsAndKeys, "Get crac injection ra elements", py::arg("crac"));
    m.def("get_crac_counter_trade_range_actions", &pypowsybl::getCracCounterTradeRangeActions, "Get crac counter trade range actions", py::arg("crac"));
    m.def("get_crac_counter_trade_connected_areas", &pypowsybl::getCracCounterTradeConnectedAreas, "Get crac counter trade connected areas", py::arg("crac"));
    m.def("get_crac_range_action_ranges", &pypowsybl::getCracRangeActionRanges, "Get crac range action ranges", py::arg("crac"));
    m.def("get_crac_network_actions", &pypowsybl::getCracNetworkActions, "Get crac network actions", py::arg("crac"));
    m.def("get_crac_terminal_connection_actions", &pypowsybl::getCracTerminalConnectionActions, "Get terminal connection actions", py::arg("crac"));
    m.def("get_crac_pst_tap_position_actions", &pypowsybl::getCracPstTapPositionActions, "Get pst tap position actions", py::arg("crac"));
    m.def("get_crac_generator_actions", &pypowsybl::getCracGeneratorActions, "Get generator actions", py::arg("crac"));
    m.def("get_crac_load_actions", &pypowsybl::getCracLoadActions, "Get load actions", py::arg("crac"));
    m.def("get_crac_boundary_line_actions", &pypowsybl::getCracBoundaryLineActions, "Get boundary line actions", py::arg("crac"));
    m.def("get_crac_shunt_compensator_position_actions", &pypowsybl::getCracShuntCompensatorPositionActions, "Get shunt compensator position actions", py::arg("crac"));
    m.def("get_crac_switch_actions", &pypowsybl::getCracSwitchActions, "Get switch actions", py::arg("crac"));
    m.def("get_crac_switch_pairs", &pypowsybl::getCracSwitchPairs, "Get switch pairs", py::arg("crac"));
    m.def("get_on_instant_usage_rules", &pypowsybl::getOnInstantUsageRules, "Get on instant usage rules", py::arg("crac"));
    m.def("get_on_contingency_state_usage_rules", &pypowsybl::getOnContingencyStateUsageRules, "Get on contingency state usage rules", py::arg("crac"));
    m.def("get_on_constraint_usage_rules", &pypowsybl::getOnConstraintUsageRules, "Get on constraint usage rules", py::arg("crac"));
    m.def("get_on_flow_constraint_in_country_usage_rules", &pypowsybl::getOnFlowConstraintInCountryUsageRules, "Get on flow constraint in country usage rules", py::arg("crac"));

    py::enum_<Grid2opStringValueType>(m, "Grid2opStringValueType")
            .value("VOLTAGE_LEVEL_NAME", Grid2opStringValueType::VOLTAGE_LEVEL_NAME)
            .value("LOAD_NAME", Grid2opStringValueType::LOAD_NAME)
            .value("GENERATOR_NAME", Grid2opStringValueType::GENERATOR_NAME)
            .value("SHUNT_NAME", Grid2opStringValueType::SHUNT_NAME)
            .value("BRANCH_NAME", Grid2opStringValueType::BRANCH_NAME);

    py::enum_<Grid2opIntegerValueType>(m, "Grid2opIntegerValueType")
            .value("LOAD_VOLTAGE_LEVEL_NUM", Grid2opIntegerValueType::LOAD_VOLTAGE_LEVEL_NUM)
            .value("GENERATOR_VOLTAGE_LEVEL_NUM", Grid2opIntegerValueType::GENERATOR_VOLTAGE_LEVEL_NUM)
            .value("SHUNT_VOLTAGE_LEVEL_NUM", Grid2opIntegerValueType::SHUNT_VOLTAGE_LEVEL_NUM)
            .value("BRANCH_VOLTAGE_LEVEL_NUM_1", Grid2opIntegerValueType::BRANCH_VOLTAGE_LEVEL_NUM_1)
            .value("BRANCH_VOLTAGE_LEVEL_NUM_2", Grid2opIntegerValueType::BRANCH_VOLTAGE_LEVEL_NUM_2)
            .value("SHUNT_LOCAL_BUS", Grid2opIntegerValueType::SHUNT_LOCAL_BUS)
            .value("TOPO_VECT", Grid2opIntegerValueType::TOPO_VECT);

    py::enum_<Grid2opDoubleValueType>(m, "Grid2opDoubleValueType")
            .value("LOAD_P", Grid2opDoubleValueType::LOAD_P)
            .value("LOAD_Q", Grid2opDoubleValueType::LOAD_Q)
            .value("LOAD_V", Grid2opDoubleValueType::LOAD_V)
            .value("LOAD_ANGLE", Grid2opDoubleValueType::LOAD_ANGLE)
            .value("GENERATOR_P", Grid2opDoubleValueType::GENERATOR_P)
            .value("GENERATOR_Q", Grid2opDoubleValueType::GENERATOR_Q)
            .value("GENERATOR_V", Grid2opDoubleValueType::GENERATOR_V)
            .value("GENERATOR_ANGLE", Grid2opDoubleValueType::GENERATOR_ANGLE)
            .value("SHUNT_P", Grid2opDoubleValueType::SHUNT_P)
            .value("SHUNT_Q", Grid2opDoubleValueType::SHUNT_Q)
            .value("SHUNT_V", Grid2opDoubleValueType::SHUNT_V)
            .value("SHUNT_ANGLE", Grid2opDoubleValueType::SHUNT_ANGLE)
            .value("BRANCH_P1", Grid2opDoubleValueType::BRANCH_P1)
            .value("BRANCH_P2", Grid2opDoubleValueType::BRANCH_P2)
            .value("BRANCH_Q1", Grid2opDoubleValueType::BRANCH_Q1)
            .value("BRANCH_Q2", Grid2opDoubleValueType::BRANCH_Q2)
            .value("BRANCH_V1", Grid2opDoubleValueType::BRANCH_V1)
            .value("BRANCH_V2", Grid2opDoubleValueType::BRANCH_V2)
            .value("BRANCH_ANGLE1", Grid2opDoubleValueType::BRANCH_ANGLE1)
            .value("BRANCH_ANGLE2", Grid2opDoubleValueType::BRANCH_ANGLE2)
            .value("BRANCH_I1", Grid2opDoubleValueType::BRANCH_I1)
            .value("BRANCH_I2", Grid2opDoubleValueType::BRANCH_I2)
            .value("BRANCH_PERMANENT_LIMIT_A", Grid2opDoubleValueType::BRANCH_PERMANENT_LIMIT_A);

    py::enum_<Grid2opUpdateDoubleValueType>(m, "Grid2opUpdateDoubleValueType")
            .value("UPDATE_LOAD_P", Grid2opUpdateDoubleValueType::UPDATE_LOAD_P)
            .value("UPDATE_LOAD_Q", Grid2opUpdateDoubleValueType::UPDATE_LOAD_Q)
            .value("UPDATE_GENERATOR_P", Grid2opUpdateDoubleValueType::UPDATE_GENERATOR_P)
            .value("UPDATE_GENERATOR_V", Grid2opUpdateDoubleValueType::UPDATE_GENERATOR_V);

    py::enum_<Grid2opUpdateIntegerValueType>(m, "Grid2opUpdateIntegerValueType")
            .value("UPDATE_LOAD_BUS", Grid2opUpdateIntegerValueType::UPDATE_LOAD_BUS)
            .value("UPDATE_GENERATOR_BUS", Grid2opUpdateIntegerValueType::UPDATE_GENERATOR_BUS)
            .value("UPDATE_SHUNT_BUS", Grid2opUpdateIntegerValueType::UPDATE_SHUNT_BUS)
            .value("UPDATE_BRANCH_BUS1", Grid2opUpdateIntegerValueType::UPDATE_BRANCH_BUS1)
            .value("UPDATE_BRANCH_BUS2", Grid2opUpdateIntegerValueType::UPDATE_BRANCH_BUS2);

    m.def("create_grid2op_backend", &pypowsybl::createGrid2opBackend, "Create a Grid2op backend", py::arg("network"),
          py::arg("consider_open_branch_reactive_flow"), py::arg("check_isolated_and_disconnected_injections"), py::arg("buses_per_voltage_level"), py::arg("connect_all_elements_to_first_bus"));
    m.def("free_grid2op_backend", &pypowsybl::freeGrid2opBackend, "Free a Grid2op backend", py::arg("backend"));
    m.def("get_grid2op_string_value", &pypowsybl::getGrid2opStringValue, "From a Grid2op backend get a string value vector", py::arg("backend"), py::arg("value_type"));
    m.def("get_grid2op_integer_value", &::pyGetGrid2opIntegerValue, "From a Grid2op backend get a integer value vector", py::arg("backend"), py::arg("value_type"));
    m.def("get_grid2op_double_value", &::pyGetGrid2opDoubleValue, "From a Grid2op backend get a double value vector", py::arg("backend"), py::arg("value_type"));
    m.def("update_grid2op_double_value", &::pyUpdateGrid2opDoubleValue, "From a Grid2op backend update a double value vector", py::arg("backend"), py::arg("value_type"), py::arg("value"), py::arg("changed"));
    m.def("update_grid2op_integer_value", &::pyUpdateGrid2opIntegerValue, "From a Grid2op backend update a integer value vector", py::arg("backend"), py::arg("value_type"), py::arg("value"), py::arg("changed"));
    m.def("check_grid2op_isolated_and_disconnected_injections", &pypowsybl::checkGrid2opIsolatedAndDisconnectedInjections, "From a Grid2op backend check if there is isolated or disconnected injections", py::arg("backend"));
    m.def("run_grid2op_loadflow", &pypowsybl::runGrid2opLoadFlow, "From a Grid2op backend, run a load flow", py::call_guard<py::gil_scoped_release>(), py::arg("backend"), py::arg("parameters"),
        py::arg("report_node"));
}

void onLoadFlowResult(array* resultsPtr, void* resultFuturePtr) {
    py::gil_scoped_acquire acquire;
    py::object resultsFuture = py::reinterpret_steal<py::object>((PyObject*) resultFuturePtr); // automatically decrease ref counter
    try {
        resultsFuture.attr("set_results")(new pypowsybl::LoadFlowComponentResultArray(resultsPtr));
    } catch (py::error_already_set& err) {
        err.restore();
    }
}

void onLoadFlowException(const char* message, void* resultFuturePtr) {
    py::gil_scoped_acquire acquire;
    py::object resultsFuture = py::reinterpret_steal<py::object>((PyObject*) resultFuturePtr); // automatically decrease ref counter
    try {
        resultsFuture.attr("set_exception_message")(message);
    } catch (py::error_already_set& err) {
        err.restore();
    }
}

void runLoadFlowAsyncPython(const pypowsybl::JavaHandle& network, const std::string& variantId,
                            const pypowsybl::LoadFlowParameters& parameters, const std::string& provider,
                            pypowsybl::JavaHandle* reportNode, py::object resultsFuture) {
    auto c_parameters = parameters.to_c_struct();
    auto onLoadFlowResultPtr = &onLoadFlowResult;
    auto onLoadFlowExceptionPtr = &onLoadFlowException;
    PyObject* resultsFuturePtr = resultsFuture.ptr();
    Py_INCREF(resultsFuturePtr);  // to ensure we own the reference
    pypowsybl::PowsyblCaller::get()->callJava(::runLoadFlowAsync,
                                              network,
                                              (char*) variantId.data(),
                                              c_parameters.get(),
                                              (char*) provider.data(),
                                              (reportNode == nullptr) ? nullptr : *reportNode,
                                              reinterpret_cast<void *&>(onLoadFlowResultPtr),
                                              reinterpret_cast<void *&>(onLoadFlowExceptionPtr),
                                              (void*) resultsFuturePtr);
}

void setLogLevelFromPythonLogger(pypowsybl::GraalVmGuard* guard, exception_handler* exc) {
    py::object logger = CppToPythonLogger::get()->getLogger();
    if (!logger.is_none()) {
        py::gil_scoped_acquire acquire;
        py::object level = logger.attr("level");
        ::setLogLevel(guard->thread(), level.cast<int>(), exc);
     }
}

pypowsybl::JavaHandle loadNetworkFromBinaryBuffersPython(std::vector<py::buffer> byteBuffers, const std::map<std::string, std::string>& parameters,
                                                         const std::vector<std::string>& postProcessors, pypowsybl::JavaHandle* reportNode, bool allowVariantMultiThreadAccess) {
    std::vector<std::string> parameterNames;
    std::vector<std::string> parameterValues;
    parameterNames.reserve(parameters.size());
    parameterValues.reserve(parameters.size());
    for (std::pair<std::string, std::string> p : parameters) {
        parameterNames.push_back(p.first);
        parameterValues.push_back(p.second);
    }
    pypowsybl::ToCharPtrPtr parameterNamesPtr(parameterNames);
    pypowsybl::ToCharPtrPtr parameterValuesPtr(parameterValues);
    pypowsybl::ToCharPtrPtr postProcessorsPtr(postProcessors);

    char** dataPtrs = new char*[byteBuffers.size()];
    int* dataSizes = new int[byteBuffers.size()];
    for(int i=0; i < byteBuffers.size(); ++i) {
        py::buffer_info info = byteBuffers[i].request();
        dataPtrs[i] = static_cast<char*>(info.ptr);
        dataSizes[i] = info.size;
    }

    pypowsybl::JavaHandle networkHandle = pypowsybl::PowsyblCaller::get()->callJava<pypowsybl::JavaHandle>(::loadNetworkFromBinaryBuffers, dataPtrs, dataSizes, byteBuffers.size(),
                           parameterNamesPtr.get(), parameterNames.size(), parameterValuesPtr.get(), parameterValues.size(),
                           postProcessorsPtr.get(), postProcessors.size(), (reportNode == nullptr) ? nullptr : *reportNode,
                           allowVariantMultiThreadAccess);
    delete[] dataPtrs;
    delete[] dataSizes;
    return networkHandle;
}

py::bytes saveNetworkToBinaryBufferPython(const pypowsybl::JavaHandle& network, const std::string& format, const std::map<std::string, std::string>& parameters, pypowsybl::JavaHandle* reportNode) {
    std::vector<std::string> parameterNames;
    std::vector<std::string> parameterValues;
    parameterNames.reserve(parameters.size());
    parameterValues.reserve(parameters.size());
    for (std::pair<std::string, std::string> p : parameters) {
        parameterNames.push_back(p.first);
        parameterValues.push_back(p.second);
    }
    pypowsybl::ToCharPtrPtr parameterNamesPtr(parameterNames);
    pypowsybl::ToCharPtrPtr parameterValuesPtr(parameterValues);
    array* byteArray = pypowsybl::PowsyblCaller::get()->callJava<array*>(::saveNetworkToBinaryBuffer, network, (char*) format.data(), parameterNamesPtr.get(), parameterNames.size(),
                     parameterValuesPtr.get(), parameterValues.size(), reportNode == nullptr ? nullptr : *reportNode);
    py::gil_scoped_acquire acquire;
    py::bytes bytes((char*) byteArray->ptr, byteArray->length);
    pypowsybl::PowsyblCaller::get()->callJava<>(::freeBinaryBuffer, byteArray);
    return bytes;
}

void updateNetworkFromBinaryBuffersPython(const pypowsybl::JavaHandle& network, std::vector<py::buffer> byteBuffers,
    const std::map<std::string, std::string>& parameters, const std::vector<std::string>& postProcessors, pypowsybl::JavaHandle* reportNode) {
    std::vector<std::string> parameterNames;
    std::vector<std::string> parameterValues;
    parameterNames.reserve(parameters.size());
    parameterValues.reserve(parameters.size());
    for (std::pair<std::string, std::string> p : parameters) {
        parameterNames.push_back(p.first);
        parameterValues.push_back(p.second);
    }
    pypowsybl::ToCharPtrPtr parameterNamesPtr(parameterNames);
    pypowsybl::ToCharPtrPtr parameterValuesPtr(parameterValues);
    pypowsybl::ToCharPtrPtr postProcessorsPtr(postProcessors);

    char** dataPtrs = new char*[byteBuffers.size()];
    int* dataSizes = new int[byteBuffers.size()];
    for(int i=0; i < byteBuffers.size(); ++i) {
        py::buffer_info info = byteBuffers[i].request();
        dataPtrs[i] = static_cast<char*>(info.ptr);
        dataSizes[i] = info.size;
    }

    pypowsybl::PowsyblCaller::get()->callJava(::updateNetworkFromBinaryBuffers, network, dataPtrs, dataSizes, byteBuffers.size(), parameterNamesPtr.get(),
                                              parameterNames.size(), parameterValuesPtr.get(), parameterValues.size(), postProcessorsPtr.get(),
                                              postProcessors.size(), (reportNode == nullptr) ? nullptr : *reportNode);
}

pypowsybl::JavaHandle loadCracSourceWithParameters(const pypowsybl::JavaHandle& networkHandle, const py::buffer& crac, const std::string& filename, const py::buffer& parameters) {
    py::buffer_info cracInfo = crac.request();
    py::buffer_info parametersInfo = parameters.request();
    return pypowsybl::PowsyblCaller::get()->callJava<pypowsybl::JavaHandle>(::loadCracBufferedSourceWithParameters, networkHandle, static_cast<char*>(cracInfo.ptr), cracInfo.size, (char*) filename.data(), static_cast<char*>(parametersInfo.ptr), parametersInfo.size);
}

pypowsybl::JavaHandle loadGlskSource(const py::buffer& glsk) {
    py::buffer_info glskInfo = glsk.request();
    return pypowsybl::PowsyblCaller::get()->callJava<pypowsybl::JavaHandle>(::loadGlskBufferedSource, static_cast<char*>(glskInfo.ptr), glskInfo.size);
}

pypowsybl::JavaHandle loadResultSource(const pypowsybl::JavaHandle& cracHandle, const py::buffer& result) {
    py::buffer_info resultInfo = result.request();
    return pypowsybl::PowsyblCaller::get()->callJava<pypowsybl::JavaHandle>(::loadResultFromBufferedSource,
     cracHandle, static_cast<char*>(resultInfo.ptr), resultInfo.size);
}

pypowsybl::JavaHandle loadTimeCoupledConstraintsSource(const py::buffer& timeCoupledConstraintsBuffer) {
    py::buffer_info constraintsInfo = timeCoupledConstraintsBuffer.request();
    return pypowsybl::PowsyblCaller::get()->callJava<pypowsybl::JavaHandle>(::loadTimeCoupledConstraints, static_cast<char*>(constraintsInfo.ptr), constraintsInfo.size);
}

py::bytes saveRaoResultsToBinaryBuffer(const pypowsybl::JavaHandle& raoResult, const pypowsybl::JavaHandle& crac) {
    array* byteArray = pypowsybl::PowsyblCaller::get()->callJava<array*>(::serializeRaoResultsToBuffer, raoResult, crac);
    py::gil_scoped_acquire acquire;
    py::bytes bytes((char*) byteArray->ptr, byteArray->length);
    pypowsybl::PowsyblCaller::get()->callJava<>(::freeBinaryBuffer, byteArray);
    return bytes;
}

pypowsybl::RaoParameters* loadRaoParametersFromBuffer(const py::buffer& parameters) {
    py::buffer_info parametersInfo = parameters.request();
    rao_parameters* c_parameters = pypowsybl::PowsyblCaller::get()->callJava<rao_parameters*>(::loadRaoParameters, static_cast<char*>(parametersInfo.ptr), parametersInfo.size);
    return new pypowsybl::RaoParameters(c_parameters);
}

py::bytes saveRaoParametersToBinaryBuffer(const pypowsybl::RaoParameters& rao_parameters) {
    auto c_parameters = rao_parameters.to_c_struct();
    array* byteArray = pypowsybl::PowsyblCaller::get()->callJava<array*>(::serializeRaoParameters, c_parameters.get());
    py::gil_scoped_acquire acquire;
    py::bytes bytes((char*) byteArray->ptr, byteArray->length);
    pypowsybl::PowsyblCaller::get()->callJava<>(::freeBinaryBuffer, byteArray);
    return bytes;
}

