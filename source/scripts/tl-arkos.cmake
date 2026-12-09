# CMake toolchain: aarch64 for ArkOS (RK3566, glibc 2.30) with the crosstool-ng toolchain and the
# Torchlight sysroot /opt/tl-sysroot (scripts/tl-sysroot.sh).
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)

set(TC /opt/x-tools/aarch64-unknown-linux-gnu)
set(CMAKE_C_COMPILER   ${TC}/bin/aarch64-unknown-linux-gnu-gcc)
set(CMAKE_CXX_COMPILER ${TC}/bin/aarch64-unknown-linux-gnu-g++)
set(CMAKE_AR           ${TC}/bin/aarch64-unknown-linux-gnu-ar CACHE FILEPATH "")
set(CMAKE_RANLIB       ${TC}/bin/aarch64-unknown-linux-gnu-ranlib CACHE FILEPATH "")
set(CMAKE_STRIP        ${TC}/bin/aarch64-unknown-linux-gnu-strip CACHE FILEPATH "")

set(CMAKE_SYSROOT /opt/tl-sysroot)
set(CMAKE_LIBRARY_ARCHITECTURE aarch64-linux-gnu)

# RK3566 = Cortex-A55. No X11 anywhere: EGL's native types are plain pointers.
set(CMAKE_C_FLAGS_INIT   "-mcpu=cortex-a55 -DEGL_NO_X11 -DMESA_EGL_NO_X11_HEADERS -DOGRE_EGL_ARKOS")
set(CMAKE_CXX_FLAGS_INIT "-mcpu=cortex-a55 -DEGL_NO_X11 -DMESA_EGL_NO_X11_HEADERS -DOGRE_EGL_ARKOS")
set(CMAKE_EXE_LINKER_FLAGS_INIT
    "-static-libstdc++ -static-libgcc -L/opt/tl-sysroot/usr/lib/aarch64-linux-gnu -L/opt/tl-sysroot/lib/aarch64-linux-gnu -Wl,--as-needed -Wl,-rpath-link,/opt/tl-sysroot/usr/lib/aarch64-linux-gnu -Wl,-rpath-link,/opt/tl-sysroot/lib/aarch64-linux-gnu")

set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)

set(ENV{PKG_CONFIG_SYSROOT_DIR} /opt/tl-sysroot)
set(ENV{PKG_CONFIG_LIBDIR} "/opt/tl-sysroot/usr/lib/aarch64-linux-gnu/pkgconfig:/opt/tl-sysroot/usr/share/pkgconfig:/opt/tl-sysroot/usr/lib/pkgconfig")
set(ENV{PKG_CONFIG_PATH} "")
