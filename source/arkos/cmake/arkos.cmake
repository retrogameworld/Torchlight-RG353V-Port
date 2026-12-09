# ArkOS target configuration (RG353V and other RK3566 handhelds running ArkOS), added by the
# ArkOS port. Configured with -DTL_ARKOS=ON and the cross toolchain file (glibc 2.30 sysroot).
#
# The console's renderer: OGRE's GLES2 render system through RTSS, linked statically as on every
# target, on the device's Mali GLES driver. The screen, the GLES context, the pad and the window's
# events are SDL2's (the device's own libSDL2, KMSDRM); OGRE adopts SDL's context through its
# ArkOS EGL backend (external/ogre/RenderSystems/GLSupport/src/EGL/ArkOS).

set(TL_OGRE_BUILD_DIR "${CMAKE_SOURCE_DIR}/build-ogre-arkos"
    CACHE PATH "Directory containing the ArkOS build of OGRE")

if(EXISTS "${TL_OGRE_BUILD_DIR}/lib")
    set(TL_HAVE_OGRE TRUE)
else()
    set(TL_HAVE_OGRE FALSE)
    message(STATUS "No ArkOS OGRE at ${TL_OGRE_BUILD_DIR} - building without rendering.")
endif()

set(TL_OGRE_LIBS
    OgreMainStatic
    RenderSystem_GLES2Static
    OgreGLSupportStatic
    Codec_STBIStatic
    OgreRTShaderSystemStatic
    OgreOverlayStatic
)

function(tl_configure_platform target)
    target_compile_definitions(${target} PRIVATE TL_PLATFORM_ARKOS=1)

    if(NOT TL_HAVE_OGRE)
        return()
    endif()
    target_compile_definitions(${target} PRIVATE TL_HAVE_OGRE=1 OGRE_STATIC_LIB
        OGRE_EGL_ARKOS EGL_NO_X11 MESA_EGL_NO_X11_HEADERS)

    # RTShaderLib/ beside the program, as in the desktop's player folder.
    target_compile_definitions(${target} PRIVATE TL_OGRE_MEDIA_DIR=".")

    target_include_directories(${target} SYSTEM PRIVATE
        "${CMAKE_SOURCE_DIR}/external/ogre/Components/Overlay/include"
        "${CMAKE_SOURCE_DIR}/external/ogre/OgreMain/include"
        "${CMAKE_SOURCE_DIR}/external/ogre/RenderSystems/GLES2/include"
        "${CMAKE_SOURCE_DIR}/external/ogre/RenderSystems/GLSupport/include"
        "${CMAKE_SOURCE_DIR}/external/ogre/RenderSystems/GLSupport/include/EGL"
        "${CMAKE_SOURCE_DIR}/external/ogre/RenderSystems/GLSupport/include/EGL/ArkOS"
        "${CMAKE_SOURCE_DIR}/external/ogre/Components/RTShaderSystem/include"
        "${CMAKE_SOURCE_DIR}/external/ogre/PlugIns/STBICodec/include"
        "${TL_OGRE_BUILD_DIR}/include"
    )

    target_link_directories(${target} PRIVATE "${TL_OGRE_BUILD_DIR}/lib")
    target_link_libraries(${target} PRIVATE
        -Wl,--start-group ${TL_OGRE_LIBS} -Wl,--end-group
        freetype EGL GLESv2 z dl pthread)
    set_target_properties(${target} PROPERTIES SKIP_BUILD_RPATH ON)
endfunction()
