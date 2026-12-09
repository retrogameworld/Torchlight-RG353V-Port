// The ArkOS port's composed frame (docs/PERF.md, stage 2.1): the 3D scene drawn into
// a texture at `tl::perf::render_scale()` of the window, then stretched over the window (bilinear)
// by one full-screen quad in a scene manager of its own, whose viewport draws the interface. So the
// HUD, the menus and their text stay at the window's 640x480 while the world costs a fraction of
// the pixels. At render_scale 1 (the default) nothing of this exists: the world camera draws
// straight into the window, as before.
//
// The window's viewports while composing:
//   z 0    the present quad (the scene texture) and every overlay   (this file)
//   z 2    the minimap / automap, over it, at full resolution       (automap.cpp, unchanged)
//   z 100  brightness and contrast over the whole frame             (display_gamma.cpp, unchanged)
// The scene texture is not auto-updated: the window's pre-update draws it, so it follows the
// projector maps (render textures OGRE updates before any window) exactly as the window's own
// view did, and is drawn once a presented frame.
#pragma once

#if defined(TL_PLATFORM_ARKOS)

#include <OgreRenderQueue.h>

namespace Ogre {
class Camera;
class RenderWindow;
class Root;
class Viewport;
}  // namespace Ogre

namespace tl::render::frame_composer {

/// The viewport the world camera draws into. With `scale` below 1, the scene texture's (the
/// window's size times `scale`) and the window's z-order 0 becomes the present viewport; at 1, the
/// window's own z-order 0, made as `Renderer::init` always made it. `queue_rules`: the world
/// scene's render-queue listener, put on the present scene's queue too, as the overlays were
/// queued through it when they were drawn in the world's scene.
Ogre::Viewport* create(Ogre::Root* root, Ogre::RenderWindow* window, Ogre::Camera* camera,
                       float scale, Ogre::RenderQueue::RenderableListener* queue_rules);

/// The window's z-order-0 viewport while the scene is composed; null when it is not.
Ogre::Viewport* present_viewport();

/// True while the scene is drawn into the texture.
bool active();

/// Before Root goes (every `Renderer::shutdown`, `restart()`'s included): the texture, the present
/// scene and the window's viewport. Nothing when nothing was made.
void destroy();

}  // namespace tl::render::frame_composer

#endif
