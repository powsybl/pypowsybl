/**
 * Copyright (c) 2026, Elia Group (https://www.eliagroup.eu)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.python.stateestimation;

import com.powsybl.commons.PowsyblException;
import com.powsybl.dataframe.impl.Series;
import com.powsybl.ieeecdf.converter.IeeeCdfNetworkFactory;
import com.powsybl.iidm.network.Line;
import com.powsybl.iidm.network.Network;
import com.powsybl.iidm.network.ThreeSides;
import com.powsybl.iidm.network.extensions.Measurement;
import com.powsybl.iidm.network.extensions.Measurements;
import com.powsybl.iidm.network.extensions.MeasurementsAdder;
import com.powsybl.loadflow.LoadFlow;
import com.powsybl.python.network.Dataframes;
import com.powsybl.stateestimation.ObservabilityResult;
import com.powsybl.stateestimation.ObservabilityResultImpl;
import com.powsybl.stateestimation.Quantity;
import com.powsybl.stateestimation.StateEstimation;
import com.powsybl.stateestimation.StateEstimationParameters;
import com.powsybl.stateestimation.StateEstimationProvider;
import com.powsybl.stateestimation.StateEstimationResult;
import org.junit.jupiter.api.Test;

import java.util.Arrays;
import java.util.List;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

/**
 * @author Šime Pavlić {@literal <sime.pavlic at kickstage.com>}
 */
class StateEstimationTest {

    /** The IEEE 14 bus network after a load flow, with the active power, the reactive power and the voltage measured at side one of every line. */
    private static Network createMeasuredNetwork() {
        Network network = IeeeCdfNetworkFactory.create14();
        LoadFlow.find("OpenLoadFlow").run(network);
        for (Line line : network.getLines()) {
            line.newExtension(MeasurementsAdder.class).add();
            Measurements<Line> measurements = line.getExtension(Measurements.class);
            addMeasurement(measurements, line.getId() + "_P1", Measurement.Type.ACTIVE_POWER, line.getTerminal1().getP(), 1.0);
            addMeasurement(measurements, line.getId() + "_Q1", Measurement.Type.REACTIVE_POWER, line.getTerminal1().getQ(), 1.0);
            addMeasurement(measurements, line.getId() + "_V1", Measurement.Type.VOLTAGE, line.getTerminal1().getBusView().getBus().getV(), 0.1);
        }
        return network;
    }

    private static void addMeasurement(Measurements<Line> measurements, String id, Measurement.Type type, double value, double standardDeviation) {
        measurements.newMeasurement()
                .setId(id)
                .setType(type)
                .setSide(ThreeSides.ONE)
                .setValue(value)
                .setStandardDeviation(standardDeviation)
                .setValid(true)
                .add();
    }

    @Test
    void testProvider() {
        assertEquals("OpenStateEstimation", StateEstimationCUtils.getStateEstimationProvider("").getName());
        assertEquals("OpenStateEstimation", StateEstimationCUtils.getStateEstimationProvider("OpenStateEstimation").getName());
        PowsyblException e = assertThrows(PowsyblException.class, () -> StateEstimationCUtils.getStateEstimationProvider("unknown"));
        assertEquals("No state estimation provider for name 'unknown'", e.getMessage());
    }

    @Test
    void testStateEstimationResults() {
        Network network = createMeasuredNetwork();
        StateEstimationProvider provider = StateEstimationCUtils.getStateEstimationProvider("");
        StateEstimationResult result = new StateEstimation.Runner(provider).estimate(network, new StateEstimationParameters());
        assertEquals(StateEstimationResult.Status.FULLY_ESTIMATED, result.getStatus());

        List<Series> componentResults = Dataframes.createSeries(StateEstimationDataframes.componentResultsMapper(), result);
        assertThat(componentResults)
                .extracting(Series::getName)
                .containsExactly("num", "status", "status_text", "iteration_count", "reference_bus_ids", "objective_function_value");
        assertThat(componentResults.get(0).getInts()).containsExactly(0);
        assertThat(componentResults.get(1).getStrings()).containsExactly("ESTIMATED");
        assertThat(componentResults.get(4).getStrings()).containsExactly("VL1_0");

        List<Series> busResults = Dataframes.createSeries(StateEstimationDataframes.busResultsMapper(), result);
        assertThat(busResults)
                .extracting(Series::getName)
                .containsExactly("bus_id", "voltage_level_id", "v_mag", "v_angle", "p", "q");
        assertThat(busResults.get(0).getStrings()).hasSize(14).contains("VL1_0");

        List<Series> measurementResults = Dataframes.createSeries(StateEstimationDataframes.measurementResultsMapper(), result);
        assertThat(measurementResults)
                .extracting(Series::getName)
                .containsExactly("measurement_id", "measured_value", "estimated_value", "residual", "normalized_residual", "residual_above_threshold");
        assertThat(measurementResults.get(0).getStrings()).hasSize(3 * network.getLineCount()).contains("L1-2-1_P1");
        assertThat(Arrays.stream(measurementResults.get(3).getDoubles()).map(Math::abs).max().orElseThrow()).isLessThan(1e-3);

        List<Series> quantityAccuracies = Dataframes.createSeries(StateEstimationDataframes.quantityAccuraciesMapper(), result);
        assertThat(quantityAccuracies)
                .extracting(Series::getName)
                .containsExactly("element_id", "quantity", "side", "standard_deviation");
        assertThat(quantityAccuracies.get(0).getStrings()).contains("VL1_0");
    }

    @Test
    void testObservabilityResults() {
        Network network = createMeasuredNetwork();
        StateEstimationProvider provider = StateEstimationCUtils.getStateEstimationProvider("");
        ObservabilityResult result = new StateEstimation.Runner(provider).analyseObservability(network);
        assertEquals(ObservabilityResult.Status.COMPLETED, result.getStatus());

        List<Series> islands = Dataframes.createSeries(StateEstimationDataframes.islandsMapper(), result);
        assertThat(islands)
                .extracting(Series::getName)
                .containsExactly("bus_id", "island_num", "status");
        assertThat(islands.get(0).getStrings()).hasSize(14).contains("VL1_0", "VL14_0");
        assertThat(islands.get(2).getStrings()).containsOnly("OBSERVABLE");

        List<Series> elements = Dataframes.createSeries(StateEstimationDataframes.elementsMapper(), result);
        assertThat(elements)
                .extracting(Series::getName)
                .containsExactly("element_id", "observable");
        assertThat(elements.get(0).getStrings()).contains("L1-2-1");

        List<Series> redundancies = Dataframes.createSeries(StateEstimationDataframes.redundanciesMapper(), result);
        assertThat(redundancies)
                .extracting(Series::getName)
                .containsExactly("element_id", "quantity", "side", "redundancy");
        assertThat(redundancies.get(3).getStrings()).containsAnyOf("REDUNDANT", "CRITICAL").doesNotContainNull();
    }

    @Test
    void testBorderIslandAndUnknownRedundancy() {
        ObservabilityResult result = new ObservabilityResultImpl(ObservabilityResult.Status.COMPLETED, "",
                List.of(new ObservabilityResultImpl.ObservableIslandImpl(1, ObservabilityResult.IslandStatus.BORDER, Set.of("VL1_0"))),
                List.of(new ObservabilityResultImpl.ElementObservabilityImpl("L1-2-1", true, List.of(
                        new ObservabilityResultImpl.QuantityRedundancyImpl(Quantity.ACTIVE_POWER, ThreeSides.ONE, null),
                        new ObservabilityResultImpl.QuantityRedundancyImpl(Quantity.VOLTAGE, null, false)))));

        List<Series> islands = Dataframes.createSeries(StateEstimationDataframes.islandsMapper(), result);
        assertThat(islands.get(2).getStrings()).containsExactly("BORDER");

        List<Series> redundancies = Dataframes.createSeries(StateEstimationDataframes.redundanciesMapper(), result);
        assertThat(redundancies.get(2).getStrings()).containsExactly("ONE", "");
        assertThat(redundancies.get(3).getStrings()).containsExactly("UNKNOWN", "CRITICAL");
    }
}
