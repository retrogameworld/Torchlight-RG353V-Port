// ArkOS EGL window for OGRE, added by the Torchlight ArkOS port: SDL2's surface and context,
// adopted (see OgreArkOSEGLSupport.h).
#ifndef __ArkOSEGLWindow_H__
#define __ArkOSEGLWindow_H__

#include "OgreEGLWindow.h"
#include "OgreArkOSEGLSupport.h"

// Set by the program to its present function (SDL_GL_SwapWindow on its window). Without it the
// window swaps with eglSwapBuffers itself, which draws but never flips a KMS page.
extern "C" void (*ogre_arkos_present)(void);
// Set by the program to make SDL's context current again: a new Root (New Game restarts it) finds
// none current, because the old Root's context let go of it on its way out.
extern "C" void (*ogre_arkos_make_current)(void);

namespace Ogre {
    class _OgrePrivate ArkOSEGLWindow : public EGLWindow
    {
    protected:
        void resize(unsigned int width, unsigned int height) override;
        void windowMovedOrResized() override;
        void switchFullScreen(bool fullscreen) override {}

    public:
        ArkOSEGLWindow(ArkOSEGLSupport* glsupport);

        void create(const String& name, unsigned int width, unsigned int height,
                    bool fullScreen, const NameValuePairList* miscParams) override;
        void swapBuffers() override;
        void setVSyncEnabled(bool vsync) override;
    };
}

#endif
