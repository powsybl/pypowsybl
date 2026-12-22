/**
 * Copyright (c) 2026, Elia Group (https://www.eliagroup.eu)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.python.stateestimation;

import com.powsybl.dataframe.DataframeMapper;
import com.powsybl.dataframe.DataframeMapperBuilder;
import com.powsybl.stateestimation.ObservabilityResult;
import com.powsybl.stateestimation.ObservabilityResult.ElementObservability;
import com.powsybl.stateestimation.ObservabilityResult.ObservableIsland;
import com.powsybl.stateestimation.ObservabilityResult.QuantityRedundancy;
import com.powsybl.stateestimation.StateEstimationResult;
import com.powsybl.stateestimation.StateEstimationResult.BusResult;
import com.powsybl.stateestimation.StateEstimationResult.ComponentResult;
import com.powsybl.stateestimation.StateEstimationResult.MeasurementResult;
import com.powsybl.stateestimation.StateEstimationResult.QuantityAccuracy;

import java.util.ArrayList;
import java.util.List;

/**
 * The dataframes of the results of a state estimation and of an observability analysis.
 *
 * @author Šime Pavlić {@literal <sime.pavlic at kickstage.com>}
 */
public final class StateEstimationDataframes {

    private static final DataframeMapper<StateEstimationResult, Void> COMPONENT_RESULTS_MAPPER = createComponentResultsMapper();
    private static final DataframeMapper<StateEstimationResult, Void> BUS_RESULTS_MAPPER = createBusResultsMapper();
    private static final DataframeMapper<StateEstimationResult, Void> MEASUREMENT_RESULTS_MAPPER = createMeasurementResultsMapper();
    private static final DataframeMapper<StateEstimationResult, Void> QUANTITY_ACCURACIES_MAPPER = createQuantityAccuraciesMapper();
    private static final DataframeMapper<ObservabilityResult, Void> ISLANDS_MAPPER = createIslandsMapper();
    private static final DataframeMapper<ObservabilityResult, Void> ELEMENTS_MAPPER = createElementsMapper();
    private static final DataframeMapper<ObservabilityResult, Void> REDUNDANCIES_MAPPER = createRedundanciesMapper();

    private StateEstimationDataframes() {
    }

    /** {@code ComponentResult} has no component number, so {@code num} is its position in the list of component results. */
    record NumberedComponentResult(int num, ComponentResult result) {
    }

    record BusIsland(String busId, ObservableIsland island) {
    }

    record ElementRedundancy(String elementId, QuantityRedundancy redundancy) {
    }

    public static DataframeMapper<StateEstimationResult, Void> componentResultsMapper() {
        return COMPONENT_RESULTS_MAPPER;
    }

    public static DataframeMapper<StateEstimationResult, Void> busResultsMapper() {
        return BUS_RESULTS_MAPPER;
    }

    public static DataframeMapper<StateEstimationResult, Void> measurementResultsMapper() {
        return MEASUREMENT_RESULTS_MAPPER;
    }

    public static DataframeMapper<StateEstimationResult, Void> quantityAccuraciesMapper() {
        return QUANTITY_ACCURACIES_MAPPER;
    }

    public static DataframeMapper<ObservabilityResult, Void> islandsMapper() {
        return ISLANDS_MAPPER;
    }

    public static DataframeMapper<ObservabilityResult, Void> elementsMapper() {
        return ELEMENTS_MAPPER;
    }

    public static DataframeMapper<ObservabilityResult, Void> redundanciesMapper() {
        return REDUNDANCIES_MAPPER;
    }

    private static List<NumberedComponentResult> getComponentResults(StateEstimationResult result) {
        List<NumberedComponentResult> rows = new ArrayList<>();
        for (ComponentResult componentResult : result.getComponentResults()) {
            rows.add(new NumberedComponentResult(rows.size(), componentResult));
        }
        return rows;
    }

    private static DataframeMapper<StateEstimationResult, Void> createComponentResultsMapper() {
        return new DataframeMapperBuilder<StateEstimationResult, NumberedComponentResult, Void>()
                .itemsProvider(StateEstimationDataframes::getComponentResults)
                .intsIndex("num", NumberedComponentResult::num)
                .strings("status", row -> row.result().getStatus().name())
                .strings("status_text", row -> row.result().getStatusText())
                .ints("iteration_count", row -> row.result().getIterationCount())
                .strings("reference_bus_ids", row -> String.join(",", row.result().getReferenceBusIds()))
                .doubles("objective_function_value", row -> row.result().getObjectiveFunctionValue())
                .build();
    }

    private static DataframeMapper<StateEstimationResult, Void> createBusResultsMapper() {
        return new DataframeMapperBuilder<StateEstimationResult, BusResult, Void>()
                .itemsProvider(StateEstimationResult::getBusResults)
                .stringsIndex("bus_id", BusResult::getBusId)
                .strings("voltage_level_id", BusResult::getVoltageLevelId)
                .doubles("v_mag", BusResult::getV)
                .doubles("v_angle", BusResult::getAngle)
                .doubles("p", BusResult::getP)
                .doubles("q", BusResult::getQ)
                .build();
    }

    private static DataframeMapper<StateEstimationResult, Void> createMeasurementResultsMapper() {
        return new DataframeMapperBuilder<StateEstimationResult, MeasurementResult, Void>()
                .itemsProvider(StateEstimationResult::getMeasurementResults)
                .stringsIndex("measurement_id", MeasurementResult::getMeasurementId)
                .doubles("measured_value", MeasurementResult::getMeasuredValue)
                .doubles("estimated_value", MeasurementResult::getEstimatedValue)
                .doubles("residual", MeasurementResult::getResidual)
                .doubles("normalized_residual", MeasurementResult::getNormalizedResidual)
                .booleans("residual_above_threshold", MeasurementResult::isResidualAboveThreshold)
                .build();
    }

    private static DataframeMapper<StateEstimationResult, Void> createQuantityAccuraciesMapper() {
        return new DataframeMapperBuilder<StateEstimationResult, QuantityAccuracy, Void>()
                .itemsProvider(StateEstimationResult::getQuantityAccuracies)
                .stringsIndex("element_id", QuantityAccuracy::getElementId)
                .stringsIndex("quantity", accuracy -> accuracy.getQuantity().name())
                .stringsIndex("side", accuracy -> accuracy.getSide().map(Enum::name).orElse(""))
                .doubles("standard_deviation", QuantityAccuracy::getStandardDeviation)
                .build();
    }

    private static List<BusIsland> getBusIslands(ObservabilityResult result) {
        List<BusIsland> rows = new ArrayList<>();
        for (ObservableIsland island : result.getObservableIslands()) {
            island.getBusIds().stream().sorted().forEach(busId -> rows.add(new BusIsland(busId, island)));
        }
        return rows;
    }

    private static DataframeMapper<ObservabilityResult, Void> createIslandsMapper() {
        return new DataframeMapperBuilder<ObservabilityResult, BusIsland, Void>()
                .itemsProvider(StateEstimationDataframes::getBusIslands)
                .stringsIndex("bus_id", BusIsland::busId)
                .ints("island_num", row -> row.island().getIslandNumber())
                .strings("status", row -> row.island().getStatus().name())
                .build();
    }

    private static DataframeMapper<ObservabilityResult, Void> createElementsMapper() {
        return new DataframeMapperBuilder<ObservabilityResult, ElementObservability, Void>()
                .itemsProvider(ObservabilityResult::getElementObservabilities)
                .stringsIndex("element_id", ElementObservability::getElementId)
                .booleans("observable", ElementObservability::isObservable)
                .build();
    }

    private static List<ElementRedundancy> getElementRedundancies(ObservabilityResult result) {
        List<ElementRedundancy> rows = new ArrayList<>();
        for (ElementObservability element : result.getElementObservabilities()) {
            element.getRedundancies().forEach(redundancy -> rows.add(new ElementRedundancy(element.getElementId(), redundancy)));
        }
        return rows;
    }

    private static DataframeMapper<ObservabilityResult, Void> createRedundanciesMapper() {
        return new DataframeMapperBuilder<ObservabilityResult, ElementRedundancy, Void>()
                .itemsProvider(StateEstimationDataframes::getElementRedundancies)
                .stringsIndex("element_id", ElementRedundancy::elementId)
                .stringsIndex("quantity", row -> row.redundancy().getQuantity().name())
                .stringsIndex("side", row -> row.redundancy().getSide().map(Enum::name).orElse(""))
                .strings("redundancy", row -> getRedundancyName(row.redundancy()))
                .build();
    }

    /** {@code REDUNDANT} or {@code CRITICAL}, or {@code UNKNOWN} when the analysis did not compute the redundancy. */
    private static String getRedundancyName(QuantityRedundancy redundancy) {
        return redundancy.isRedundant().map(redundant -> redundant ? "REDUNDANT" : "CRITICAL").orElse("UNKNOWN");
    }
}
