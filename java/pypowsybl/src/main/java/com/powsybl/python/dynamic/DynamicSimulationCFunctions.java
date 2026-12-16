/**
 * Copyright (c) 2020-2023, RTE (http://www.rte-france.com)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.python.dynamic;

import static com.powsybl.python.commons.CTypeUtil.toStringList;
import static com.powsybl.python.commons.Util.*;
import static com.powsybl.python.dynamic.DynamicSimulationParametersCUtils.*;
import static com.powsybl.python.network.NetworkCFunctions.createDataframe;

import java.io.IOException;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Supplier;
import java.util.stream.Collectors;

import com.powsybl.commons.parameters.Parameter;
import com.powsybl.commons.report.ReportNode;
import com.powsybl.dataframe.SeriesMetadata;
import com.powsybl.dataframe.dynamic.DynamicSimulationDataframeMappersUtils;
import com.powsybl.dataframe.dynamic.TimeSeriesConverter;
import com.powsybl.python.commons.PyPowsyblApiHeader;
import com.powsybl.python.network.Dataframes;
import com.powsybl.python.report.ReportCUtils;
import org.graalvm.nativeimage.IsolateThread;
import org.graalvm.nativeimage.ObjectHandle;
import org.graalvm.nativeimage.ObjectHandles;
import org.graalvm.nativeimage.UnmanagedMemory;
import org.graalvm.nativeimage.c.CContext;
import org.graalvm.nativeimage.c.function.CEntryPoint;
import org.graalvm.nativeimage.c.struct.SizeOf;
import org.graalvm.nativeimage.c.type.CCharPointer;
import org.graalvm.nativeimage.c.type.CCharPointerPointer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import com.powsybl.dataframe.dynamic.adders.DynamicMappingHandler;
import com.powsybl.dataframe.dynamic.adders.EventMappingHandler;
import com.powsybl.dataframe.update.UpdatingDataframe;
import com.powsybl.dynamicsimulation.OutputVariablesSupplier;
import com.powsybl.dynamicsimulation.DynamicSimulationParameters;
import com.powsybl.dynamicsimulation.DynamicSimulationResult;
import com.powsybl.dynamicsimulation.EventModelsSupplier;
import com.powsybl.iidm.network.Network;
import com.powsybl.python.commons.CTypeUtil;
import com.powsybl.python.commons.Directives;
import com.powsybl.python.commons.PyPowsyblApiHeader.ArrayPointer;
import com.powsybl.python.commons.PyPowsyblApiHeader.DataframeMetadataPointer;
import com.powsybl.python.commons.PyPowsyblApiHeader.DataframePointer;
import com.powsybl.python.commons.PyPowsyblApiHeader.SeriesPointer;
import com.powsybl.python.commons.Util;

import static com.powsybl.python.commons.PyPowsyblApiHeader.*;

/**
 * @author Nicolas Pierre {@literal <nicolas.pierre@artelys.com>}
 */
@CContext(Directives.class)
public final class DynamicSimulationCFunctions {

    private DynamicSimulationCFunctions() {
    }

    private static Logger logger() {
        return LoggerFactory.getLogger(DynamicSimulationCFunctions.class);
    }

    @CEntryPoint(name = "createDynamicSimulationContext")
    public static ObjectHandle createDynamicSimulationContext(IsolateThread thread,
            ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, () -> ObjectHandles.getGlobal().create(new DynamicSimulationContext()));
    }

    @CEntryPoint(name = "createDynamicModelMapping")
    public static ObjectHandle createDynamicModelMapping(IsolateThread thread,
            ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, () -> ObjectHandles.getGlobal().create(new PythonDynamicModelsSupplier()));
    }

    @CEntryPoint(name = "addDynamicModelsFromFile")
    public static void addDynamicModelsFromFile(IsolateThread thread, ObjectHandle dynamicMappingHandle,
            CCharPointer dynamicModelsFile, ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                PythonDynamicModelsSupplier dynamicModelsSupplier = ObjectHandles.getGlobal().get(dynamicMappingHandle);
                dynamicModelsSupplier.addDynamicModelsFromFile(Paths.get(CTypeUtil.toString(dynamicModelsFile)));
            }
        });
    }

    @CEntryPoint(name = "createTimeseriesMapping")
    public static ObjectHandle createTimeseriesMapping(IsolateThread thread,
            ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, () -> ObjectHandles.getGlobal().create(new PythonOutputVariablesSupplier()));
    }

    @CEntryPoint(name = "createEventMapping")
    public static ObjectHandle createEventMapping(IsolateThread thread,
            ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, () -> ObjectHandles.getGlobal().create(new PythonEventModelsSupplier()));
    }

    @CEntryPoint(name = "createDynamicSimulationParameters")
    public static DynamicSimulationParametersPointer createDynamicSimulationParameters(IsolateThread thread, ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, () -> {
            DynamicSimulationParametersPointer paramsPtr = UnmanagedMemory.calloc(SizeOf.get(DynamicSimulationParametersPointer.class));
            copyToCDynamicSimulationParameters(paramsPtr);
            return paramsPtr;
        });
    }

    @CEntryPoint(name = "freeDynamicSimulationParameters")
    public static void freeDynamicSimulationParameters(IsolateThread thread, DynamicSimulationParametersPointer parametersPtr,
                                              ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                freeProviderParameters(parametersPtr.getProviderParameters());
                UnmanagedMemory.free(parametersPtr);
            }
        });
    }

    @CEntryPoint(name = "runDynamicSimulation")
    public static ObjectHandle runDynamicSimulation(IsolateThread thread,
                                                    ObjectHandle dynamicContextHandle,
                                                    ObjectHandle networkHandle,
                                                    ObjectHandle dynamicMappingHandle,
                                                    ObjectHandle eventModelsSupplierHandle,
                                                    ObjectHandle outputVariablesSupplierHandle,
                                                    DynamicSimulationParametersPointer parametersPtr,
                                                    ObjectHandle reportNodeHandle,
                                                    ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<ObjectHandle>() {
            @Override
            public ObjectHandle get() throws IOException {
                DynamicSimulationContext dynamicContext = ObjectHandles.getGlobal().get(dynamicContextHandle);
                Network network = ObjectHandles.getGlobal().get(networkHandle);
                PythonDynamicModelsSupplier dynamicMapping = ObjectHandles.getGlobal().get(dynamicMappingHandle);
                EventModelsSupplier eventModelsSupplier = ObjectHandles.getGlobal().get(eventModelsSupplierHandle);
                if (eventModelsSupplier == null) {
                    eventModelsSupplier = EventModelsSupplier.empty();
                }
                OutputVariablesSupplier outputVariablesSupplier = ObjectHandles.getGlobal().get(outputVariablesSupplierHandle);
                if (outputVariablesSupplier == null) {
                    outputVariablesSupplier = OutputVariablesSupplier.empty();
                }
                ReportNode reportNode = ReportCUtils.getReportNode(reportNodeHandle);
                if (reportNode == null) {
                    reportNode = ReportNode.NO_OP;
                }
                DynamicSimulationParameters dynamicSimulationParameters =
                        DynamicSimulationParametersCUtils.createDynamicSimulationParameters(parametersPtr);
                DynamicSimulationResult result = dynamicContext.run(network,
                        dynamicMapping,
                        eventModelsSupplier,
                        outputVariablesSupplier,
                        dynamicSimulationParameters,
                        reportNode);
                logger().info("Dynamic simulation ran successfully in java");
                return ObjectHandles.getGlobal().create(result);
            }
        });
    }

    @CEntryPoint(name = "addDynamicMappings")
    public static void addDynamicMappings(IsolateThread thread, ObjectHandle dynamicMappingHandle,
                                          CCharPointer categoryNamePtr,
                                          DataframeArrayPointer mappingDataframePtr,
                                          ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                String categoryName = CTypeUtil.toString(categoryNamePtr);
                PythonDynamicModelsSupplier dynamicMapping = ObjectHandles.getGlobal().get(dynamicMappingHandle);
                List<UpdatingDataframe> mappingDataframes = new ArrayList<>();
                for (int i = 0; i < mappingDataframePtr.getDataframesCount(); i++) {
                    mappingDataframes.add(createDataframe(mappingDataframePtr.getDataframes().addressOf(i)));
                }
                DynamicMappingHandler.addElements(categoryName, dynamicMapping, mappingDataframes);
            }
        });
    }

    @CEntryPoint(name = "getDynamicMappingsMetaData")
    public static DataframesMetadataPointer getDynamicMappingsMetaData(IsolateThread thread,
                                                                       CCharPointer categoryNamePtr,
                                                                       ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public DataframesMetadataPointer get() {
                String categoryName = CTypeUtil.toString(categoryNamePtr);
                List<List<SeriesMetadata>> metadata = DynamicMappingHandler.getMetadata(categoryName);
                DataframeMetadataPointer dataframeMetadataArray = UnmanagedMemory.calloc(metadata.size() * SizeOf.get(DataframeMetadataPointer.class));
                int i = 0;
                for (List<SeriesMetadata> dataframeMetadata : metadata) {
                    CTypeUtil.createSeriesMetadata(dataframeMetadata, dataframeMetadataArray.addressOf(i));
                    i++;
                }
                DataframesMetadataPointer res = UnmanagedMemory.calloc(SizeOf.get(DataframesMetadataPointer.class));
                res.setDataframesMetadata(dataframeMetadataArray);
                res.setDataframesCount(metadata.size());
                return res;
            }
        });
    }

    @CEntryPoint(name = "getCategories")
    public static ArrayPointer<CCharPointerPointer> getCategories(IsolateThread thread,
                                                                       ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, () ->
                Util.createCharPtrArray(List.copyOf(DynamicMappingHandler.getCategories())));
    }

    @CEntryPoint(name = "getCategoriesInformation")
    public static ArrayPointer<PyPowsyblApiHeader.SeriesPointer> getCategoriesInformation(IsolateThread thread,
                                                                                          ExceptionHandlerPointer exceptionHandlerPtr) {
        return Dataframes.createCDataframe(DynamicSimulationDataframeMappersUtils.categoriesDataFrameMapper(),
                DynamicMappingHandler.getDynamicMappingAdders());
    }

    @CEntryPoint(name = "getSupportedModels")
    public static ArrayPointer<CCharPointerPointer> getSupportedModels(IsolateThread thread,
                                                                       CCharPointer categoryNamePtr,
                                                                       ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<ArrayPointer<CCharPointerPointer>>() {
            @Override
            public ArrayPointer<CCharPointerPointer> get() throws IOException {
                String categoryName = CTypeUtil.toString(categoryNamePtr);
                return Util.createCharPtrArray(List.copyOf(
                        categoryName.isEmpty() ? DynamicMappingHandler.getAllSupportedModels()
                        : DynamicMappingHandler.getSupportedModels(categoryName)
                ));
            }
        });
    }

    @CEntryPoint(name = "getSupportedModelsInformation")
    public static ArrayPointer<PyPowsyblApiHeader.SeriesPointer> getSupportedModelsInformation(IsolateThread thread,
                                                                                               CCharPointer categoryNamePtr,
                                                                                               ExceptionHandlerPointer exceptionHandlerPtr) {
        String categoryName = CTypeUtil.toString(categoryNamePtr);
        return categoryName.isEmpty()
                ? Dataframes.createCDataframe(DynamicSimulationDataframeMappersUtils.allSupportedModelsDataFrameMapper(),
                    DynamicMappingHandler.getDynamicMappingAdders())
                : Dataframes.createCDataframe(DynamicSimulationDataframeMappersUtils.supportedModelsDataFrameMapper(),
                    DynamicMappingHandler.getSupportedModelsInformation(categoryName));
    }

    @CEntryPoint(name = "addEventMappings")
    public static void addEventMappings(IsolateThread thread, ObjectHandle eventMappingHandle,
                                        CCharPointer eventNamePtr,
                                        DataframePointer mappingDataframePtr,
                                        ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                PythonEventModelsSupplier eventMapping = ObjectHandles.getGlobal().get(eventMappingHandle);
                String eventName = CTypeUtil.toString(eventNamePtr);
                UpdatingDataframe mappingDataframe = createDataframe(mappingDataframePtr);
                EventMappingHandler.addElements(eventName, eventMapping, mappingDataframe);
            }
        });
    }

    @CEntryPoint(name = "getEventMappingsMetaData")
    public static DataframeMetadataPointer getEventMappingsMetaData(IsolateThread thread,
                                                                    CCharPointer eventNamePtr,
                                                                    ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public DataframeMetadataPointer get() {
                String eventName = CTypeUtil.toString(eventNamePtr);
                return CTypeUtil.createSeriesMetadata(EventMappingHandler.getMetadata(eventName));
            }
        });
    }

    @CEntryPoint(name = "getEventsInformation")
    public static ArrayPointer<PyPowsyblApiHeader.SeriesPointer> getEventsInformation(IsolateThread thread,
                                                                                      ExceptionHandlerPointer exceptionHandlerPtr) {
        return Dataframes.createCDataframe(DynamicSimulationDataframeMappersUtils.eventInformationDataFrameMapper(),
                EventMappingHandler.getEventMappingAdders());
    }

    @CEntryPoint(name = "addOutputVariables")
    public static void addOutputVariables(IsolateThread thread,
                                          ObjectHandle outputVariablesHandle,
                                          CCharPointer dynamicIdPtr,
                                          CCharPointerPointer variablesPtrPtr,
                                          int variableCount,
                                          OutputVariableType variableType,
                                          ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                String dynamicId = CTypeUtil.toString(dynamicIdPtr);
                List<String> variables = toStringList(variablesPtrPtr, variableCount);
                PythonOutputVariablesSupplier outputVariablesSupplier = ObjectHandles.getGlobal().get(outputVariablesHandle);
                outputVariablesSupplier.addOutputVariables(dynamicId, variables, convert(variableType));
            }
        });
    }

    @CEntryPoint(name = "getDynamicSimulationResultsStatus")
    public static DynamicSimulationStatus getDynamicSimulationResultsStatus(IsolateThread thread,
             ObjectHandle resultsHandle,
             ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new Supplier<DynamicSimulationStatus>() {
            @Override
            public DynamicSimulationStatus get() {
                DynamicSimulationResult simulationResult = ObjectHandles.getGlobal().get(resultsHandle);
                return convert(simulationResult.getStatus());
            }
        });
    }

    @CEntryPoint(name = "getDynamicSimulationResultsStatusText")
    public static CCharPointer getDynamicSimulationResultsStatusText(IsolateThread thread,
                                                                 ObjectHandle resultsHandle,
                                                                 ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<CCharPointer>() {
            @Override
            public CCharPointer get() throws IOException {
                DynamicSimulationResult simulationResult = ObjectHandles.getGlobal().get(resultsHandle);
                return CTypeUtil.toCharPtr(simulationResult.getStatusText());
            }
        });
    }

    @CEntryPoint(name = "getDynamicCurves")
    public static ArrayPointer<SeriesPointer> getDynamicCurves(IsolateThread thread,
                                                               ObjectHandle resultHandle,
                                                               ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<ArrayPointer<SeriesPointer>>() {
            @Override
            public ArrayPointer<SeriesPointer> get() throws IOException {
                DynamicSimulationResult result = ObjectHandles.getGlobal().get(resultHandle);
                return TimeSeriesConverter.createCDataframe(result.getCurves().values().stream().toList());
            }
        });
    }

    @CEntryPoint(name = "getFinalStateValues")
    public static ArrayPointer<SeriesPointer> getFinalStateValues(IsolateThread thread, ObjectHandle resultHandle,
                                                                 ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<ArrayPointer<SeriesPointer>>() {
            @Override
            public ArrayPointer<SeriesPointer> get() throws IOException {
                DynamicSimulationResult result = ObjectHandles.getGlobal().get(resultHandle);
                return Dataframes.createCDataframe(DynamicSimulationDataframeMappersUtils.fsvDataFrameMapper(), result.getFinalStateValues());
            }
        });
    }

    @CEntryPoint(name = "getTimeline")
    public static ArrayPointer<SeriesPointer> getTimeline(IsolateThread thread,
                                                          ObjectHandle resultsHandle,
                                                          ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<ArrayPointer<SeriesPointer>>() {
            @Override
            public ArrayPointer<SeriesPointer> get() throws IOException {
                DynamicSimulationResult simulationResult = ObjectHandles.getGlobal().get(resultsHandle);
                return Dataframes.createCDataframe(DynamicSimulationDataframeMappersUtils.timelineEventDataFrameMapper(), simulationResult.getTimeLine());
            }
        });
    }

    @CEntryPoint(name = "getDynamicSimulationProviderParametersNames")
    public static PyPowsyblApiHeader.ArrayPointer<CCharPointerPointer> getDynamicSimulationProviderParametersNames(IsolateThread thread,
                                                                                                                   ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, () -> Util.createCharPtrArray(getSpecificParametersInfo().stream()
                .map(Parameter::getName)
                .collect(Collectors.toList())));
    }

    @CEntryPoint(name = "createDynamicSimulationProviderParametersSeriesArray")
    static PyPowsyblApiHeader.ArrayPointer<PyPowsyblApiHeader.SeriesPointer> createDynamicSimulationProviderParametersSeriesArray(IsolateThread thread,
                                                                                                                                  ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, () ->
                Dataframes.createCDataframe(SPECIFIC_PARAMETERS_MAPPER, getSpecificParametersInfo()));
    }
}
