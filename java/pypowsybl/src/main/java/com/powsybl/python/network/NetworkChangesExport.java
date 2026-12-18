/**
 * Copyright (c) 2026, Elia Group (http://www.eliagroup.eu)
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 * SPDX-License-Identifier: MPL-2.0
 */
package com.powsybl.python.network;

import com.powsybl.cgmes.conversion.CgmesExport;
import com.powsybl.cgmes.conversion.export.CgmesExportContext;
import com.powsybl.cgmes.conversion.export.SshExportedIdentifiables;
import com.powsybl.cgmes.conversion.export.SshExportedIdentifiables.UnsupportedChangeBehavior;
import com.powsybl.cgmes.conversion.export.SteadyStateHypothesisExport;
import com.powsybl.cgmes.model.CgmesMetadataModel;
import com.powsybl.cgmes.model.CgmesSubset;
import com.powsybl.cgmes.model.statement.CgmesStatement;
import com.powsybl.commons.PowsyblException;
import com.powsybl.commons.datasource.DataSource;
import com.powsybl.commons.exceptions.UncheckedXmlStreamException;
import com.powsybl.commons.parameters.Parameter;
import com.powsybl.commons.parameters.ParameterType;
import com.powsybl.commons.xml.XmlUtil;
import com.powsybl.iidm.network.Network;
import com.powsybl.iidm.network.NetworkEventRecorder;

import javax.xml.stream.XMLStreamException;
import javax.xml.stream.XMLStreamWriter;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.util.*;

/**
 * Export of the changes of a network to CGMES files: the changes recorded by a {@link NetworkEventRecorder},
 * or the {@link CgmesStatement}s of the changes.
 * It calls only the public API of the CGMES export of powsybl-core.
 *
 * @author Marcos de Miguel {@literal <demiguelm at aia.es>}
 */
final class NetworkChangesExport {

    /** The kinds of export of the recorded changes. */
    enum Kind {
        /** A partial SSH file: the SSH data of the changed identifiables. */
        PARTIAL,
        /** A difference model: the SSH data of the changed identifiables before and after the changes. */
        DIFFERENCE
    }

    static final List<String> SUPPORTED_PROFILES = List.of("SSH");

    static final List<String> ACCEPTED_PARAMETERS = List.of(
            CgmesExport.MODEL_VERSION,
            CgmesExport.MODEL_DESCRIPTION,
            CgmesExport.MODELING_AUTHORITY_SET,
            CgmesExport.PROFILES,
            CgmesExport.BASE_NAME);

    private static final Parameter PROFILES_PARAMETER = new Parameter(
            CgmesExport.PROFILES,
            ParameterType.STRING_LIST,
            "Profiles to export",
            SUPPORTED_PROFILES,
            new ArrayList<>(SUPPORTED_PROFILES));

    private NetworkChangesExport() {
    }

    /**
     * Write one file for each profile into the data source, as {@code <base name>_<profile>.xml}.
     * The files are written into memory first, thus a failed export writes no file.
     *
     * @param recorder the recorded changes, or null
     * @param statements the statements of a partial SSH, or null
     * @param reverseStatements the reverse statements of a difference, or null
     * @param forwardStatements the forward statements of a difference, or null
     * @param kind the name of a {@link Kind}, for the recorded changes
     * @param behavior the name of an {@link UnsupportedChangeBehavior}
     * @param parameters the export parameters, only the {@link #ACCEPTED_PARAMETERS}
     * @param supersedes for a difference, the ids of the superseded models of each exported profile
     */
    static void write(Network network, NetworkEventRecorder recorder, List<CgmesStatement> statements,
                      List<CgmesStatement> reverseStatements, List<CgmesStatement> forwardStatements, String kind, String behavior,
                      Properties parameters, Map<String, List<String>> supersedes, DataSource dataSource) {
        Objects.requireNonNull(network);
        Kind exportKind = Kind.valueOf(Objects.requireNonNull(kind));
        UnsupportedChangeBehavior changeBehavior = UnsupportedChangeBehavior.valueOf(Objects.requireNonNull(behavior));
        CgmesExportContext context = createContext(network, parameters);
        if (recorder != null && exportKind == Kind.PARTIAL) {
            context.setSshExportedIdentifiables(SshExportedIdentifiables.fromEvents(network, recorder.getEvents(), changeBehavior));
        } else if (recorder != null) {
            context.setSshDifferenceEvents(recorder.getEvents(), changeBehavior);
        }
        // The context of powsybl-core accepts only one input of the changes
        if (statements != null) {
            context.setSshStatements(statements);
        }
        if (reverseStatements != null || forwardStatements != null) {
            context.setSshDifferenceStatements(reverseStatements, forwardStatements, changeBehavior);
        }
        checkSupersedes(Objects.requireNonNull(supersedes), context.getProfiles());
        String baseName = getBaseName(context, dataSource, network);
        Map<String, byte[]> files = new LinkedHashMap<>();
        for (String profile : context.getProfiles()) {
            files.put(baseName + "_" + profile + ".xml",
                    writeProfile(network, profile, context, supersedes.getOrDefault(profile, List.of())));
        }
        for (Map.Entry<String, byte[]> file : files.entrySet()) {
            try (OutputStream os = dataSource.newOutputStream(file.getKey(), false)) {
                os.write(file.getValue());
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
    }

    private static CgmesExportContext createContext(Network network, Properties parameters) {
        for (String name : parameters.stringPropertyNames()) {
            if (!ACCEPTED_PARAMETERS.contains(name)) {
                throw new PowsyblException("Export parameter '" + name + "' is not supported in an export of the changes. Accepted parameters: "
                        + ACCEPTED_PARAMETERS);
            }
        }
        return new CgmesExportContext(network)
                .setModelVersion(parameters.getProperty(CgmesExport.MODEL_VERSION))
                .setModelDescription(parameters.getProperty(CgmesExport.MODEL_DESCRIPTION))
                .setModelingAuthoritySet(parameters.getProperty(CgmesExport.MODELING_AUTHORITY_SET))
                .setProfiles(Parameter.readStringList("CGMES", parameters, PROFILES_PARAMETER))
                .setBaseName(parameters.getProperty(CgmesExport.BASE_NAME));
    }

    private static void checkSupersedes(Map<String, List<String>> supersedes, Collection<String> profiles) {
        for (String profile : supersedes.keySet()) {
            if (!profiles.contains(profile)) {
                throw new PowsyblException("Supersedes is given for profile '" + profile + "', which is not exported. Exported profiles: " + profiles);
            }
        }
    }

    private static String getBaseName(CgmesExportContext context, DataSource dataSource, Network network) {
        String baseName;
        if (context.getBaseName() != null) {
            baseName = context.getBaseName();
        } else if (dataSource.getBaseName() != null && !dataSource.getBaseName().isEmpty()) {
            baseName = dataSource.getBaseName();
        } else {
            baseName = network.getNameOrId();
        }
        return baseName;
    }

    private static byte[] writeProfile(Network network, String profile, CgmesExportContext context, List<String> supersedes) {
        if (!"SSH".equals(profile)) {
            throw new PowsyblException("Profile '" + profile + "' is not supported in an export of the changes. Supported profiles: " + SUPPORTED_PROFILES);
        }
        ByteArrayOutputStream os = new ByteArrayOutputStream();
        try {
            XMLStreamWriter writer = XmlUtil.initializeWriter(true, "    ", os);
            if (context.isSshDifferenceExport()) {
                CgmesMetadataModel model = CgmesExport.initializeModelForExport(network, CgmesSubset.STEADY_STATE_HYPOTHESIS, context, true, true);
                model.clearSupersedes();
                model.addSupersedes(supersedes);
                SteadyStateHypothesisExport.write(network, writer, context, model);
            } else {
                SteadyStateHypothesisExport.write(network, writer, context);
            }
            writer.close();
        } catch (XMLStreamException e) {
            throw new UncheckedXmlStreamException(e);
        }
        return os.toByteArray();
    }
}
