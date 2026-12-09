// ArkOS EGL window for OGRE, added by the Torchlight ArkOS port (see OgreArkOSEGLSupport.h).
#include "OgreRoot.h"
#include "OgreException.h"
#include "OgreLogManager.h"
#include "OgreStringConverter.h"
#include "OgreGLRenderSystemCommon.h"
#include "OgreViewport.h"

#include "OgreArkOSEGLSupport.h"
#include "OgreArkOSEGLWindow.h"
#include "OgreEGLContext.h"

extern "C" void (*ogre_arkos_present)(void) = nullptr;
extern "C" void (*ogre_arkos_make_current)(void) = nullptr;

namespace Ogre {

    ArkOSEGLWindow::ArkOSEGLWindow(ArkOSEGLSupport* glsupport)
        : EGLWindow(glsupport)
    {
    }

    void ArkOSEGLWindow::resize(unsigned int width, unsigned int height)
    {
        // The screen's mode is SDL's; nothing resizes here.
    }

    void ArkOSEGLWindow::windowMovedOrResized()
    {
        if (!mActive || !mEglSurface)
            return;
        EGLint qw = 0, qh = 0;
        eglQuerySurface(mEglDisplay, mEglSurface, EGL_WIDTH, &qw);
        eglQuerySurface(mEglDisplay, mEglSurface, EGL_HEIGHT, &qh);
        EGL_CHECK_ERROR
        if (qw > 0) mWidth = (unsigned int)qw;
        if (qh > 0) mHeight = (unsigned int)qh;
        for (auto& it : mViewportList)
            it.second->_updateDimensions();
    }

    void ArkOSEGLWindow::create(const String& name, uint width, uint height,
                                bool fullScreen, const NameValuePairList* miscParams)
    {
        mName = name;
        mLeft = 0;
        mTop = 0;
        mIsFullScreen = true;
        mIsExternalGLControl = false;

        if (eglGetCurrentContext() == nullptr && ogre_arkos_make_current)
            ogre_arkos_make_current();
        mEglDisplay = eglGetCurrentDisplay();
        mEglSurface = eglGetCurrentSurface(EGL_DRAW);
        ::EGLContext current = eglGetCurrentContext();
        if (mEglDisplay == EGL_NO_DISPLAY || mEglSurface == EGL_NO_SURFACE || current == nullptr)
        {
            OGRE_EXCEPT(Exception::ERR_RENDERINGAPI_ERROR,
                        "ArkOS: SDL's GL context is not current", "ArkOSEGLWindow::create");
        }

        // The config SDL chose, by its id.
        EGLint id = 0;
        eglQueryContext(mEglDisplay, current, EGL_CONFIG_ID, &id);
        EGLint attribs[] = {EGL_CONFIG_ID, id, EGL_NONE};
        EGLint found = 0;
        if (!eglChooseConfig(mEglDisplay, attribs, &mEglConfig, 1, &found) || found < 1)
        {
            OGRE_EXCEPT(Exception::ERR_RENDERINGAPI_ERROR,
                        "ArkOS: SDL's EGL config not found", "ArkOSEGLWindow::create");
        }

        mContext = createEGLContext(current);

        mWidth = width;
        mHeight = height;
        EGLint qw = 0, qh = 0;
        eglQuerySurface(mEglDisplay, mEglSurface, EGL_WIDTH, &qw);
        eglQuerySurface(mEglDisplay, mEglSurface, EGL_HEIGHT, &qh);
        if (qw > 0) mWidth = (unsigned int)qw;
        if (qh > 0) mHeight = (unsigned int)qh;
        LogManager::getSingleton().logMessage(
            "ArkOSEGLWindow: SDL's surface is " + StringConverter::toString(mWidth) + "x" +
            StringConverter::toString(mHeight) + ", config " + StringConverter::toString(id));

        finaliseWindow();
    }

    void ArkOSEGLWindow::swapBuffers()
    {
        if (mClosed)
            return;
        if (ogre_arkos_present)
            ogre_arkos_present();
        else
            eglSwapBuffers(mEglDisplay, mEglSurface);
    }

    void ArkOSEGLWindow::setVSyncEnabled(bool vsync)
    {
        // SDL_GL_SetSwapInterval is the program's (SDL keeps its own idea of the interval).
        mVSync = vsync;
    }
}
