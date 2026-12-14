/**
 * Copyright (c) 2024, RTE (http://www.rte-france.com/)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.dataframe.dynamic.adders;

import com.powsybl.commons.PowsyblException;
import com.powsybl.commons.report.ReportNode;
import com.powsybl.dataframe.dynamic.PersistentStringSeries;
import com.powsybl.dataframe.update.StringSeries;
import com.powsybl.dataframe.update.UpdatingDataframe;
import com.powsybl.dynamicsimulation.DynamicModel;
import com.powsybl.dynawo.builders.ModelBuilder;
import com.powsybl.iidm.network.Network;

import java.util.function.BiFunction;

import static com.powsybl.dataframe.dynamic.adders.DynamicModelDataframeConstants.*;

/**
 * @author Laurent Issertial {@literal <laurent.issertial at rte-france.com>}
 */
public abstract class AbstractDynamicModelSeries<T extends ModelBuilder<DynamicModel>> implements DynamicModelSeries {

    protected final StringSeries parameterSetIds;
    protected final StringSeries modelsNames;

    protected AbstractDynamicModelSeries(UpdatingDataframe dataframe) {
        this.parameterSetIds = PersistentStringSeries.copyOf(dataframe, PARAMETER_SET_ID);
        this.modelsNames = PersistentStringSeries.copyOf(dataframe, MODEL_NAME, true);
    }

    @Override
    public BiFunction<Network, ReportNode, DynamicModel> getModelSupplier(int row) {
        String modelName = modelsNames.get(row);
        if (modelName.isEmpty()) {
            throw new PowsyblException(String.format("Model name row in %s is missing.", row));
        }
        return (network, reportNode) -> {
            T builder = createBuilder(network, modelName, reportNode);
            if (builder == null) {
                return null;
            }
            applyOnBuilder(row, builder);
            return builder.build();
        };
    }

    protected abstract void applyOnBuilder(int row, T builder);

    protected abstract T createBuilder(Network network, String modelName, ReportNode reportNode);
}
