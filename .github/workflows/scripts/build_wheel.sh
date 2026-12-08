#!/bin/bash
#
# Builds the pypowsybl wheel into dist/ as the CI workflows expect it.
#
# The native libraries are built with profile-guided optimization (tools/pgo/build_pgo.sh) unless:
#   - PYPOWSYBL_NATIVE_BUILD_DIR is set: the native libraries come from the CI cache and are only packaged,
#   - PGO_BUILD is set to anything but "true": plain native image build, e.g. to work around a GraalVM PGO issue
#     on one platform (set it per workflow or per matrix entry).
set -euo pipefail

PGO_BUILD="${PGO_BUILD:-true}"

if [ -n "${PYPOWSYBL_NATIVE_BUILD_DIR:-}" ]; then
    echo "Packaging cached native libraries from $PYPOWSYBL_NATIVE_BUILD_DIR"
    # shellcheck disable=SC2086
    uv build --wheel --out-dir dist
elif [ "$PGO_BUILD" != "true" ]; then
    echo "PGO_BUILD=$PGO_BUILD: building native libraries"
    # shellcheck disable=SC2086
    uv build --wheel --out-dir dist -v
else
    echo "Building native libraries with profile-guided optimization"
    tools/pgo/build_pgo.sh
fi
