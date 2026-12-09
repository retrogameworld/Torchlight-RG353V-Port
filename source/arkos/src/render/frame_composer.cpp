#include "render/frame_composer.h"

#include "core/perf_tuning.h"

#if defined(TL_PLATFORM_ARKOS)

#include <algorithm>
#include <chrono>
#include <cmath>

#include <OgreCamera.h>
#include <OgreHardwarePixelBuffer.h>
#include <OgreManualObject.h>
#include <OgreMaterialManager.h>
#include <OgreOverlaySystem.h>
#include <OgrePass.h>
#include <OgreRenderTargetListener.h>
#include <OgreRenderTexture.h>
#include <OgreRenderWindow.h>
#include <OgreRoot.h>
#include <OgreSceneManager.h>
#include <OgreSceneNode.h>
#include <OgreTechnique.h>
#include <OgreTextureManager.h>
#include <OgreTextureUnitState.h>
#include <OgreViewport.h>

#include "core/log.h"

#include <GLES2/gl2.h>

extern "C" void tl_arkos_flush_present();      // platform_frame.cpp
extern "C" void tl_arkos_defer_present(int on);  // platform_frame.cpp

namespace tl::render::frame_composer {

namespace {

constexpr const char* kTextureName = "tl/scene_rtt";
constexpr const char* kMaterialName = "tl/scene_present";
constexpr const char* kCameraName = "tl/present/camera";
/// The window's first viewport: `fit_camera_to_window` reads its size, the frame timers call it
/// the view.
constexpr int kPresentZOrder = 0;

/// Everything the composed frame holds. Heap-made by create() and deleted by destroy() only, so
/// a process that ends without a shutdown never runs a texture's destructor after Root's.
struct Composer final : Ogre::RenderTargetListener {
    Ogre::Root* root = nullptr;
    Ogre::RenderWindow* window = nullptr;
    Ogre::Camera* world_camera = nullptr;

    Ogre::TexturePtr texture;
    Ogre::RenderTexture* target = nullptr;
    Ogre::Viewport* scene_view = nullptr;

    Ogre::SceneManager* present_scene = nullptr;
    Ogre::Viewport* present_view = nullptr;
    /// The OverlaySystem as last registered on the present scene (it is the HUD's, hud.cpp).
    Ogre::RenderQueueListener* overlays = nullptr;

    std::chrono::steady_clock::time_point next_log{};

    // PORT (ArkOS): the scene texture drawn as the window's frame starts.
    void preRenderTargetUpdate(const Ogre::RenderTargetEvent&) override;

    void follow_overlay_system();
    void follow_world_scene();
    void log_scene_stats();
};

Composer* g_composer = nullptr;

/// Each texture unit of every technique: the generator's copies (RTSS) carry their own.
template <typename Fn>
void for_each_unit(const Ogre::MaterialPtr& material, Fn&& fn) {
    if (!material) return;
    for (Ogre::Technique* technique : material->getTechniques()) {
        for (Ogre::Pass* pass : technique->getPasses()) {
            for (Ogre::TextureUnitState* unit : pass->getTextureUnitStates()) fn(unit);
        }
    }
}

/// The present quad's material: the scene texture, unlit, bilinear and clamped, no depth. The
/// window's viewport draws with the shader generator's scheme, so the material is the codebase's
/// usual one (display_gamma.cpp, the HUD's): RTSS writes its GLSL ES (`ShaderResolver`), and it
/// goes into the shader cache with everything else.
Ogre::MaterialPtr present_material(const Ogre::TexturePtr& texture) {
    auto& materials = Ogre::MaterialManager::getSingleton();
    Ogre::MaterialPtr material = materials.getByName(kMaterialName, Ogre::RGN_INTERNAL);
    if (!material) {
        material = materials.create(kMaterialName, Ogre::RGN_INTERNAL);
        Ogre::Pass* pass = material->getTechnique(0)->getPass(0);
        pass->setLightingEnabled(false);
        pass->setDepthCheckEnabled(false);
        pass->setDepthWriteEnabled(false);
        pass->setCullingMode(Ogre::CULL_NONE);
        pass->setFog(true, Ogre::FOG_NONE);
        pass->createTextureUnitState();
    }
    for_each_unit(material, [&texture](Ogre::TextureUnitState* unit) {
        unit->setTexture(texture);
        unit->setTextureAddressingMode(Ogre::TextureUnitState::TAM_CLAMP);
        // No mip levels on a render texture: plain bilinear.
        unit->setTextureFiltering(Ogre::FO_LINEAR, Ogre::FO_LINEAR, Ogre::FO_NONE);
        unit->setTextureAnisotropy(1);
    });
    return material;
}

/// Corners in clip space, the texture's top row at the top: OGRE renders a GL render texture
/// flipped, so a texture coordinate of v = 0 is the top of the scene (as a compositor's quad).
Ogre::ManualObject* present_quad(Ogre::SceneManager* scene) {
    Ogre::ManualObject* quad = scene->createManualObject();
    quad->setUseIdentityProjection(true);
    quad->setUseIdentityView(true);
    quad->setQueryFlags(0);
    // Before the overlays (RENDER_QUEUE_OVERLAY), which the same viewport draws over it.
    quad->setRenderQueueGroup(static_cast<Ogre::uint8>(Ogre::RENDER_QUEUE_BACKGROUND));
    quad->begin(kMaterialName, Ogre::RenderOperation::OT_TRIANGLE_STRIP, Ogre::RGN_INTERNAL);
    quad->position(-1.0f, 1.0f, 0.0f);
    quad->textureCoord(0.0f, 0.0f);
    quad->position(-1.0f, -1.0f, 0.0f);
    quad->textureCoord(0.0f, 1.0f);
    quad->position(1.0f, 1.0f, 0.0f);
    quad->textureCoord(1.0f, 0.0f);
    quad->position(1.0f, -1.0f, 0.0f);
    quad->textureCoord(1.0f, 1.0f);
    quad->end();
    quad->setBoundingBox(Ogre::AxisAlignedBox::BOX_INFINITE);
    scene->getRootSceneNode()->attachObject(quad);
    return quad;
}

unsigned scaled(unsigned size, float scale) {
    const long n = std::lround(static_cast<double>(size) * static_cast<double>(scale));
    return static_cast<unsigned>(std::max(1L, n));
}

void Composer::follow_overlay_system() {
    // The HUD makes the interface's OverlaySystem after the viewports (create_interface()) and
    // makes it again whenever it is made again (Hud::create). Only a pointer is compared and
    // dropped here, never followed: an old one may already be deleted.
    Ogre::RenderQueueListener* system = Ogre::OverlaySystem::getSingletonPtr();
    if (system == overlays) return;
    if (overlays != nullptr) present_scene->removeRenderQueueListener(overlays);
    if (system != nullptr) present_scene->addRenderQueueListener(system);
    overlays = system;
}

void Composer::follow_world_scene() {
    // The overlays' shaders are the shader generator's, made while the world's scene is the only
    // one it knows (renderer.cpp, addSceneManager): their fog mode is the world's, baked in
    // (FFPFog, synchronised with the generator's active scene manager) wherever a pass does not
    // override it, and the HUD's and the menus' passes do not. The fog's numbers are uniforms
    // OGRE takes from the scene manager drawing the pass (SceneManager::_setPass ->
    // AutoParamDataSource::setFog). A new scene manager's (no fog, start = end = 0, white) make
    // linear fog's factor 0: every overlay pixel the fog colour, a white shape with the texture's
    // alpha. The world's own numbers keep an overlay (depth 0) in front of the fog's start, as
    // they did when the world's scene drew the overlays; its ambient for the same reason.
    // Copied each frame: `apply_environment` sets them per level.
    Ogre::SceneManager* world = world_camera->getSceneManager();
    if (world == nullptr) return;
    present_scene->setFog(world->getFogMode(), world->getFogColour(), world->getFogDensity(),
                          world->getFogStart(), world->getFogEnd());
    present_scene->setAmbientLight(world->getAmbientLight());
}

void Composer::log_scene_stats() {
    // The game's own per-frame line reads the window's statistics, which now hold the present
    // quad and the interface only; the world's batches are the texture's.
    const auto now = std::chrono::steady_clock::now();
    if (now < next_log) return;
    next_log = now + std::chrono::seconds(5);
    const Ogre::RenderTarget::FrameStats& drawn = target->getStatistics();
    TL_LOG_INFO("  frame composer: scene %ux%u, %zu batches, %zu triangles", target->getWidth(),
                target->getHeight(), drawn.batchCount, drawn.triangleCount);
}

void Composer::preRenderTargetUpdate(const Ogre::RenderTargetEvent&) {
    // The last frame's held swap (tl_arkos_defer_present): out now, before the window's framebuffer is
    // touched; the GPU has had this frame's input, update and render-texture passes to finish it.
    tl_arkos_flush_present();
    if (target == nullptr || scene_view == nullptr || present_view == nullptr) return;
    follow_overlay_system();
    follow_world_scene();
    // The level's fog colour, which `apply_environment` (renderer_level.cpp) sets on the window's
    // viewports: the present viewport is the one it reaches.
    scene_view->setBackgroundColour(present_view->getBackgroundColour());
    // Here rather than auto-updated: render textures made later (the light and shadow maps, per
    // level) are updated after one made earlier, and the scene samples them.
    // swap = true: with `scene_msaa` the target is a multisampled renderbuffer, and its swap is the
    // resolve (the blit into the texture the present quad samples); without MSAA it does nothing.
    target->update(true);
    glFlush();  // the GPU starts on the scene while the interface is issued
    log_scene_stats();
}

}  // namespace

Ogre::Viewport* create(Ogre::Root* root, Ogre::RenderWindow* window, Ogre::Camera* camera,
                       float scale, Ogre::RenderQueue::RenderableListener* queue_rules) {
    if (g_composer != nullptr) {
        // A Root that went without a shutdown: whatever it held went with it.
        TL_LOG_WARN("frame composer: left over from the last renderer; dropped");
        g_composer = nullptr;
    }
    const unsigned width = window->getWidth();
    const unsigned height = window->getHeight();
    if (!(scale < 1.0f) || root == nullptr || camera == nullptr || width == 0 || height == 0) {
        return window->addViewport(camera);
    }
    const unsigned scene_width = scaled(width, scale);
    const unsigned scene_height = scaled(height, scale);

    g_composer = new Composer();
    Composer& c = *g_composer;
    c.root = root;
    c.window = window;
    c.world_camera = camera;
    try {
        // The scene's own MSAA (`scene_msaa`, 4 by default): the window's FSAA only reaches the
        // interface and the stretched quad, so without it the scaled scene's edges crawl. OGRE draws
        // into a multisampled renderbuffer and resolves it into the texture (GLES 3 blit).
        const int samples = tl::perf::scene_msaa();
        c.texture = Ogre::TextureManager::getSingleton().createManual(
            kTextureName, Ogre::RGN_INTERNAL, Ogre::TEX_TYPE_2D, scene_width, scene_height, 0,
            Ogre::PF_BYTE_RGBA, Ogre::TU_RENDERTARGET, nullptr, false,
            static_cast<Ogre::uint>(samples > 1 ? samples : 0));
        c.target = c.texture->getBuffer()->getRenderTarget();
        c.target->setAutoUpdated(false);

        // Its own scene, as DisplayGamma's: the present viewport walks one quad and the
        // interface, not the level's graph. Not given to the shader generator: a scene without the
        // level's fog would flip its scheme every frame (RTSS synchronises with the scene drawn).
        // It takes the world's fog and ambient instead (follow_world_scene()).
        c.present_scene = root->createSceneManager();
        Ogre::Camera* present_camera = c.present_scene->createCamera(kCameraName);
        c.present_scene->getRootSceneNode()->createChildSceneNode()->attachObject(present_camera);
        present_material(c.texture);
        present_quad(c.present_scene);
        // The rules the overlays were queued under in the world's scene (compile_waiting_material
        // for a material the generator left uncompiled).
        if (queue_rules != nullptr) {
            c.present_scene->getRenderQueue()->setRenderableListener(queue_rules);
        }

        c.present_view = window->addViewport(present_camera, kPresentZOrder);
        c.present_view->setClearEveryFrame(true, Ogre::FBT_COLOUR | Ogre::FBT_DEPTH);
        c.present_view->setOverlaysEnabled(true);
        c.present_view->setSkiesEnabled(false);
        c.present_view->setShadowsEnabled(false);
        c.present_view->setMaterialScheme(Ogre::MSN_SHADERGEN);

        // The world's view as the window's was: Renderer::init gives it the mask, the scheme and
        // the background. The interface is the present viewport's.
        c.scene_view = c.target->addViewport(camera);
        c.scene_view->setOverlaysEnabled(false);
        c.follow_overlay_system();
        window->addListener(&c);
        tl_arkos_defer_present(tl::perf::pipeline() ? 1 : 0);
    } catch (const Ogre::Exception& e) {
        TL_LOG_WARN("frame composer: not made (%s); the scene draws at the window's size",
                    e.getDescription().c_str());
        destroy();
        return window->addViewport(camera);
    }
    TL_LOG_INFO("frame composer: the 3D scene at %ux%u (render_scale %.2f), the interface at %ux%u",
                scene_width, scene_height, static_cast<double>(scale), width, height);
    return c.scene_view;
}

Ogre::Viewport* present_viewport() {
    return g_composer != nullptr ? g_composer->present_view : nullptr;
}

bool active() { return g_composer != nullptr && g_composer->scene_view != nullptr; }

void destroy() {
    Composer* c = g_composer;
    if (c == nullptr) return;
    g_composer = nullptr;
    tl_arkos_defer_present(0);
    if (c->window != nullptr) c->window->removeListener(c);
    if (c->target != nullptr) c->target->removeAllViewports();
    // Its last viewport was the texture's, just deleted.
    if (c->world_camera != nullptr && c->world_camera->getViewport() == c->scene_view) {
        c->world_camera->_notifyViewport(nullptr);
    }
    // The window's viewport before its camera's scene, as DisplayGamma::destroy.
    if (c->window != nullptr && c->present_view != nullptr &&
        c->window->hasViewportWithZOrder(kPresentZOrder) &&
        c->window->getViewportByZOrder(kPresentZOrder) == c->present_view) {
        c->window->removeViewport(kPresentZOrder);
    }
    if (c->root != nullptr && c->present_scene != nullptr) {
        c->root->destroySceneManager(c->present_scene);
    }
    // The material stays (the shader generator's entry for it refers to it until the generator
    // goes); it lets go of the texture, which goes now, while the GL context is there.
    if (Ogre::MaterialManager::getSingletonPtr() != nullptr) {
        for_each_unit(Ogre::MaterialManager::getSingleton().getByName(kMaterialName,
                                                                      Ogre::RGN_INTERNAL),
                      [](Ogre::TextureUnitState* unit) { unit->setBlank(); });
    }
    if (c->texture && Ogre::TextureManager::getSingletonPtr() != nullptr) {
        Ogre::TextureManager::getSingleton().remove(c->texture);
    }
    c->texture.reset();
    delete c;
}

}  // namespace tl::render::frame_composer

#endif
