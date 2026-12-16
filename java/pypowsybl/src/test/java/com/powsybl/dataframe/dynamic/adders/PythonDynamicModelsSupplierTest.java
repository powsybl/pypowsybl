/**
 * Copyright (c) 2026, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.dataframe.dynamic.adders;

import com.powsybl.commons.report.PowsyblCoreReportResourceBundle;
import com.powsybl.commons.report.ReportNode;
import com.powsybl.commons.test.TestUtil;
import com.powsybl.dataframe.update.DefaultUpdatingDataframe;
import com.powsybl.dataframe.update.TestStringSeries;
import com.powsybl.dynamicsimulation.DynamicModel;
import com.powsybl.dynamicsimulation.DynamicSimulationParameters;
import com.powsybl.dynawo.DynawoSimulationContext;
import com.powsybl.dynawo.DynawoSimulationParameters;
import com.powsybl.dynawo.commons.PowsyblDynawoReportResourceBundle;
import com.powsybl.dynawo.models.BlackBoxModel;
import com.powsybl.dynawo.models.generators.BaseGeneratorBuilder;
import com.powsybl.dynawo.models.loads.BaseLoadBuilder;
import com.powsybl.iidm.network.Network;
import com.powsybl.iidm.network.test.EurostagTutorialExample1Factory;
import com.powsybl.python.dynamic.PythonDynamicModelsSupplier;
import com.powsybl.util.PyPowsyblReportResourceBundle;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.io.StringWriter;
import java.net.URISyntaxException;
import java.nio.file.Path;
import java.util.List;
import java.util.Locale;
import java.util.Objects;

import static com.powsybl.dataframe.dynamic.adders.DynamicModelDataframeConstants.MODEL_NAME;
import static com.powsybl.dataframe.dynamic.adders.DynamicModelDataframeConstants.PARAMETER_SET_ID;
import static com.powsybl.dataframe.dynamic.adders.DynamicModelDataframeConstants.STATIC_ID;
import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertEquals;

class PythonDynamicModelsSupplierTest {

    @Test
    void addModelsFromJson() throws URISyntaxException, IOException {

        Network network = EurostagTutorialExample1Factory.createWithMoreGenerators();
        PythonDynamicModelsSupplier supplier = new PythonDynamicModelsSupplier();
        ReportNode reportNode = createReportNode();

        // setup models from json
        Path dynamicModelsFile = Path.of(Objects.requireNonNull(getClass().getResource("/suppliers/dynamicModels.json")).toURI());
        supplier.addDynamicModelsFromFile(dynamicModelsFile);

        // setup models from dataframes
        DefaultUpdatingDataframe dataframe = new DefaultUpdatingDataframe(1);
        dataframe.addSeries(STATIC_ID, true, new TestStringSeries("GEN"));
        dataframe.addSeries(PARAMETER_SET_ID, false, new TestStringSeries("GAB"));
        dataframe.addSeries(MODEL_NAME, false, new TestStringSeries("GeneratorAlphaBeta"));
        DynamicMappingHandler.addElements("SimplifiedGenerator", supplier, List.of(dataframe));

        DynamicModel load = BaseLoadBuilder.of(network, "LoadAlphaBeta")
                .staticId("LOAD")
                .parameterSetId("LAB")
                .build();
        DynamicModel gen = BaseGeneratorBuilder.of(network, "GeneratorPVFixed")
                .staticId("GEN")
                .parameterSetId("GPV")
                .build();
        DynamicModel gen2 = BaseGeneratorBuilder.of(network, "GeneratorPVFixed")
                .staticId("GEN2")
                .parameterSetId("GPV")
                .build();
        DynamicModel genDf = BaseGeneratorBuilder.of(network, "GeneratorAlphaBeta")
                .staticId("GEN")
                .parameterSetId("GAB")
                .build();

        List<DynamicModel> models = supplier.get(network, reportNode);
        assertThat(models).hasSize(4).satisfiesExactly(
                gdf -> assertThat(gdf).usingRecursiveComparison().isEqualTo(genDf),
                l -> assertThat(l).usingRecursiveComparison().isEqualTo(load),
                g -> assertThat(g).usingRecursiveComparison().isEqualTo(gen),
                g1 -> assertThat(g1).usingRecursiveComparison().isEqualTo(gen2));

        DynawoSimulationContext context = new DynawoSimulationContext
                .Builder(network, models.stream().map(BlackBoxModel.class::cast).toList())
                .dynamicSimulationParameters(new DynamicSimulationParameters())
                .dynawoParameters(new DynawoSimulationParameters())
                .reportNode(reportNode)
                .build();
        // priority to dataframe models on duplicate id
        assertThat(context.getBlackBoxDynamicModels()).hasSize(3).satisfiesExactly(
                gdf -> assertThat(gdf).usingRecursiveComparison().isEqualTo(genDf),
                l -> assertThat(l).usingRecursiveComparison().isEqualTo(load),
                g1 -> assertThat(g1).usingRecursiveComparison().isEqualTo(gen2));
        assertReport("""
                + pythonTest
                   + PyPowsybl Dynamic Models Supplier
                      Model GeneratorAlphaBeta GEN instantiation OK
                      + Dynawo Dynamic Models Supplier
                         Model LoadAlphaBeta LOAD instantiation OK
                         Model GeneratorPVFixed GEN instantiation OK
                         Model GeneratorPVFixed GEN2 instantiation OK
                   + Dynawo models processing
                      Duplicate dynamic id found: GEN, model GeneratorPVFixed will be skipped
                """, reportNode);
    }

    private ReportNode createReportNode() {
        return ReportNode.newRootReportNode()
                .withStrictMode(false)
                .withLocale(Locale.US)
                .withResourceBundles(PowsyblCoreReportResourceBundle.BASE_NAME,
                        PowsyblDynawoReportResourceBundle.BASE_NAME,
                        PyPowsyblReportResourceBundle.BASE_NAME)
                .withMessageTemplate("pythonTest")
                .build();
    }

    private void assertReport(String expectedReport, ReportNode reportNode) throws IOException {
        StringWriter sw = new StringWriter();
        reportNode.print(sw);
        assertEquals(expectedReport, TestUtil.normalizeLineSeparator(sw.toString()));
    }
}
