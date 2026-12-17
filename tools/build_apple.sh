#!/bin/bash
#
# Builds plugin.s3d for Apple platforms with CMake (needs macOS with Xcode, CMake 3.19+).
#   bash tools/build_apple.sh macos [output dir]  ->  <out>/plugin_s3d.dylib  (universal: x86_64 macOS 10.13+, arm64 macOS 11+)
#   bash tools/build_apple.sh ios [output dir]    ->  <out>/device/libplugin_s3d.a     (arm64, iOS 15+)
#                                                     <out>/simulator/libplugin_s3d.a  (arm64 + x86_64)
# Each iOS slice is prelinked by merge_static_libs.sh so _luaopen_plugin_s3d is its only global symbol.
# Adapted from https://github.com/XeduR/Solar2D-Native-Plugin-Sample (MIT-0).

set -e

PLATFORM="$1"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT="${2:-$ROOT/build-$PLATFORM}"
TARGET=plugin_s3d

case "$PLATFORM" in
macos)
    for spec in "x86_64 10.13" "arm64 11.0"; do
        set -- $spec
        echo "Building $1 (macOS $2)..."
        cmake -B "$OUT/_build-$1" -S "$ROOT" -DCMAKE_BUILD_TYPE=Release \
            -DCMAKE_OSX_ARCHITECTURES="$1" -DCMAKE_OSX_DEPLOYMENT_TARGET="$2"
        cmake --build "$OUT/_build-$1" --target $TARGET --config Release
    done
    mkdir -p "$OUT"
    lipo -create "$OUT/_build-x86_64/$TARGET.dylib" "$OUT/_build-arm64/$TARGET.dylib" -output "$OUT/$TARGET.dylib"
    file "$OUT/$TARGET.dylib"
    ;;
ios)
    MIN=15.0
    slice() { # <build dir> <arch> <sdk> <ld platform>
        echo "Building $2 against $3..."
        cmake -B "$1" -S "$ROOT" -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_DEPLOYMENT_TARGET=$MIN \
            -DCMAKE_OSX_ARCHITECTURES="$2" -DCMAKE_OSX_SYSROOT="$3" -DCMAKE_BUILD_TYPE=Release
        cmake --build "$1" --target $TARGET --config Release
        bash "$SCRIPT_DIR/merge_static_libs.sh" "$1" "$1/merged.a" "$2" "$4" $MIN "$(xcrun --sdk "$3" --show-sdk-version)"
    }
    slice "$OUT/_build-device" arm64 iphoneos ios
    slice "$OUT/_build-sim-arm64" arm64 iphonesimulator ios-simulator
    slice "$OUT/_build-sim-x86_64" x86_64 iphonesimulator ios-simulator
    mkdir -p "$OUT/device" "$OUT/simulator"
    cp "$OUT/_build-device/merged.a" "$OUT/device/lib$TARGET.a"
    lipo -create "$OUT/_build-sim-arm64/merged.a" "$OUT/_build-sim-x86_64/merged.a" -output "$OUT/simulator/lib$TARGET.a"
    file "$OUT/device/lib$TARGET.a" "$OUT/simulator/lib$TARGET.a"
    ;;
*)
    echo "usage: build_apple.sh <macos|ios> [output dir]"; exit 1 ;;
esac
