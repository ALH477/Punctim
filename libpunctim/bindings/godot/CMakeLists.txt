# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
cmake_minimum_required(VERSION 3.16)
project(punctim_godot C CXX)

set(LIBPUNCTIM_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../..")
option(PUNCTIM_GODOT_CPP "Build the godot-cpp C++ wrapper instead of the C GDExtension" OFF)

add_library(punctim_godot SHARED)
target_include_directories(punctim_godot PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/src"
    "${LIBPUNCTIM_ROOT}/include")
target_link_directories(punctim_godot PRIVATE "${LIBPUNCTIM_ROOT}")
target_link_libraries(punctim_godot PRIVATE punctim m)

if(PUNCTIM_GODOT_CPP)
    if(NOT GODOT_CPP)
        message(FATAL_ERROR "Set GODOT_CPP to a godot-cpp checkout")
    endif()
    target_sources(punctim_godot PRIVATE src/punctim_gdextension.cpp)
    target_include_directories(punctim_godot PRIVATE
        "${GODOT_CPP}/include" "${GODOT_CPP}/gen/include")
    target_link_directories(punctim_godot PRIVATE "${GODOT_CPP}/bin")
    target_link_libraries(punctim_godot PRIVATE godot-cpp)
    set_target_properties(punctim_godot PROPERTIES CXX_STANDARD 17)
else()
    target_sources(punctim_godot PRIVATE src/punctim_gdextension.c)
    set_target_properties(punctim_godot PROPERTIES C_STANDARD 11)
endif()
