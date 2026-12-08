/**
 * Copyright (c) 2026, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.dataframe.network.extensions;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.powsybl.commons.PowsyblException;

import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.function.UnaryOperator;

/**
 * The properties of a measurement as the {@code properties} column of the measurement dataframes holds them:
 * a JSON object of strings, for instance <code>{"source": "scada"}</code>, and an empty string for none.
 *
 * @author Pascal Ehlert
 */
final class MeasurementProperties {

    static final String PROPERTIES = "properties";

    private static final ObjectMapper MAPPER = new ObjectMapper();

    private MeasurementProperties() {
    }

    /**
     * @param names the property names of a measurement
     * @param value gives the value of a name
     * @return the JSON object with the names in alphabetical order, an empty string without properties
     */
    static String toJson(Set<String> names, UnaryOperator<String> value) {
        if (names.isEmpty()) {
            return "";
        }
        ObjectNode json = MAPPER.createObjectNode();
        for (String name : new TreeSet<>(names)) {
            json.put(name, value.apply(name));
        }
        return json.toString();
    }

    /**
     * @param json a JSON object whose values are strings
     * @return the properties by name
     */
    static Map<String, String> parse(String json) {
        Map<String, String> properties = new TreeMap<>();
        if (json == null || json.isBlank()) {
            return properties;
        }
        JsonNode node;
        try {
            node = MAPPER.readTree(json);
        } catch (JsonProcessingException e) {
            throw new PowsyblException("Measurement properties are not valid JSON: " + json, e);
        }
        if (!node.isObject()) {
            throw new PowsyblException("Measurement properties must be a JSON object: " + json);
        }
        for (Map.Entry<String, JsonNode> property : node.properties()) {
            if (!property.getValue().isTextual()) {
                throw new PowsyblException("Measurement property '" + property.getKey() + "' must be a string: " + json);
            }
            properties.put(property.getKey(), property.getValue().textValue());
        }
        return properties;
    }
}
