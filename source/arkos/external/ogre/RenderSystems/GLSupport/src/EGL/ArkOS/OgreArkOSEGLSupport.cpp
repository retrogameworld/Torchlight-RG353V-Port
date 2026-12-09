// ArkOS EGL support for OGRE, added by the Torchlight ArkOS port (see the header).
#include "OgreException.h"
#include "OgreLogManager.h"
#include "OgreStringConverter.h"
#include "OgreRoot.h"

#include "OgreArkOSEGLSupport.h"
#include "OgreArkOSEGLWindow.h"
#include "OgreGLUtil.h"

namespace Ogre {

    GLNativeSupport* getGLSupport(int profile)
    {
        return new ArkOSEGLSupport(profile);
    }

    ArkOSEGLSupport::ArkOSEGLSupport(int profile) : EGLSupport(profile)
    {
        if (eglGetCurrentContext() == nullptr && ogre_arkos_make_current)
            ogre_arkos_make_current();
        mGLDisplay = eglGetCurrentDisplay();
        if (mGLDisplay == EGL_NO_DISPLAY)
        {
            OGRE_EXCEPT(Exception::ERR_RENDERINGAPI_ERROR,
                        "ArkOS: no current EGL display. Make SDL's GL context current before "
                        "OGRE's render system starts.",
                        "ArkOSEGLSupport::ArkOSEGLSupport");
        }
        mEGLMajor = 1;
        mEGLMinor = 4;
    }

    ArkOSEGLSupport::~ArkOSEGLSupport()
    {
    }

    void ArkOSEGLSupport::stop()
    {
    }

    RenderWindow* ArkOSEGLSupport::newWindow(const String& name, unsigned int width,
                                             unsigned int height, bool fullScreen,
                                             const NameValuePairList* miscParams)
    {
        ArkOSEGLWindow* window = new ArkOSEGLWindow(this);
        window->create(name, width, height, fullScreen, miscParams);
        return window;
    }
}
