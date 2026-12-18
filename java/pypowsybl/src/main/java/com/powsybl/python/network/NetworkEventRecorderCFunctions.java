/**
 * Copyright (c) 2026, Elia Group (http://www.eliagroup.eu)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.python.network;

import com.google.common.collect.Iterables;
import com.powsybl.cgmes.conversion.CgmesExport;
import com.powsybl.cgmes.model.statement.CgmesStatement;
import com.powsybl.commons.PowsyblException;
import com.powsybl.commons.datasource.MemDataSource;
import com.powsybl.dataframe.DataframeMapper;
import com.powsybl.dataframe.DataframeMapperBuilder;
import com.powsybl.iidm.network.Exporters;
import com.powsybl.iidm.network.Network;
import com.powsybl.iidm.network.NetworkEventRecorder;
import com.powsybl.iidm.network.events.*;
import com.powsybl.python.commons.CTypeUtil;
import com.powsybl.python.commons.Directives;
import com.powsybl.python.commons.PyPowsyblApiHeader.ArrayPointer;
import com.powsybl.python.commons.PyPowsyblApiHeader.ExceptionHandlerPointer;
import com.powsybl.python.commons.PyPowsyblApiHeader.SeriesPointer;
import com.powsybl.python.commons.Util;
import com.powsybl.python.commons.Util.PointerProvider;
import org.graalvm.nativeimage.IsolateThread;
import org.graalvm.nativeimage.ObjectHandle;
import org.graalvm.nativeimage.ObjectHandles;
import org.graalvm.nativeimage.c.CContext;
import org.graalvm.nativeimage.c.function.CEntryPoint;
import org.graalvm.nativeimage.c.type.CCharPointer;
import org.graalvm.nativeimage.c.type.CCharPointerPointer;
import org.graalvm.nativeimage.c.type.CIntPointer;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Paths;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Function;
import java.util.zip.ZipOutputStream;

import static com.powsybl.python.commons.Util.doCatch;

/**
 * C functions for the {@link NetworkEventRecorder} of a network, and for the export of the changes of a network.
 * The recorder and the lists of {@link CgmesStatement}s stay in the JVM. Python holds a handle to them.
 *
 * @author Marcos de Miguel {@literal <demiguelm at aia.es>}
 */
@CContext(Directives.class)
public final class NetworkEventRecorderCFunctions {

    private NetworkEventRecorderCFunctions() {
    }

    @CEntryPoint(name = "createNetworkEventRecorder")
    public static ObjectHandle createNetworkEventRecorder(IsolateThread thread, ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<ObjectHandle>() {
            @Override
            public ObjectHandle get() {
                return ObjectHandles.getGlobal().create(new NetworkEventRecorder());
            }
        });
    }

    @CEntryPoint(name = "addNetworkListener")
    public static void addNetworkListener(IsolateThread thread, ObjectHandle networkHandle, ObjectHandle recorderHandle,
                                          ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                Network network = ObjectHandles.getGlobal().get(networkHandle);
                NetworkEventRecorder recorder = ObjectHandles.getGlobal().get(recorderHandle);
                network.addListener(recorder);
            }
        });
    }

    @CEntryPoint(name = "removeNetworkListener")
    public static void removeNetworkListener(IsolateThread thread, ObjectHandle networkHandle, ObjectHandle recorderHandle,
                                             ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                Network network = ObjectHandles.getGlobal().get(networkHandle);
                NetworkEventRecorder recorder = ObjectHandles.getGlobal().get(recorderHandle);
                network.removeListener(recorder);
            }
        });
    }

    @CEntryPoint(name = "getNetworkEvents")
    public static ArrayPointer<SeriesPointer> getNetworkEvents(IsolateThread thread, ObjectHandle recorderHandle,
                                                               ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<ArrayPointer<SeriesPointer>>() {
            @Override
            public ArrayPointer<SeriesPointer> get() {
                NetworkEventRecorder recorder = ObjectHandles.getGlobal().get(recorderHandle);
                return Dataframes.createCDataframe(networkEventsMapper(), recorder.getEvents());
            }
        });
    }

    @CEntryPoint(name = "resetNetworkEventRecorder")
    public static void resetNetworkEventRecorder(IsolateThread thread, ObjectHandle recorderHandle,
                                                 ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                NetworkEventRecorder recorder = ObjectHandles.getGlobal().get(recorderHandle);
                recorder.reset();
            }
        });
    }

    @CEntryPoint(name = "createCgmesStatements")
    public static ObjectHandle createCgmesStatements(IsolateThread thread,
                                                     CCharPointerPointer subjectsPtrPtr, int subjectsCount,
                                                     CCharPointerPointer predicatesPtrPtr, int predicatesCount,
                                                     CCharPointerPointer objectsPtrPtr, int objectsCount,
                                                     CIntPointer resourcesPtr, int resourcesCount,
                                                     ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<ObjectHandle>() {
            @Override
            public ObjectHandle get() {
                List<String> subjects = CTypeUtil.toStringList(subjectsPtrPtr, subjectsCount);
                List<String> predicates = CTypeUtil.toStringList(predicatesPtrPtr, predicatesCount);
                List<String> objects = CTypeUtil.toStringList(objectsPtrPtr, objectsCount);
                List<Integer> resources = CTypeUtil.toIntegerList(resourcesPtr, resourcesCount);
                List<CgmesStatement> statements = new ArrayList<>(subjects.size());
                for (int i = 0; i < subjects.size(); i++) {
                    statements.add(new CgmesStatement(subjects.get(i), predicates.get(i), objects.get(i), resources.get(i) != 0));
                }
                return ObjectHandles.getGlobal().create(statements);
            }
        });
    }

    @CEntryPoint(name = "saveNetworkChanges")
    public static void saveNetworkChanges(IsolateThread thread, ObjectHandle networkHandle, ObjectHandle recorderHandle,
                                          ObjectHandle statementsHandle, ObjectHandle reverseStatementsHandle, ObjectHandle forwardStatementsHandle,
                                          CCharPointer file, CCharPointer kind, CCharPointer behavior,
                                          CCharPointerPointer parameterNamesPtrPtr, int parameterNamesCount,
                                          CCharPointerPointer parameterValuesPtrPtr, int parameterValuesCount,
                                          CCharPointerPointer supersedesProfilesPtrPtr, int supersedesProfilesCount,
                                          CCharPointerPointer supersedesIdsPtrPtr, int supersedesIdsCount,
                                          ExceptionHandlerPointer exceptionHandlerPtr) {
        doCatch(exceptionHandlerPtr, new Runnable() {
            @Override
            public void run() {
                Network network = ObjectHandles.getGlobal().get(networkHandle);
                NetworkEventRecorder recorder = ObjectHandles.getGlobal().get(recorderHandle);
                List<CgmesStatement> statements = ObjectHandles.getGlobal().get(statementsHandle);
                List<CgmesStatement> reverseStatements = ObjectHandles.getGlobal().get(reverseStatementsHandle);
                List<CgmesStatement> forwardStatements = ObjectHandles.getGlobal().get(forwardStatementsHandle);
                Properties parameters = NetworkCFunctions.createParameters(parameterNamesPtrPtr, parameterNamesCount,
                        parameterValuesPtrPtr, parameterValuesCount);
                Map<String, List<String>> supersedes = createSupersedes(supersedesProfilesPtrPtr, supersedesProfilesCount,
                        supersedesIdsPtrPtr, supersedesIdsCount);
                NetworkChangesExport.write(network, recorder, statements, reverseStatements, forwardStatements, CTypeUtil.toString(kind), CTypeUtil.toString(behavior), parameters, supersedes,
                        Exporters.createDataSource(Paths.get(CTypeUtil.toString(file))));
            }
        });
    }

    @CEntryPoint(name = "saveNetworkChangesToString")
    public static CCharPointer saveNetworkChangesToString(IsolateThread thread, ObjectHandle networkHandle, ObjectHandle recorderHandle,
                                                          ObjectHandle statementsHandle, ObjectHandle reverseStatementsHandle, ObjectHandle forwardStatementsHandle,
                                                          CCharPointer kind, CCharPointer behavior,
                                                          CCharPointerPointer parameterNamesPtrPtr, int parameterNamesCount,
                                                          CCharPointerPointer parameterValuesPtrPtr, int parameterValuesCount,
                                                          CCharPointerPointer supersedesProfilesPtrPtr, int supersedesProfilesCount,
                                                          CCharPointerPointer supersedesIdsPtrPtr, int supersedesIdsCount,
                                                          ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<CCharPointer>() {
            @Override
            public CCharPointer get() {
                Network network = ObjectHandles.getGlobal().get(networkHandle);
                NetworkEventRecorder recorder = ObjectHandles.getGlobal().get(recorderHandle);
                List<CgmesStatement> statements = ObjectHandles.getGlobal().get(statementsHandle);
                List<CgmesStatement> reverseStatements = ObjectHandles.getGlobal().get(reverseStatementsHandle);
                List<CgmesStatement> forwardStatements = ObjectHandles.getGlobal().get(forwardStatementsHandle);
                Properties parameters = NetworkCFunctions.createParameters(parameterNamesPtrPtr, parameterNamesCount,
                        parameterValuesPtrPtr, parameterValuesCount);
                Map<String, List<String>> supersedes = createSupersedes(supersedesProfilesPtrPtr, supersedesProfilesCount,
                        supersedesIdsPtrPtr, supersedesIdsCount);
                MemDataSource dataSource = new MemDataSource();
                NetworkChangesExport.write(network, recorder, statements, reverseStatements, forwardStatements, CTypeUtil.toString(kind), CTypeUtil.toString(behavior), parameters, supersedes, dataSource);
                try {
                    var names = dataSource.listNames(".*?");
                    if (names.size() != 1) {
                        throw new PowsyblException("The export to a string supports one file only. Give one profile in '"
                                + CgmesExport.PROFILES + "'.");
                    }
                    return CTypeUtil.toCharPtr(new String(dataSource.getData(Iterables.getOnlyElement(names)), StandardCharsets.UTF_8));
                } catch (IOException e) {
                    throw new UncheckedIOException(e);
                }
            }
        });
    }

    @CEntryPoint(name = "saveNetworkChangesToBinaryBuffer")
    public static ArrayPointer<CCharPointer> saveNetworkChangesToBinaryBuffer(IsolateThread thread, ObjectHandle networkHandle, ObjectHandle recorderHandle,
                                                                              ObjectHandle statementsHandle, ObjectHandle reverseStatementsHandle, ObjectHandle forwardStatementsHandle,
                                                                              CCharPointer kind, CCharPointer behavior,
                                                                              CCharPointerPointer parameterNamesPtrPtr, int parameterNamesCount,
                                                                              CCharPointerPointer parameterValuesPtrPtr, int parameterValuesCount,
                                                                              CCharPointerPointer supersedesProfilesPtrPtr, int supersedesProfilesCount,
                                                                              CCharPointerPointer supersedesIdsPtrPtr, int supersedesIdsCount,
                                                                              ExceptionHandlerPointer exceptionHandlerPtr) {
        return doCatch(exceptionHandlerPtr, new PointerProvider<ArrayPointer<CCharPointer>>() {
            @Override
            public ArrayPointer<CCharPointer> get() {
                Network network = ObjectHandles.getGlobal().get(networkHandle);
                NetworkEventRecorder recorder = ObjectHandles.getGlobal().get(recorderHandle);
                List<CgmesStatement> statements = ObjectHandles.getGlobal().get(statementsHandle);
                List<CgmesStatement> reverseStatements = ObjectHandles.getGlobal().get(reverseStatementsHandle);
                List<CgmesStatement> forwardStatements = ObjectHandles.getGlobal().get(forwardStatementsHandle);
                Properties parameters = NetworkCFunctions.createParameters(parameterNamesPtrPtr, parameterNamesCount,
                        parameterValuesPtrPtr, parameterValuesCount);
                Map<String, List<String>> supersedes = createSupersedes(supersedesProfilesPtrPtr, supersedesProfilesCount,
                        supersedesIdsPtrPtr, supersedesIdsCount);
                // A zip, as saveNetworkToBinaryBuffer gives
                ByteArrayOutputStream bos = new ByteArrayOutputStream();
                try (ZipOutputStream zos = new ZipOutputStream(bos)) {
                    NetworkChangesExport.write(network, recorder, statements, reverseStatements, forwardStatements, CTypeUtil.toString(kind), CTypeUtil.toString(behavior), parameters, supersedes,
                            new ZipMemDataSource("file", zos));
                } catch (IOException e) {
                    throw new UncheckedIOException(e);
                }
                return Util.createByteArray(bos.toByteArray());
            }
        });
    }

    /**
     * The superseded model ids by profile, from two lists of the same size: a profile and an id at each index.
     */
    private static Map<String, List<String>> createSupersedes(CCharPointerPointer profilesPtrPtr, int profilesCount,
                                                              CCharPointerPointer idsPtrPtr, int idsCount) {
        List<String> profiles = CTypeUtil.toStringList(profilesPtrPtr, profilesCount);
        List<String> ids = CTypeUtil.toStringList(idsPtrPtr, idsCount);
        Map<String, List<String>> supersedes = new LinkedHashMap<>();
        for (int i = 0; i < profiles.size(); i++) {
            supersedes.computeIfAbsent(profiles.get(i), profile -> new ArrayList<>()).add(ids.get(i));
        }
        return supersedes;
    }

    /**
     * One row for each event, in the order of {@link NetworkEventRecorder#getEvents()}.
     * Each column gets the value of the record component with the same meaning, or no value.
     */
    static DataframeMapper<List<NetworkEvent>, Void> networkEventsMapper() {
        AtomicInteger index = new AtomicInteger();
        return new DataframeMapperBuilder<List<NetworkEvent>, NetworkEvent, Void>()
                .itemsProvider(Function.identity())
                .intsIndex("index", e -> index.getAndIncrement())
                .strings("type", e -> e.getType().name())
                .optionalStrings("id", NetworkEventRecorderCFunctions::getId)
                .optionalStrings("extension_name", NetworkEventRecorderCFunctions::getExtensionName)
                .optionalStrings("attribute", NetworkEventRecorderCFunctions::getAttribute)
                .optionalStrings("variant_id", NetworkEventRecorderCFunctions::getVariantId)
                .optionalStrings("target_variant_id", NetworkEventRecorderCFunctions::getTargetVariantId)
                .optionalStrings("old_value", NetworkEventRecorderCFunctions::getOldValue)
                .optionalStrings("new_value", NetworkEventRecorderCFunctions::getNewValue)
                .optionalStrings("update_type", NetworkEventRecorderCFunctions::getUpdateType)
                .booleans("after", NetworkEventRecorderCFunctions::isAfter)
                .build();
    }

    private static Optional<String> getId(NetworkEvent event) {
        return Optional.ofNullable(switch (event) {
            case CreationNetworkEvent e -> e.id();
            case RemovalNetworkEvent e -> e.id();
            case UpdateNetworkEvent e -> e.id();
            case PropertiesUpdateNetworkEvent e -> e.id();
            case ExtensionCreationNetworkEvent e -> e.id();
            case ExtensionRemovalNetworkEvent e -> e.id();
            case ExtensionUpdateNetworkEvent e -> e.id();
            default -> null;
        });
    }

    private static Optional<String> getExtensionName(NetworkEvent event) {
        return Optional.ofNullable(switch (event) {
            case ExtensionCreationNetworkEvent e -> e.extensionName();
            case ExtensionRemovalNetworkEvent e -> e.extensionName();
            case ExtensionUpdateNetworkEvent e -> e.extensionName();
            default -> null;
        });
    }

    private static Optional<String> getAttribute(NetworkEvent event) {
        return Optional.ofNullable(switch (event) {
            case UpdateNetworkEvent e -> e.attribute();
            case ExtensionUpdateNetworkEvent e -> e.attribute();
            case PropertiesUpdateNetworkEvent e -> e.key();
            default -> null;
        });
    }

    private static Optional<String> getVariantId(NetworkEvent event) {
        return Optional.ofNullable(switch (event) {
            case UpdateNetworkEvent e -> e.variantId();
            case ExtensionUpdateNetworkEvent e -> e.variantId();
            case VariantNetworkEvent e -> e.sourceVariantId();
            default -> null;
        });
    }

    private static Optional<String> getTargetVariantId(NetworkEvent event) {
        return Optional.ofNullable(event instanceof VariantNetworkEvent e ? e.targetVariantId() : null);
    }

    private static Optional<String> getOldValue(NetworkEvent event) {
        return toOptionalString(switch (event) {
            case UpdateNetworkEvent e -> e.oldValue();
            case ExtensionUpdateNetworkEvent e -> e.oldValue();
            case PropertiesUpdateNetworkEvent e -> e.oldValue();
            default -> null;
        });
    }

    private static Optional<String> getNewValue(NetworkEvent event) {
        return toOptionalString(switch (event) {
            case UpdateNetworkEvent e -> e.newValue();
            case ExtensionUpdateNetworkEvent e -> e.newValue();
            case PropertiesUpdateNetworkEvent e -> e.newValue();
            default -> null;
        });
    }

    private static Optional<String> getUpdateType(NetworkEvent event) {
        return Optional.ofNullable(switch (event) {
            case PropertiesUpdateNetworkEvent e -> e.updateType().name();
            case VariantNetworkEvent e -> e.eventType().name();
            default -> null;
        });
    }

    private static boolean isAfter(NetworkEvent event) {
        return switch (event) {
            case RemovalNetworkEvent e -> e.after();
            case ExtensionRemovalNetworkEvent e -> e.after();
            default -> false;
        };
    }

    private static Optional<String> toOptionalString(Object value) {
        return Optional.ofNullable(value).map(String::valueOf);
    }
}
