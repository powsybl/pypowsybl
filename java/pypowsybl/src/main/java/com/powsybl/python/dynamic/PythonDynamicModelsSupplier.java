/**
 * Copyright (c) 2020-2023, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.python.dynamic;

import com.powsybl.commons.report.ReportNode;
import com.powsybl.dynamicsimulation.DynamicModel;
import com.powsybl.dynamicsimulation.DynamicModelsSupplier;
import com.powsybl.dynawo.suppliers.dynamicmodels.DynawoModelsSupplier;
import com.powsybl.iidm.network.Network;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.function.BiFunction;
import java.util.stream.Collectors;

/**
 * @author Nicolas Pierre {@literal <nicolas.pierre@artelys.com>}
 * @author Laurent Issertial {@literal <laurent.issertial at rte-france.com>}
 */
public class PythonDynamicModelsSupplier implements DynamicModelsSupplier {

    private final List<BiFunction<Network, ReportNode, DynamicModel>> dynamicModelList = new ArrayList<>();
    private Path dynamicModelsFile;

    public void addDynamicModelsFromFile(Path dynamicModelsFile) {
        this.dynamicModelsFile = dynamicModelsFile;
    }

    @Override
    public String getName() {
        return getClass().getSimpleName();
    }

    @Override
    public List<DynamicModel> get(Network network, ReportNode reportNode) {
        ReportNode supplierReportNode = SupplierReport.createDynawoModelsSupplierReportNode(reportNode);
        List<DynamicModel> models = dynamicModelList.stream()
                .map(f -> f.apply(network, supplierReportNode))
                .filter(Objects::nonNull)
                .collect(Collectors.toCollection(ArrayList::new));
        if (dynamicModelsFile != null) {
            models.addAll(DynawoModelsSupplier.load(dynamicModelsFile).get(network, supplierReportNode));
        }
        return models;
    }

    public void addModel(BiFunction<Network, ReportNode, DynamicModel> modelFunction) {
        dynamicModelList.add(modelFunction);
    }
}
