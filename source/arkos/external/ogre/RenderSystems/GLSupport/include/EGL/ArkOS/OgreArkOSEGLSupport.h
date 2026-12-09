// ArkOS (RG353V and other KMS handhelds) EGL support for OGRE, added by the Torchlight ArkOS port.
//
// There is no window system: SDL2's KMSDRM video driver owns the screen (DRM, GBM, page flips)
// and makes the EGL display, surface and GLES context. The program creates SDL's window and
// context and makes it current before OGRE's Root makes its window; this support then takes the
// EGL display that is current, and the window (OgreArkOSEGLWindow) the surface and context.
// Presenting goes back through SDL (SDL_GL_SwapWindow), which is what flips the page.
#ifndef __ArkOSEGLSupport_H__
#define __ArkOSEGLSupport_H__

#include "OgreEGLSupport.h"

namespace Ogre {
    class _OgrePrivate ArkOSEGLSupport : public EGLSupport
    {
    public:
        explicit ArkOSEGLSupport(int profile);
        virtual ~ArkOSEGLSupport();

        // SDL owns the display: OGRE must not eglTerminate it.
        void stop() override;

        RenderWindow* newWindow(const String& name,
                                unsigned int width, unsigned int height,
                                bool fullScreen,
                                const NameValuePairList* miscParams = 0) override;
    };
}

#endif
