/**
 * Copyright (c) 2024, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.dataframe.dynamic.adders;

import com.powsybl.commons.PowsyblException;
import com.powsybl.dataframe.update.DefaultUpdatingDataframe;
import com.powsybl.dataframe.update.TestStringSeries;
import com.powsybl.dataframe.update.UpdatingDataframe;
import com.powsybl.dynawo.models.AbstractPureDynamicBlackBoxModel;
import com.powsybl.dynawo.models.TransformerSide;
import com.powsybl.dynawo.models.automationsystems.TapChangerBlockingAutomationSystem;
import com.powsybl.iidm.network.Network;
import com.powsybl.iidm.network.PhaseTapChanger;
import com.powsybl.iidm.network.TwoSides;
import com.powsybl.iidm.network.test.EurostagTutorialExample1Factory;
import com.powsybl.iidm.network.test.HvdcTestNetwork;
import com.powsybl.iidm.network.test.ShuntTestCaseFactory;
import com.powsybl.iidm.network.test.SvcTestCaseFactory;
import com.powsybl.python.dynamic.PythonDynamicModelsSupplier;
import org.assertj.core.api.InstanceOfAssertFactories;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;

import java.util.List;
import java.util.function.Consumer;
import java.util.stream.Stream;

import static com.powsybl.dataframe.dynamic.adders.DynamicModelDataframeConstants.*;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * @author Laurent Issertial {@literal <laurent.issertial at rte-france.com>}
 */
class DynamicModelsAdderTest {

    private DefaultUpdatingDataframe dataframe;
    private PythonDynamicModelsSupplier dynamicModelsSupplier;

    @BeforeEach
    void setup() {
        dataframe = new DefaultUpdatingDataframe(1);
        dynamicModelsSupplier = new PythonDynamicModelsSupplier();
    }

    @ParameterizedTest(name = "{0}")
    @MethodSource("equipmentDataProvider")
    void testEquipmentsAdder(String category, Network network, String staticId, String expectedModelName) {
        dataframe.addSeries(STATIC_ID, true, new TestStringSeries(staticId));
        dataframe.addSeries(PARAMETER_SET_ID, false, new TestStringSeries("eq_par"));
        dataframe.addSeries(MODEL_NAME, false, new TestStringSeries(expectedModelName));
        DynamicMappingHandler.addElements(category, dynamicModelsSupplier, List.of(dataframe));

        assertThat(dynamicModelsSupplier.get(network)).satisfiesExactly(
                model1 -> assertThat(model1).hasFieldOrPropertyWithValue("dynamicModelId", staticId)
                        .hasFieldOrPropertyWithValue("lib", expectedModelName));
    }

    @ParameterizedTest(name = "{0}")
    @MethodSource("automationSystemProvider")
    void testAutomationSystemAdders(String category, Consumer<DefaultUpdatingDataframe> updateDataframe) {
        String expectedModelName = DynamicMappingHandler.getSupportedModels(category).stream().findFirst().orElse("");
        Network network = EurostagTutorialExample1Factory.createWithLFResults();
        network.getTwoWindingsTransformer("NGEN_NHV1")
                .newPhaseTapChanger()
                .setTapPosition(0)
                .setLowTapPosition(0)
                .setRegulating(true)
                .setRegulationMode(PhaseTapChanger.RegulationMode.CURRENT_LIMITER)
                .setRegulationTerminal(network.getTwoWindingsTransformer("NGEN_NHV1").getTerminal2())
                .setRegulationValue(1.0)
                .setTargetDeadband(0)
                .beginStep()
                .setR(1.0)
                .setX(2.0)
                .setG(3.0)
                .setB(4.0)
                .setAlpha(5.0)
                .setRho(6.0)
                .endStep()
                .add();
        String dynamicModelId = "BBM_automation_system";
        setupDataFrame(dataframe, dynamicModelId, expectedModelName);
        updateDataframe.accept(dataframe);
        DynamicMappingHandler.addElements(category, dynamicModelsSupplier, List.of(dataframe));

        assertThat(dynamicModelsSupplier.get(network)).satisfiesExactly(
                model1 -> assertThat(model1).hasFieldOrPropertyWithValue("dynamicModelId", dynamicModelId)
                        .isInstanceOf(AbstractPureDynamicBlackBoxModel.class));
    }

    @Test
    void testTapChangerBlockingAdder() {
        String expectedModelName = DynamicMappingHandler.getSupportedModels("TapChangerBlocking").stream().findFirst().orElse("");
        Network network = EurostagTutorialExample1Factory.createWithLFResults();
        String dynamicModelId = "BBM_TCB";
        // Setup Tcb df
        setupDataFrame(dataframe, dynamicModelId, expectedModelName);
        // Setup Tfo df
        DefaultUpdatingDataframe tfoDataFrame = new DefaultUpdatingDataframe(2);
        tfoDataFrame.addSeries(DYNAMIC_MODEL_ID, true, new TestStringSeries(dynamicModelId, dynamicModelId));
        tfoDataFrame.addSeries(TRANSFORMER_ID, false, new TestStringSeries("NGEN_NHV1", "NHV2_NLOAD"));
        // Setup measurement points df
        DefaultUpdatingDataframe m1DataFrame = new DefaultUpdatingDataframe(2);
        m1DataFrame.addSeries(DYNAMIC_MODEL_ID, true, new TestStringSeries(dynamicModelId, dynamicModelId));
        m1DataFrame.addSeries(MEASUREMENT_POINT_ID, false, new TestStringSeries("BBS_NGEN", "NGEN"));
        DefaultUpdatingDataframe m2DataFrame = new DefaultUpdatingDataframe(2);
        m2DataFrame.addSeries(DYNAMIC_MODEL_ID, true, new TestStringSeries(dynamicModelId, dynamicModelId));
        m2DataFrame.addSeries(MEASUREMENT_POINT_ID, false, new TestStringSeries("OLD_NLOAD_ID", "NLOAD"));
        DynamicMappingHandler.addElements("TapChangerBlocking", dynamicModelsSupplier, List.of(dataframe, tfoDataFrame, m1DataFrame, m2DataFrame));

        assertThat(dynamicModelsSupplier.get(network)).satisfiesExactly(
                model1 -> assertThat(model1).hasFieldOrPropertyWithValue("dynamicModelId", dynamicModelId)
                        .isInstanceOf(TapChangerBlockingAutomationSystem.class)
                        .extracting("uMeasurements")
                        .asInstanceOf(InstanceOfAssertFactories.LIST)
                        .containsExactly(network.getBusBreakerView().getBus("NGEN"), network.getBusBreakerView().getBus("NLOAD")));
    }

    @Test
    void testIncompleteDataFrame() {
        Network network = EurostagTutorialExample1Factory.create();
        DefaultUpdatingDataframe missingStaticDF = new DefaultUpdatingDataframe(1);
        missingStaticDF.addSeries(MODEL_NAME, false, new TestStringSeries("model"));
        DynamicMappingHandler.addElements("Load", dynamicModelsSupplier, List.of(missingStaticDF));
        assertThat(dynamicModelsSupplier.get(network)).isEmpty();
    }

    @Test
    void testMissingModelNameDataFrame() {
        DefaultUpdatingDataframe missingStaticDF = new DefaultUpdatingDataframe(1);
        missingStaticDF.addSeries(PARAMETER_SET_ID, false, new TestStringSeries("eq_par"));
        List<UpdatingDataframe> dataframes = List.of(missingStaticDF);
        assertThatThrownBy(() -> DynamicMappingHandler.addElements("Load", dynamicModelsSupplier, dataframes))
                .isInstanceOf(PowsyblException.class)
                .hasMessage("Required column model_name is missing.");
    }

    @Test
    void testWrongModelName() {
        Network network = EurostagTutorialExample1Factory.create();
        DefaultUpdatingDataframe wrongModelNameDF = new DefaultUpdatingDataframe(1);
        wrongModelNameDF.addSeries(STATIC_ID, false, new TestStringSeries("LOAD"));
        wrongModelNameDF.addSeries(PARAMETER_SET_ID, false, new TestStringSeries("eq_par"));
        wrongModelNameDF.addSeries(MODEL_NAME, false, new TestStringSeries("wrongModelName"));
        DynamicMappingHandler.addElements("Load", dynamicModelsSupplier, List.of(wrongModelNameDF));
        assertThat(dynamicModelsSupplier.get(network)).isEmpty();
    }

    @Test
    void testUnknownCategory() {
        String category = "WRONG_CATEGORY";
        assertTrue(DynamicMappingHandler.getSupportedModels(category).isEmpty());
        assertTrue(DynamicMappingHandler.getSupportedModelsInformation(category).isEmpty());

        assertThatThrownBy(() -> DynamicMappingHandler.getMetadata(category))
                .isInstanceOf(PowsyblException.class)
                .hasMessage("No category named WRONG_CATEGORY");
        List<UpdatingDataframe> dataframes = List.of();
        assertThatThrownBy(() -> DynamicMappingHandler.addElements(category, null, dataframes))
                .isInstanceOf(PowsyblException.class)
                .hasMessage("No category named WRONG_CATEGORY");
    }

    private static Stream<Arguments> equipmentDataProvider() {
        return Stream.of(
                Arguments.of("Load", EurostagTutorialExample1Factory.create(), "LOAD", "LoadAlphaBeta"),
                Arguments.of("LoadOneTransformer", EurostagTutorialExample1Factory.create(), "LOAD", "LoadOneTransformer"),
                Arguments.of("LoadOneTransformerTapChanger", EurostagTutorialExample1Factory.create(), "LOAD", "LoadOneTransformerTapChanger"),
                Arguments.of("LoadTwoTransformers", EurostagTutorialExample1Factory.create(), "LOAD", "LoadTwoTransformers"),
                Arguments.of("LoadTwoTransformersTapChangers", EurostagTutorialExample1Factory.create(), "LOAD", "LoadTwoTransformersTapChangers"),
                Arguments.of("SimplifiedGenerator", EurostagTutorialExample1Factory.create(), "GEN", "GeneratorAlphaBeta"),
                Arguments.of("SynchronizedGenerator", EurostagTutorialExample1Factory.create(), "GEN", "GeneratorPQ"),
                Arguments.of("SynchronousGenerator", EurostagTutorialExample1Factory.create(), "GEN", "GeneratorSynchronousFourWindings"),
                Arguments.of("Wecc", EurostagTutorialExample1Factory.create(), "GEN", "WTG4AWeccCurrentSource"),
                Arguments.of("IecGenerator", EurostagTutorialExample1Factory.create(), "GEN", "IECWT4BCurrentSource2015"),
                Arguments.of("GridFormingConverter", EurostagTutorialExample1Factory.create(), "GEN", "GridFormingConverterDroopControl"),
                Arguments.of("SignalNGenerator", EurostagTutorialExample1Factory.create(), "GEN", "GeneratorPVSignalN"),
                Arguments.of("Transformer", EurostagTutorialExample1Factory.create(), "NGEN_NHV1", "TransformerFixedRatio"),
                Arguments.of("StaticVarCompensator", SvcTestCaseFactory.create(), "SVC2", "StaticVarCompensator"),
                Arguments.of("Line", EurostagTutorialExample1Factory.create(), "NHV1_NHV2_1", "Line"),
                Arguments.of("Bus", EurostagTutorialExample1Factory.create(), "NHV1", "Bus"),
                Arguments.of("InfiniteBus", EurostagTutorialExample1Factory.create(), "NHV1", "InfiniteBus"),
                Arguments.of("HvdcP", HvdcTestNetwork.createVsc(), "L", "HvdcPV"),
                Arguments.of("HvdcVsc", HvdcTestNetwork.createVsc(), "L", "HvdcVsc"),
                Arguments.of("InertialGrid", EurostagTutorialExample1Factory.create(), "GEN", "InertialGrid"),
                Arguments.of("Shunt", ShuntTestCaseFactory.create(), "SHUNT", "ShuntB")
                );
    }

    private static Stream<Arguments> automationSystemProvider() {
        return Stream.of(
                Arguments.of("OverloadManagementSystem",
                        (Consumer<DefaultUpdatingDataframe>) df -> {
                            String lineId = "NGEN_NHV1";
                            df.addSeries(CONTROLLED_BRANCH, false, new TestStringSeries(lineId));
                            df.addSeries(I_MEASUREMENT, false, new TestStringSeries(lineId));
                            df.addSeries(I_MEASUREMENT_SIDE, false, new TestStringSeries(TwoSides.ONE.toString()));
                        }),
                Arguments.of("TwoLevelOverloadManagementSystem",
                        (Consumer<DefaultUpdatingDataframe>) df -> {
                            String lineId = "NGEN_NHV1";
                            df.addSeries(CONTROLLED_BRANCH, false, new TestStringSeries(lineId));
                            df.addSeries(I_MEASUREMENT_1, false, new TestStringSeries("NHV1_NHV2_1"));
                            df.addSeries(I_MEASUREMENT_1_SIDE, false, new TestStringSeries(TwoSides.ONE.toString()));
                            df.addSeries(I_MEASUREMENT_2, false, new TestStringSeries("NHV1_NHV2_2"));
                            df.addSeries(I_MEASUREMENT_2_SIDE, false, new TestStringSeries(TwoSides.ONE.toString()));
                        }),
                Arguments.of("PhaseShifterI",
                        (Consumer<DefaultUpdatingDataframe>) df -> df.addSeries(DynamicModelDataframeConstants.TRANSFORMER, false, new TestStringSeries("NGEN_NHV1"))),
                Arguments.of("PhaseShifterP",
                        (Consumer<DefaultUpdatingDataframe>) df -> df.addSeries(DynamicModelDataframeConstants.TRANSFORMER, false, new TestStringSeries("NGEN_NHV1"))),
                Arguments.of("PhaseShifterBlockingI",
                        (Consumer<DefaultUpdatingDataframe>) df -> df.addSeries(PHASE_SHIFTER_ID, false, new TestStringSeries("PSI"))),
                Arguments.of("TapChanger",
                        (Consumer<DefaultUpdatingDataframe>) df -> {
                            df.addSeries(STATIC_ID, false, new TestStringSeries("LOAD"));
                            df.addSeries(SIDE, false, new TestStringSeries(TransformerSide.LOW_VOLTAGE.toString()));
                        }),
                Arguments.of("TapChanger",
                        (Consumer<DefaultUpdatingDataframe>) df -> df.addSeries(STATIC_ID, false, new TestStringSeries("LOAD"))),
                Arguments.of("UnderVoltageAutomationSystem",
                        (Consumer<DefaultUpdatingDataframe>) df -> df.addSeries(GENERATOR, false, new TestStringSeries("GEN")))
        );
    }

    private static void setupDataFrame(DefaultUpdatingDataframe dataframe, String dynamicModelId, String modelName) {
        dataframe.addSeries(DYNAMIC_MODEL_ID, true, new TestStringSeries(dynamicModelId));
        dataframe.addSeries(PARAMETER_SET_ID, false, new TestStringSeries("as_par"));
        dataframe.addSeries(MODEL_NAME, false, new TestStringSeries(modelName));
    }
}
