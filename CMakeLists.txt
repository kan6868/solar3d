# plugin.s3d build for macOS and iOS (Windows and Android builds use their own scripts).
#   macOS: plugin_s3d.dylib, loaded at run time by the Solar2D Simulator and macOS apps
#   iOS:   libplugin_s3d.a, linked statically into the app (metadata.lua: staticLibs = { "plugin_s3d" })
# tools/build_apple.sh runs this for every architecture. CMake 3.19 or newer.
cmake_minimum_required(VERSION 3.19)
project(plugin_s3d C)

set(CMAKE_C_STANDARD 99)

set(S3D_SOURCES src/s3d.c)

if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
    add_library(plugin_s3d STATIC ${S3D_SOURCES})
else()
    add_library(plugin_s3d SHARED ${S3D_SOURCES})
endif()

target_include_directories(plugin_s3d PRIVATE
    src
    third_party/cglm/include
    external/lua51
)

# The OpenGL functions are declared by src/s3d_gles2.h (same names on desktop OpenGL and OpenGL ES), so the build
# needs no OpenGL headers. iOS: the app's GLES implementation (MetalANGLE in current Solar2D, or OpenGLES.framework)
# resolves them when the app is linked. macOS: OpenGL.framework.
target_compile_definitions(plugin_s3d PRIVATE S3D_OWN_GLES2)

set_target_properties(plugin_s3d PROPERTIES
    OUTPUT_NAME "plugin_s3d"
    C_VISIBILITY_PRESET hidden
)

if(APPLE AND NOT CMAKE_SYSTEM_NAME STREQUAL "iOS")
    # macOS: Lua and the Corona native API resolve against the host process (Simulator or app) at load time
    target_link_options(plugin_s3d PRIVATE "-undefined" "dynamic_lookup")
    target_link_libraries(plugin_s3d PRIVATE "-framework OpenGL")
    set_target_properties(plugin_s3d PROPERTIES PREFIX "" SUFFIX ".dylib")
elseif(NOT APPLE)
    # other hosts (only used to check that the code compiles): undefined symbols are allowed in a .so
    set_target_properties(plugin_s3d PROPERTIES PREFIX "")
endif()
