/**
 * Copyright (c) 2026, Elia Group (https://www.eliagroup.eu)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.python.stateestimation;

import com.powsybl.commons.PowsyblException;
import com.powsybl.commons.extensions.Extension;
import com.powsybl.python.commons.CTypeUtil;
import com.powsybl.python.commons.PyPowsyblApiHeader.StateEstimationParametersPointer;
import com.powsybl.python.commons.PyPowsyblConfiguration;
import com.powsybl.stateestimation.StateEstimationParameters;
import com.powsybl.stateestimation.StateEstimationProvider;

import java.util.Map;

/**
 * @author Šime Pavlić {@literal <sime.pavlic at kickstage.com>}
 */
public final class StateEstimationCUtils {

    private StateEstimationCUtils() {
    }

    /** Finds a provider by its name. An empty name selects the default provider. */
    public static StateEstimationProvider getStateEstimationProvider(String name) {
        String actualName = name.isEmpty() ? PyPowsyblConfiguration.getDefaultStateEstimationProvider() : name;
        return StateEstimationProvider.findAll().stream()
                .filter(provider -> provider.getName().equals(actualName))
                .findFirst()
                .orElseThrow(() -> new PowsyblException("No state estimation provider for name '" + actualName + "'"));
    }

    public static StateEstimationParameters createStateEstimationParameters() {
        return PyPowsyblConfiguration.isReadConfig() ? StateEstimationParameters.load() : new StateEstimationParameters();
    }

    public static StateEstimationParameters createStateEstimationParameters(StateEstimationParametersPointer parametersPointer,
                                                                            StateEstimationProvider provider) {
        StateEstimationParameters parameters = createStateEstimationParameters()
                .setVoltageInitMode(StateEstimationParameters.VoltageInitMode.values()[parametersPointer.getVoltageInitMode()])
                .setZeroInjectionMode(StateEstimationParameters.ZeroInjectionMode.values()[parametersPointer.getZeroInjectionMode()])
                .setBusInjectionPolicy(StateEstimationParameters.BusInjectionPolicy.values()[parametersPointer.getBusInjectionPolicy()])
                .setDuplicateMeasurementPolicy(StateEstimationParameters.DuplicateMeasurementPolicy.values()[parametersPointer.getDuplicateMeasurementPolicy()])
                .setUnobservablePolicy(StateEstimationParameters.UnobservablePolicy.values()[parametersPointer.getUnobservablePolicy()])
                .setComponentMode(StateEstimationParameters.ComponentMode.values()[parametersPointer.getComponentMode()])
                .setRelativeStandardDeviationFloor(parametersPointer.getRelativeStandardDeviationFloor())
                .setResidualThreshold(parametersPointer.getResidualThreshold())
                .setWriteResultsToNetwork(parametersPointer.isWriteResultsToNetwork());
        Map<String, String> specificParametersProperties = CTypeUtil.toStringMap(
                parametersPointer.getProviderParameters().getProviderParametersKeys(),
                parametersPointer.getProviderParameters().getProviderParametersKeysCount(),
                parametersPointer.getProviderParameters().getProviderParametersValues(),
                parametersPointer.getProviderParameters().getProviderParametersValuesCount());
        provider.loadSpecificParameters(specificParametersProperties).ifPresent(extension -> {
            // the parameters that are read from the configuration can already contain the extension of the provider
            Extension<StateEstimationParameters> configured = parameters.getExtension(extension.getClass());
            if (configured != null) {
                provider.updateSpecificParameters(configured, specificParametersProperties);
            } else {
                parameters.addExtension((Class) extension.getClass(), extension);
            }
        });
        return parameters;
    }
}
