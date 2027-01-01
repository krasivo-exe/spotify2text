cmake_minimum_required(VERSION 3.20)
if(POLICY CMP0091)
    cmake_policy(SET CMP0091 NEW)
endif()
project(spotify2text_standalone VERSION 1.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Statically link the MSVC C/C++ runtime on Windows so the .exe is truly standalone
if(MSVC)
    set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
endif()

option(S2T_BUILD_GUI "Build the SDL2 + Dear ImGui desktop GUI" ON)
option(S2T_BUILD_TESTS "Build the zero-dependency C++ core unit tests" ON)

# ============================================================
# Core Library (Zero external dependencies)
# ============================================================
add_library(s2t_core STATIC
    src/json.cpp
    src/models.cpp
    src/parser.cpp
    src/embed.cpp
    src/formatters.cpp
)
target_include_directories(s2t_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")

if(MSVC)
    target_compile_options(s2t_core PRIVATE /W4 /utf-8)
else()
    target_compile_options(s2t_core PRIVATE -Wall -Wextra -Wpedantic)
endif()

# ============================================================
# Unit Tests (Zero external dependencies)
# ============================================================
if(S2T_BUILD_TESTS)
    enable_testing()
    add_executable(s2t_core_tests tests/test_core.cpp)
    target_link_libraries(s2t_core_tests PRIVATE s2t_core)
    add_test(NAME s2t_core_tests COMMAND s2t_core_tests)
endif()

# ============================================================
# Desktop GUI Application (Dear ImGui + SDL2 + OpenGL3)
# ============================================================
if(S2T_BUILD_GUI)
    include(FetchContent)

    # 1. Dear ImGui (pinned release)
    FetchContent_Declare(
        imgui
        GIT_REPOSITORY https://github.com/ocornut/imgui.git
        GIT_TAG v1.91.6
        GIT_SHALLOW TRUE
    )
    FetchContent_MakeAvailable(imgui)

    # 2. SDL2 (prefer system package; fall back to FetchContent for turnkey Windows builds)
    find_package(SDL2 QUIET)
    if(NOT SDL2_FOUND)
        set(SDL_SHARED OFF CACHE BOOL "" FORCE)
        set(SDL_STATIC ON CACHE BOOL "" FORCE)
        set(SDL_TEST OFF CACHE BOOL "" FORCE)
        FetchContent_Declare(
            SDL2
            GIT_REPOSITORY https://github.com/libsdl-org/SDL.git
            GIT_TAG release-2.30.10
            GIT_SHALLOW TRUE
        )
        FetchContent_MakeAvailable(SDL2)
    endif()

    find_package(OpenGL REQUIRED)
    find_package(Threads REQUIRED)

    # Build Dear ImGui + SDL2/OpenGL3 backends as a static library
    add_library(imgui_sdl2_gl3 STATIC
        "${imgui_SOURCE_DIR}/imgui.cpp"
        "${imgui_SOURCE_DIR}/imgui_draw.cpp"
        "${imgui_SOURCE_DIR}/imgui_tables.cpp"
        "${imgui_SOURCE_DIR}/imgui_widgets.cpp"
        "${imgui_SOURCE_DIR}/backends/imgui_impl_sdl2.cpp"
        "${imgui_SOURCE_DIR}/backends/imgui_impl_opengl3.cpp"
    )
    target_include_directories(imgui_sdl2_gl3 PUBLIC
        "${imgui_SOURCE_DIR}"
        "${imgui_SOURCE_DIR}/backends"
    )
    if(TARGET SDL2::SDL2-static)
        target_link_libraries(imgui_sdl2_gl3 PUBLIC SDL2::SDL2-static OpenGL::GL)
    elseif(TARGET SDL2::SDL2)
        target_link_libraries(imgui_sdl2_gl3 PUBLIC SDL2::SDL2 OpenGL::GL)
    else()
        target_include_directories(imgui_sdl2_gl3 PUBLIC ${SDL2_INCLUDE_DIRS})
        target_link_libraries(imgui_sdl2_gl3 PUBLIC ${SDL2_LIBRARIES} OpenGL::GL)
    endif()

    # Platform HTTP backend (WinHTTP on Windows, libcurl on Linux/macOS)
    if(WIN32)
        set(S2T_HTTP_SRC src/http_win32.cpp)
    else()
        find_package(CURL REQUIRED)
        set(S2T_HTTP_SRC src/http_linux.cpp)
    endif()

    if(WIN32)
        add_executable(spotify2text-gui WIN32 src/main.cpp ${S2T_HTTP_SRC})
    else()
        add_executable(spotify2text-gui src/main.cpp ${S2T_HTTP_SRC})
    endif()

    target_link_libraries(spotify2text-gui PRIVATE
        s2t_core
        imgui_sdl2_gl3
        Threads::Threads
    )

    if(WIN32)
        target_compile_definitions(spotify2text-gui PRIVATE NOMINMAX)
        target_link_libraries(spotify2text-gui PRIVATE winhttp)
        if(TARGET SDL2::SDL2main)
            target_link_libraries(spotify2text-gui PRIVATE SDL2::SDL2main)
        endif()
    else()
        target_link_libraries(spotify2text-gui PRIVATE CURL::libcurl)
    endif()

    if(MSVC)
        target_compile_options(spotify2text-gui PRIVATE /W4 /utf-8)
    else()
        target_compile_options(spotify2text-gui PRIVATE -Wall -Wextra)
    endif()
endif()
