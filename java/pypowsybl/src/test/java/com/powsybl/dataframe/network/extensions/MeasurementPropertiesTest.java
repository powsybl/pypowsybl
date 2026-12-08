/**
 * Copyright (c) 2026, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.dataframe.network.extensions;

import com.powsybl.commons.PowsyblException;
import com.powsybl.dataframe.DataframeFilter;
import com.powsybl.dataframe.impl.DefaultDataframeHandler;
import com.powsybl.dataframe.impl.Series;
import com.powsybl.dataframe.network.NetworkDataframeContext;
import com.powsybl.dataframe.network.NetworkDataframes;
import com.powsybl.dataframe.update.DefaultUpdatingDataframe;
import com.powsybl.dataframe.update.TestDoubleSeries;
import com.powsybl.dataframe.update.TestStringSeries;
import com.powsybl.iidm.network.Load;
import com.powsybl.iidm.network.Network;
import com.powsybl.iidm.network.TwoWindingsTransformer;
import com.powsybl.iidm.network.extensions.DiscreteMeasurement;
import com.powsybl.iidm.network.extensions.DiscreteMeasurements;
import com.powsybl.iidm.network.extensions.Measurement;
import com.powsybl.iidm.network.extensions.Measurements;
import com.powsybl.iidm.network.test.EurostagTutorialExample1Factory;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * @author Pascal Ehlert
 */
class MeasurementPropertiesTest {

    private static String[] propertiesColumn(String extension, Network network) {
        List<Series> series = new ArrayList<>();
        NetworkDataframes.getExtensionDataframeMapper(extension, null)
                .createDataframe(network, new DefaultDataframeHandler(series::add), new DataframeFilter(), NetworkDataframeContext.DEFAULT);
        return series.stream().filter(s -> s.getName().equals("properties")).findFirst().orElseThrow().getStrings();
    }

    @Test
    void measurementProperties() {
        Network network = EurostagTutorialExample1Factory.create();
        var dataframe = new DefaultUpdatingDataframe(2);
        dataframe.addSeries("element_id", true, new TestStringSeries("LOAD", "LOAD"));
        dataframe.addSeries("id", false, new TestStringSeries("p", "q"));
        dataframe.addSeries("type", false, new TestStringSeries("ACTIVE_POWER", "REACTIVE_POWER"));
        dataframe.addSeries("value", false, new TestDoubleSeries(600.0, 200.0));
        dataframe.addSeries("properties", false, new TestStringSeries("{\"source\": \"scada\", \"factor\": \"0.5\"}", ""));
        new MeasurementsDataframeAdder().addElements(network, dataframe);

        Measurements<Load> measurements = network.getLoad("LOAD").getExtension(Measurements.class);
        Measurement p = measurements.getMeasurement("p");
        assertEquals(Set.of("source", "factor"), p.getPropertyNames());
        assertEquals("scada", p.getProperty("source"));
        assertEquals("0.5", p.getProperty("factor"));
        assertTrue(measurements.getMeasurement("q").getPropertyNames().isEmpty());

        assertArrayEquals(new String[] {"{\"factor\":\"0.5\",\"source\":\"scada\"}", ""}, propertiesColumn(Measurements.NAME, network));
    }

    @Test
    void discreteMeasurementProperties() {
        Network network = EurostagTutorialExample1Factory.create();
        var dataframe = new DefaultUpdatingDataframe(1);
        dataframe.addSeries("element_id", true, new TestStringSeries("NHV2_NLOAD"));
        dataframe.addSeries("id", false, new TestStringSeries("tap"));
        dataframe.addSeries("type", false, new TestStringSeries("TAP_POSITION"));
        dataframe.addSeries("tap_changer", false, new TestStringSeries("RATIO_TAP_CHANGER"));
        dataframe.addSeries("value_type", false, new TestStringSeries("INT"));
        dataframe.addSeries("value", false, new TestStringSeries("1"));
        dataframe.addSeries("properties", false, new TestStringSeries("{\"source\": \"scada\"}"));
        new DiscreteMeasurementsDataframeAdder().addElements(network, dataframe);

        DiscreteMeasurements<TwoWindingsTransformer> measurements = network.getTwoWindingsTransformer("NHV2_NLOAD").getExtension(DiscreteMeasurements.class);
        DiscreteMeasurement tap = measurements.getDiscreteMeasurement("tap");
        assertEquals("scada", tap.getProperty("source"));

        assertArrayEquals(new String[] {"{\"source\":\"scada\"}"}, propertiesColumn(DiscreteMeasurements.NAME, network));
    }

    @Test
    void propertiesMustBeAJsonObjectOfStrings() {
        assertTrue(MeasurementProperties.parse("").isEmpty());
        assertTrue(MeasurementProperties.parse("{}").isEmpty());
        assertThrows(PowsyblException.class, () -> MeasurementProperties.parse("source=scada"));
        assertThrows(PowsyblException.class, () -> MeasurementProperties.parse("[\"scada\"]"));
        assertThrows(PowsyblException.class, () -> MeasurementProperties.parse("{\"factor\": 0.5}"));
    }
}
