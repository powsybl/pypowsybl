/**
 * Copyright (c) 2026, Elia Group (https://www.eliagroup.eu)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.python.stateestimation;

import com.powsybl.commons.parameters.Parameter;
import com.powsybl.iidm.network.Network;
import com.powsybl.python.commons.CTypeUtil;
import com.powsybl.python.commons.CommonObjects;
import com.powsybl.python.commons.Directives;
import com.powsybl.python.commons.PyPowsyblApiHeader;
import com.powsybl.python.commons.PyPowsyblApiHeader.ArrayPointer;
import com.powsybl.python.commons.PyPowsyblApiHeader.SeriesPointer;
import com.powsybl.python.commons.PyPowsyblApiHeader.StateEstimationParametersPointer;
import com.powsybl.python.commons.PyPowsyblConfiguration;
import com.powsybl.python.commons.Util.PointerProvider;
import com.powsybl.python.network.Dataframes;
import com.powsybl.python.report.ReportCUtils;
import com.powsybl.stateestimation.ObservabilityResult;
import com.powsybl.stateestimation.StateEstimation;
import com.powsybl.stateestimation.StateEstimationParameters;
import com.powsybl.stateestimation.StateEstimationProvider;
import com.powsybl.stateestimation.StateEstimationResult;
import com.powsybl.stateestimation.StateEstimationRunParameters;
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

import static com.powsybl.python.commons.Util.createCharPtrArray;
import static com.powsybl.python.commons.Util.doCatch;
import static com.powsybl.python.commons.Util.freeProviderParameters;

/**
 * C functions related to state estimation.
 *
 * @author Šime Pavlić {@literal <sime.pavlic at kickstage.com>}
 */
@SuppressWarnings({"java:S1602", "java:S1604", "Convert2Lambda"})
@CContext(Directives.class)
public final class StateEstimationCFunctions {

    private StateEstimationCFunctions() {
    }

    private static Logger logger() {
        return LoggerFactory.getLogger(StateEstimationCFunctions.class);
    }

    @CEntryPoint(name = "getStateEstimationProviderNames")
    public static ArrayPointer<CCharPointerPointer> getStateEstimationProviderNames(IsolateThread thread, PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ArrayPointer<CCharPointerPointer> get() {
                return createCharPtrArray(StateEstimationProvider.findAll().stream().map(StateEstimationProvider::getName).toList());
            }
        });
    }

    @CEntryPoint(name = "setDefaultStateEstimationProvider")
    public static void setDefaultStateEstimationProvider(IsolateThread thread, CCharPointer provider, PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                PyPowsyblConfiguration.setDefaultStateEstimationProvider(CTypeUtil.toString(provider));
            }
        });
    }

    @CEntryPoint(name = "getDefaultStateEstimationProvider")
    public static CCharPointer getDefaultStateEstimationProvider(IsolateThread thread, PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public CCharPointer get() {
                return CTypeUtil.toCharPtr(PyPowsyblConfiguration.getDefaultStateEstimationProvider());
            }
        });
    }

    @CEntryPoint(name = "getStateEstimationProviderParametersNames")
    public static ArrayPointer<CCharPointerPointer> getProviderParametersNames(IsolateThread thread, CCharPointer provider, PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ArrayPointer<CCharPointerPointer> get() {
                return createCharPtrArray(StateEstimationCUtils.getStateEstimationProvider(CTypeUtil.toString(provider))
                        .getSpecificParameters().stream().map(Parameter::getName).toList());
            }
        });
    }

    @CEntryPoint(name = "createStateEstimationParameters")
    public static StateEstimationParametersPointer createStateEstimationParameters(IsolateThread thread, PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public StateEstimationParametersPointer get() {
                return convertToStateEstimationParametersPointer(StateEstimationCUtils.createStateEstimationParameters());
            }
        });
    }

    @CEntryPoint(name = "freeStateEstimationParameters")
    public static void freeStateEstimationParameters(IsolateThread thread, StateEstimationParametersPointer parameters,
                                                     PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                freeProviderParameters(parameters.getProviderParameters());
                UnmanagedMemory.free(parameters);
            }
        });
    }

    private static StateEstimationParametersPointer convertToStateEstimationParametersPointer(StateEstimationParameters parameters) {
        StateEstimationParametersPointer parametersPointer = UnmanagedMemory.calloc(SizeOf.get(StateEstimationParametersPointer.class));
        parametersPointer.setVoltageInitMode(parameters.getVoltageInitMode().ordinal());
        parametersPointer.setZeroInjectionMode(parameters.getZeroInjectionMode().ordinal());
        parametersPointer.setBusInjectionPolicy(parameters.getBusInjectionPolicy().ordinal());
        parametersPointer.setDuplicateMeasurementPolicy(parameters.getDuplicateMeasurementPolicy().ordinal());
        parametersPointer.setUnobservablePolicy(parameters.getUnobservablePolicy().ordinal());
        parametersPointer.setComponentMode(parameters.getComponentMode().ordinal());
        parametersPointer.setRelativeStandardDeviationFloor(parameters.getRelativeStandardDeviationFloor());
        parametersPointer.setResidualThreshold(parameters.getResidualThreshold());
        parametersPointer.setWriteResultsToNetwork(parameters.isWriteResultsToNetwork());
        parametersPointer.getProviderParameters().setProviderParametersValuesCount(0);
        parametersPointer.getProviderParameters().setProviderParametersKeysCount(0);
        return parametersPointer;
    }

    private static StateEstimationRunParameters createRunParameters(StateEstimationParametersPointer parametersPointer,
                                                                    StateEstimationProvider provider, ObjectHandle reportNodeHandle) {
        return new StateEstimationRunParameters()
                .setParameters(StateEstimationCUtils.createStateEstimationParameters(parametersPointer, provider))
                .setComputationManager(CommonObjects.getComputationManager())
                .setReportNode(ReportCUtils.getReportNode(reportNodeHandle));
    }

    @CEntryPoint(name = "runStateEstimation")
    public static ObjectHandle runStateEstimation(IsolateThread thread, ObjectHandle networkHandle,
                                                  StateEstimationParametersPointer parametersPointer,
                                                  CCharPointer providerName, ObjectHandle reportNodeHandle,
                                                  PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ObjectHandle get() {
                Network network = ObjectHandles.getGlobal().get(networkHandle);
                StateEstimationProvider provider = StateEstimationCUtils.getStateEstimationProvider(CTypeUtil.toString(providerName));
                logger().info("State estimation provider used is : {}", provider.getName());
                StateEstimationResult result = new StateEstimation.Runner(provider).estimate(network,
                        network.getVariantManager().getWorkingVariantId(),
                        createRunParameters(parametersPointer, provider, reportNodeHandle));
                return ObjectHandles.getGlobal().create(result);
            }
        });
    }

    @CEntryPoint(name = "getStateEstimationResultStatus")
    public static CCharPointer getStateEstimationResultStatus(IsolateThread thread, ObjectHandle resultHandle,
                                                              PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public CCharPointer get() {
                StateEstimationResult result = ObjectHandles.getGlobal().get(resultHandle);
                return CTypeUtil.toCharPtr(result.getStatus().name());
            }
        });
    }

    @CEntryPoint(name = "getStateEstimationComponentResults")
    public static ArrayPointer<SeriesPointer> getStateEstimationComponentResults(IsolateThread thread, ObjectHandle resultHandle,
                                                                                 PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ArrayPointer<SeriesPointer> get() {
                StateEstimationResult result = ObjectHandles.getGlobal().get(resultHandle);
                return Dataframes.createCDataframe(StateEstimationDataframes.componentResultsMapper(), result);
            }
        });
    }

    @CEntryPoint(name = "getStateEstimationMeasurementResults")
    public static ArrayPointer<SeriesPointer> getStateEstimationMeasurementResults(IsolateThread thread, ObjectHandle resultHandle,
                                                                                   PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ArrayPointer<SeriesPointer> get() {
                StateEstimationResult result = ObjectHandles.getGlobal().get(resultHandle);
                return Dataframes.createCDataframe(StateEstimationDataframes.measurementResultsMapper(), result);
            }
        });
    }

    @CEntryPoint(name = "getStateEstimationQuantityAccuracies")
    public static ArrayPointer<SeriesPointer> getStateEstimationQuantityAccuracies(IsolateThread thread, ObjectHandle resultHandle,
                                                                                   PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ArrayPointer<SeriesPointer> get() {
                StateEstimationResult result = ObjectHandles.getGlobal().get(resultHandle);
                return Dataframes.createCDataframe(StateEstimationDataframes.quantityAccuraciesMapper(), result);
            }
        });
    }

    @CEntryPoint(name = "runObservabilityAnalysis")
    public static ObjectHandle runObservabilityAnalysis(IsolateThread thread, ObjectHandle networkHandle,
                                                        StateEstimationParametersPointer parametersPointer,
                                                        CCharPointer providerName, ObjectHandle reportNodeHandle,
                                                        PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ObjectHandle get() {
                Network network = ObjectHandles.getGlobal().get(networkHandle);
                StateEstimationProvider provider = StateEstimationCUtils.getStateEstimationProvider(CTypeUtil.toString(providerName));
                logger().info("State estimation provider used for the observability analysis is : {}", provider.getName());
                ObservabilityResult result = new StateEstimation.Runner(provider).analyseObservability(network,
                        network.getVariantManager().getWorkingVariantId(),
                        createRunParameters(parametersPointer, provider, reportNodeHandle));
                return ObjectHandles.getGlobal().create(result);
            }
        });
    }

    @CEntryPoint(name = "getObservabilityResultStatus")
    public static CCharPointer getObservabilityResultStatus(IsolateThread thread, ObjectHandle resultHandle,
                                                            PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public CCharPointer get() {
                ObservabilityResult result = ObjectHandles.getGlobal().get(resultHandle);
                return CTypeUtil.toCharPtr(result.getStatus().name());
            }
        });
    }

    @CEntryPoint(name = "getObservabilityResultStatusText")
    public static CCharPointer getObservabilityResultStatusText(IsolateThread thread, ObjectHandle resultHandle,
                                                                PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public CCharPointer get() {
                ObservabilityResult result = ObjectHandles.getGlobal().get(resultHandle);
                return CTypeUtil.toCharPtr(result.getStatusText());
            }
        });
    }

    @CEntryPoint(name = "getObservabilityIslands")
    public static ArrayPointer<SeriesPointer> getObservabilityIslands(IsolateThread thread, ObjectHandle resultHandle,
                                                                      PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ArrayPointer<SeriesPointer> get() {
                ObservabilityResult result = ObjectHandles.getGlobal().get(resultHandle);
                return Dataframes.createCDataframe(StateEstimationDataframes.islandsMapper(), result);
            }
        });
    }

    @CEntryPoint(name = "getObservabilityElements")
    public static ArrayPointer<SeriesPointer> getObservabilityElements(IsolateThread thread, ObjectHandle resultHandle,
                                                                       PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ArrayPointer<SeriesPointer> get() {
                ObservabilityResult result = ObjectHandles.getGlobal().get(resultHandle);
                return Dataframes.createCDataframe(StateEstimationDataframes.elementsMapper(), result);
            }
        });
    }

    @CEntryPoint(name = "getObservabilityRedundancies")
    public static ArrayPointer<SeriesPointer> getObservabilityRedundancies(IsolateThread thread, ObjectHandle resultHandle,
                                                                           PyPowsyblApiHeader.ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<>() {
            @Override
            public ArrayPointer<SeriesPointer> get() {
                ObservabilityResult result = ObjectHandles.getGlobal().get(resultHandle);
                return Dataframes.createCDataframe(StateEstimationDataframes.redundanciesMapper(), result);
            }
        });
    }
}
