cmake_minimum_required(VERSION 3.20)
project(tyre_m0 LANGUAGES CXX)

set(FEBIO_SOURCE_DIR "" CACHE PATH "FEBio 4.13 source tree")
set(FEBIO_BUILD_DIR "" CACHE PATH "FEBio 4.13 MinGW build with DLL import libraries")
if(NOT MINGW OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
  message(FATAL_ERROR "Use the same 64-bit MinGW compiler as the Windows FEBio host.")
endif()

foreach(required IN ITEMS
    "${FEBIO_SOURCE_DIR}/FECore/version.h"
    "${FEBIO_BUILD_DIR}/lib/libfecore.dll.a"
    "${FEBIO_BUILD_DIR}/lib/libfebiomech.dll.a")
  if(NOT EXISTS "${required}")
    message(FATAL_ERROR "Missing FEBio dependency: ${required}")
  endif()
endforeach()

add_library(tyre_m0 MODULE tyre_m0.cpp steady_rolling.cpp rolling_contact.cpp transient_contact.cpp)
set_target_properties(tyre_m0 PROPERTIES PREFIX "" CXX_STANDARD 17 CXX_STANDARD_REQUIRED YES)
target_include_directories(tyre_m0 SYSTEM PRIVATE "${FEBIO_SOURCE_DIR}")
target_compile_definitions(tyre_m0 PRIVATE WIN32 FECORE_DLL NOMINMAX)
target_compile_options(tyre_m0 PRIVATE -Wno-attributes)
target_link_options(tyre_m0 PRIVATE -Wl,--no-undefined -Wl,--no-insert-timestamp)
target_link_libraries(tyre_m0 PRIVATE
  "${FEBIO_BUILD_DIR}/lib/libfebiomech.dll.a"
  "${FEBIO_BUILD_DIR}/lib/libfecore.dll.a")
