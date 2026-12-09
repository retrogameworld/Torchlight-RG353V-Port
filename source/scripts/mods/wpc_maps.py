"""WP-C (PERF.md stage 0.2 and 1.2), ArkOS only: the GPU timer on, and the projector maps cheaper.

Stage 0.2: render/gpu_timer.cpp's GL_EXT_disjoint_timer_query path (the Switch's) also on ArkOS, so the
fps block's "machine: ... gpu X ms a frame" and "gpu by pass:" lines appear. On the Mali tiler the view
is timed whole (a query edge inside a render pass may split it); TL_GPU_GROUPS=1 brings back the
per-queue-group split. GpuTimer::count_as() lets a later render texture (the 3D scene at render_scale,
a minimap texture) be counted as the view or the minimap, by the GPU timer and by FramePhases.

Stage 1.2: the light map at config.txt's map_res (default 512 = unchanged), the shadow map at
max(map_res, 384); both cleared whole (stencil too) and their depth and stencil discarded once drawn
(glInvalidateFramebuffer); with map_res below 512 they are drawn on alternate frames, each projector
moved only when its map is drawn (TL_MAP_ALTERNATE=0 every frame, 1 alternate, 2 the shadow map alone).
"""
from _modlib import edit

ARK = "#if defined(TL_PLATFORM_ARKOS)\n"

# ---------------------------------------------------------------- gpu_timer.h
H = "src/render/gpu_timer.h"
edit(H, "#include <initializer_list>\n#include <vector>\n",
     "#include <initializer_list>\n#include <utility>\n#include <vector>\n")
edit(H,
     "    /// One frame in this many is timed.\n    static constexpr unsigned kEvery = 30;\n",
     "    /// One frame in this many is timed.\n"
     + ARK +
     "    // PORT (ArkOS): odd, so that projector maps drawn on alternate frames\n"
     "    // (Renderer::Impl::schedule_projector_maps) are each in half the samples.\n"
     "    static constexpr unsigned kEvery = 31;\n"
     "#else\n"
     "    static constexpr unsigned kEvery = 30;\n"
     "#endif\n")
edit(H,
     "    bool dump_overlay_next = false;\n",
     "    bool dump_overlay_next = false;\n\n"
     + ARK +
     "    /// PORT (ArkOS speed work, PERF.md): a render texture of the port's own that stands for\n"
     "    /// one of the passes (the 3D scene drawn at render_scale counts as kView, a minimap\n"
     "    /// texture as kMinimap): its viewports are timed and their batches counted as that pass,\n"
     "    /// and FramePhases splits the CPU's cull and draw calls the same way. The listener goes\n"
     "    /// on at once; forget() before the target is destroyed (stop() forgets them all).\n"
     "    void count_as(Ogre::RenderTarget* target, Pass pass);\n"
     "    void forget(Ogre::RenderTarget* target);\n"
     "    /// The pass count_as() gave a target, or -1.\n"
     "    int counted_pass(const Ogre::RenderTarget* target) const;\n"
     "#endif\n")
edit(H,
     "    unsigned batch_frames_ = 0;\n};\n",
     "    unsigned batch_frames_ = 0;\n"
     + ARK +
     "    std::vector<std::pair<Ogre::RenderTarget*, int>> counted_;  ///< count_as()\n"
     "#endif\n"
     "};\n")

# ---------------------------------------------------------------- gpu_timer.cpp
C = "src/render/gpu_timer.cpp"
edit(C, "#if defined(TL_PLATFORM_SWITCH)\n#include <EGL/egl.h>",
     "#if defined(TL_PLATFORM_SWITCH) || defined(TL_PLATFORM_ARKOS)\n#include <EGL/egl.h>")
edit(C, "    ++batch_frames_;\n#if defined(TL_PLATFORM_SWITCH)\n",
     "    ++batch_frames_;\n#if defined(TL_PLATFORM_SWITCH) || defined(TL_PLATFORM_ARKOS)\n")
edit(C, "#if defined(TL_PLATFORM_SWITCH)\nnamespace {\n\nPFNGLGENQUERIESEXTPROC",
     "#if defined(TL_PLATFORM_SWITCH) || defined(TL_PLATFORM_ARKOS)\nnamespace {\n\nPFNGLGENQUERIESEXTPROC")
# The view whole on the tiler, unless asked.
edit(C,
     "/// Lists what the interface queue draws, in order (`TL_OVERLAY_DUMP` set):",
     "/// Whether the view's time is split by render queue group. PORT (ArkOS): not unless\n"
     "/// `TL_GPU_GROUPS` is set. On the Mali tiler a timer query that begins or ends inside a\n"
     "/// render pass may make the driver split the pass (a flush, the tiles stored and loaded\n"
     "/// again), which would slow the very frames that are timed; one query a viewport keeps to the\n"
     "/// pass edges the frame has anyway.\n"
     "bool split_view_groups() {\n"
     + ARK +
     "    static const bool split = std::getenv(\"TL_GPU_GROUPS\") != nullptr;\n"
     "    return split;\n"
     "#else\n"
     "    return true;\n"
     "#endif\n"
     "}\n\n"
     "/// Lists what the interface queue draws, in order (`TL_OVERLAY_DUMP` set):")
edit(C,
     "    current_pass_ = pass_of(evt.source);\n"
     "    begin_timing(current_pass_, current_pass_ == kView ? kGapStart : -1);\n",
     "    current_pass_ = pass_of(evt.source);\n"
     + ARK +
     "    if (const int counted = counted_pass(evt.source->getTarget()); counted >= 0) {\n"
     "        current_pass_ = counted;\n"
     "    }\n"
     "#endif\n"
     "    begin_timing(current_pass_,\n"
     "                 current_pass_ == kView && split_view_groups() ? kGapStart : -1);\n")
edit(C,
     "    end_timing();\n    begin_timing(kView, queue);\n}\n",
     "    if (!split_view_groups()) return;\n    end_timing();\n    begin_timing(kView, queue);\n}\n")
edit(C,
     "    end_timing();\n    begin_timing(kView, kGapBetween);\n}\n",
     "    if (!split_view_groups()) return;\n    end_timing();\n    begin_timing(kView, kGapBetween);\n}\n")
edit(C,
     "void GpuTimer::preViewportUpdate(const Ogre::RenderTargetViewportEvent& evt) {",
     ARK +
     "void GpuTimer::count_as(Ogre::RenderTarget* target, Pass pass) {\n"
     "    if (target == nullptr) return;\n"
     "    forget(target);\n"
     "    counted_.emplace_back(target, static_cast<int>(pass));\n"
     "    target->addListener(this);\n"
     "}\n\n"
     "void GpuTimer::forget(Ogre::RenderTarget* target) {\n"
     "    target->removeListener(this);\n"
     "    for (auto it = counted_.begin(); it != counted_.end(); ++it) {\n"
     "        if (it->first == target) {\n"
     "            counted_.erase(it);\n"
     "            return;\n"
     "        }\n"
     "    }\n"
     "}\n\n"
     "int GpuTimer::counted_pass(const Ogre::RenderTarget* target) const {\n"
     "    for (const auto& entry : counted_) {\n"
     "        if (entry.first == target) return entry.second;\n"
     "    }\n"
     "    return -1;\n"
     "}\n"
     "#endif\n\n"
     "void GpuTimer::preViewportUpdate(const Ogre::RenderTargetViewportEvent& evt) {")
edit(C,
     "    if (scene != nullptr) scene->removeRenderQueueListener(this);\n"
     "    scene_ = nullptr;\n"
     "    if (usable_) {\n",
     "    if (scene != nullptr) scene->removeRenderQueueListener(this);\n"
     "    scene_ = nullptr;\n"
     + ARK +
     "    for (const auto& entry : counted_) entry.first->removeListener(this);\n"
     "    counted_.clear();\n"
     "#endif\n"
     "    if (usable_) {\n")

# ---------------------------------------------------------------- renderer_impl.h
I = "src/render/renderer_impl.h"
edit(I, '#include "render/gpu_timer.h"\n',
     '#include "render/gpu_timer.h"\n' + ARK + '#include "core/perf_tuning.h"\n#endif\n')
# FramePhases: a texture counted as the view or the minimap (GpuTimer::count_as) is split as one.
edit(I,
     "        int classify(const Ogre::Viewport* viewport) const {\n"
     "            return viewport == nullptr",
     ARK +
     "        /// PORT (ArkOS): the GPU timer's count_as() targets (set at each frame's start).\n"
     "        const GpuTimer* passes = nullptr;\n"
     "#endif\n"
     "        int classify(const Ogre::Viewport* viewport) const {\n"
     + ARK +
     "            if (viewport != nullptr && passes != nullptr) {\n"
     "                const int pass = passes->counted_pass(viewport->getTarget());\n"
     "                if (pass == GpuTimer::kView) return kView;\n"
     "                if (pass == GpuTimer::kMinimap) return kMinimap;\n"
     "                if (pass >= 0) return kTexture;\n"
     "            }\n"
     "#endif\n"
     "            return viewport == nullptr")
edit(I,
     "            if (owner != nullptr) owner->frame_phases.start_frame();\n",
     "            if (owner != nullptr) owner->frame_phases.start_frame();\n"
     + ARK +
     "            if (owner != nullptr) {\n"
     "                owner->frame_phases.passes = &owner->gpu_timer;\n"
     "                owner->schedule_projector_maps();\n"
     "            }\n"
     "#endif\n")
edit(I,
     "    /// The GPU's own time over a sampled frame and its passes, for the fps line.\n"
     "    GpuTimer gpu_timer;\n",
     "    /// The GPU's own time over a sampled frame and its passes, for the fps line.\n"
     "    GpuTimer gpu_timer;\n"
     + ARK +
     "    /// PORT (ArkOS speed work, PERF.md stage 1.2): which projector maps are drawn this frame\n"
     "    /// (schedule_projector_maps()), and where each projector was when its map was last drawn.\n"
     "    struct ProjectorSchedule {\n"
     "        int mode = -1;  ///< -1 not read yet; 0 every frame; 1 alternate; 2 the shadow map alone\n"
     "        unsigned frame = 0;\n"
     "        bool fresh = true;  ///< both at the next frame (a level's setup)\n"
     "        Ogre::Vector3 light_at = Ogre::Vector3::ZERO;\n"
     "        Ogre::Vector3 shadow_at = Ogre::Vector3::ZERO;\n"
     "    } projector_schedule;\n"
     "    void schedule_projector_maps();\n"
     "#endif\n")
edit(I,
     "constexpr unsigned kLightMapResolution = 512;\n",
     "constexpr unsigned kLightMapResolution = 512;\n"
     + ARK +
     "/// PORT (ArkOS speed work, PERF.md stage 1.2): config.txt's `map_res` (128-512, default 512),\n"
     "/// read when the map is made (never at static initialisation: config.txt is read once).\n"
     "inline unsigned light_map_resolution() { return static_cast<unsigned>(tl::perf::map_res()); }\n"
     "#else\n"
     "constexpr unsigned light_map_resolution() { return kLightMapResolution; }\n"
     "#endif\n")
edit(I,
     "constexpr unsigned kShadowMapResolution = kLightMapResolution;\n",
     "constexpr unsigned kShadowMapResolution = kLightMapResolution;\n"
     + ARK +
     "/// PORT (ArkOS): the shadow map follows `map_res` down to 384 only. It covers 16 world units\n"
     "/// to the light map's 48 and holds the casters' hard-edged silhouettes: at 384 it still has\n"
     "/// ~24 texels a unit, about one per pixel of the 640x480 view (35 degrees at 28.5: ~27 pixels\n"
     "/// a unit), where the light map's soft pools stand 256 (5 texels a unit, magnified anyway).\n"
     "constexpr unsigned kShadowMapMinResolution = 384;\n"
     "inline unsigned shadow_map_resolution() {\n"
     "    const unsigned res = light_map_resolution();\n"
     "    return res > kShadowMapMinResolution ? res : kShadowMapMinResolution;\n"
     "}\n"
     "#else\n"
     "constexpr unsigned shadow_map_resolution() { return kShadowMapResolution; }\n"
     "#endif\n")
edit(I,
     "/// What the light map queues: `CGameClient::renderableQueued`\n",
     ARK +
     "/// PORT (ArkOS speed work, PERF.md stage 1.2): a projector map's depth and stencil discarded\n"
     "/// (glInvalidateFramebuffer) once it is drawn, so the tiler never writes them out. Only an\n"
     "/// application frame buffer is touched (render/depth_buffer.cpp).\n"
     "void discard_map_depth();\n"
     "#endif\n\n"
     "/// What the light map queues: `CGameClient::renderableQueued`\n")
DISCARD = (ARK +
           "    // PORT (ArkOS speed work): the map's depth and stencil are dead once it is drawn;\n"
           "    // dropped here, its frame buffer still bound and before the GPU timer's query ends.\n"
           "    void postViewportUpdate(const Ogre::RenderTargetViewportEvent&) override {\n"
           "        discard_map_depth();\n"
           "    }\n"
           "#endif\n\n")
edit(I,
     "    void postRenderTargetUpdate(const Ogre::RenderTargetEvent&) override {\n"
     "        scene_->getRenderQueue()->setRenderableListener(view_);\n"
     "        if (Ogre::SceneNode* parent = quads_->getParentSceneNode()) parent->removeChild(quads_);\n",
     DISCARD +
     "    void postRenderTargetUpdate(const Ogre::RenderTargetEvent&) override {\n"
     "        scene_->getRenderQueue()->setRenderableListener(view_);\n"
     "        if (Ogre::SceneNode* parent = quads_->getParentSceneNode()) parent->removeChild(quads_);\n")
edit(I,
     "    void postRenderTargetUpdate(const Ogre::RenderTargetEvent&) override {\n"
     "        scene_->getRenderQueue()->setRenderableListener(view_);\n"
     "        if (Ogre::SceneNode* parent = quad_->getParentSceneNode()) parent->removeChild(quad_);\n",
     DISCARD +
     "    void postRenderTargetUpdate(const Ogre::RenderTargetEvent&) override {\n"
     "        scene_->getRenderQueue()->setRenderableListener(view_);\n"
     "        if (Ogre::SceneNode* parent = quad_->getParentSceneNode()) parent->removeChild(quad_);\n")

# ---------------------------------------------------------------- renderer_level.cpp
L = "src/render/renderer_level.cpp"
edit(L, "Ogre::TEX_TYPE_2D, kLightMapResolution,\n            kLightMapResolution, 0,",
     "Ogre::TEX_TYPE_2D, light_map_resolution(),\n            light_map_resolution(), 0,")
edit(L, "        kLightMapResolution, kLightMapResolution, static_cast<double>(r * 255.0f),",
     "        light_map_resolution(), light_map_resolution(), static_cast<double>(r * 255.0f),")
edit(L, "Ogre::TEX_TYPE_2D, kShadowMapResolution,\n            kShadowMapResolution, 0,",
     "Ogre::TEX_TYPE_2D, shadow_map_resolution(),\n            shadow_map_resolution(), 0,")
edit(L, 'TL_LOG_INFO("  shadow map %ux%u: %s, SHADOWFADE %s", kShadowMapResolution, kShadowMapResolution,',
     'TL_LOG_INFO("  shadow map %ux%u: %s, SHADOWFADE %s", shadow_map_resolution(),\n'
     '                shadow_map_resolution(),')
edit(L, "        map.viewport->setClearEveryFrame(true);\n",
     ARK +
     "        // PORT (ArkOS speed work): the stencil cleared too, so the tiler starts the pass with\n"
     "        // nothing to load (depth and stencil are discarded at its end, discard_map_depth()).\n"
     "        map.viewport->setClearEveryFrame(true, static_cast<unsigned>(Ogre::FBT_COLOUR) |\n"
     "                                                   Ogre::FBT_DEPTH | Ogre::FBT_STENCIL);\n"
     "#else\n"
     "        map.viewport->setClearEveryFrame(true);\n"
     "#endif\n", count=2)
edit(L, "    // CLevelTemplateData::load:\n",
     ARK + "    projector_schedule.fresh = true;  // drawn at the next frame, whatever the turn\n#endif\n\n"
     "    // CLevelTemplateData::load:\n")
edit(L, "    set_light_map_texture(map.background_material,\n",
     ARK + "    projector_schedule.fresh = true;\n#endif\n"
     "    set_light_map_texture(map.background_material,\n")
edit(L,
     "/// The shadow map, made once per scene as CGameClient::CGameClient\n",
     ARK +
     "/// PORT (ArkOS speed work, PERF.md stage 1.2): at each frame's start (FrameClock), which\n"
     "/// projector maps OGRE redraws this frame. `TL_MAP_ALTERNATE` 0 draws both every frame, 1 one\n"
     "/// of them a frame in turn, 2 the light map every frame and the shadow map every other;\n"
     "/// unset, they take turns when `map_res` is below 512 (the default 512 keeps every frame).\n"
     "/// aim_light_map() moves both projectors every frame; the one not drawn is put back where its\n"
     "/// map was drawn from, so the scenery projects the map as it was drawn (moving it without the\n"
     "/// map would make the pools and shadows swim with the camera). A level's setup draws both.\n"
     "void Renderer::Impl::schedule_projector_maps() {\n"
     "    ProjectorSchedule& s = projector_schedule;\n"
     "    if (s.mode < 0) {\n"
     "        const char* env = std::getenv(\"TL_MAP_ALTERNATE\");\n"
     "        if (env != nullptr && *env != '\\0') {\n"
     "            const int asked = std::atoi(env);\n"
     "            s.mode = asked < 0 ? 0 : asked > 2 ? 2 : asked;\n"
     "        } else {\n"
     "            s.mode = tl::perf::map_res() < 512 ? 1 : 0;\n"
     "        }\n"
     "        TL_LOG_INFO(\"projector maps: light %ux%u, shadow %ux%u, %s\", light_map_resolution(),\n"
     "                    light_map_resolution(), shadow_map_resolution(), shadow_map_resolution(),\n"
     "                    s.mode == 0   ? \"both drawn every frame\"\n"
     "                    : s.mode == 1 ? \"drawn on alternate frames\"\n"
     "                                  : \"the shadow map on alternate frames\");\n"
     "    }\n"
     "    if (s.mode == 0) return;\n"
     "    const bool odd = (++s.frame & 1u) != 0;\n"
     "    const bool draw_light = s.fresh || s.mode == 2 || odd;\n"
     "    const bool draw_shadow = s.fresh || !odd;\n"
     "    s.fresh = false;\n"
     "    if (Ogre::RenderTarget* target = light_map_target();\n"
     "        target != nullptr && light_map.camera_node != nullptr) {\n"
     "        target->setAutoUpdated(draw_light);\n"
     "        if (draw_light) {\n"
     "            s.light_at = light_map.camera_node->getPosition();\n"
     "        } else {\n"
     "            light_map.camera_node->setPosition(s.light_at);\n"
     "        }\n"
     "    }\n"
     "    if (Ogre::RenderTarget* target = shadow_map_target();\n"
     "        target != nullptr && shadow_map.camera_node != nullptr) {\n"
     "        target->setAutoUpdated(draw_shadow);\n"
     "        if (draw_shadow) {\n"
     "            s.shadow_at = shadow_map.camera_node->getPosition();\n"
     "        } else {\n"
     "            shadow_map.camera_node->setPosition(s.shadow_at);\n"
     "        }\n"
     "    }\n"
     "}\n"
     "#endif\n\n"
     "/// The shadow map, made once per scene as CGameClient::CGameClient\n")

# ---------------------------------------------------------------- depth_buffer.cpp
D = "src/render/depth_buffer.cpp"
edit(D, "#include <cmath>\n",
     "#include <cmath>\n\n"
     + ARK +
     "#include <EGL/egl.h>\n#include <GLES2/gl2.h>\n#include <GLES2/gl2ext.h>\n\n#include <cstring>\n"
     "#endif\n")
edit(D, "}  // namespace tl::render\n",
     ARK +
     "namespace renderer_detail {\n\n"
     "// PORT (ArkOS speed work, PERF.md stage 1.2): see renderer_impl.h. glInvalidateFramebuffer on a\n"
     "// GLES 3 context, else GL_EXT_discard_framebuffer's glDiscardFramebufferEXT (the same call for\n"
     "// a frame buffer object), else nothing; chosen once, with the map's context current.\n"
     "void discard_map_depth() {\n"
     "    static const PFNGLDISCARDFRAMEBUFFEREXTPROC discard = [] {\n"
     "        const char* version = reinterpret_cast<const char*>(glGetString(GL_VERSION));\n"
     "        const char* extensions = reinterpret_cast<const char*>(glGetString(GL_EXTENSIONS));\n"
     "        PFNGLDISCARDFRAMEBUFFEREXTPROC fn = nullptr;\n"
     "        const char* how = \"kept\";\n"
     "        if (version != nullptr && std::strncmp(version, \"OpenGL ES 3\", 11) == 0) {\n"
     "            fn = reinterpret_cast<PFNGLDISCARDFRAMEBUFFEREXTPROC>(\n"
     "                eglGetProcAddress(\"glInvalidateFramebuffer\"));\n"
     "            how = \"invalidated (glInvalidateFramebuffer)\";\n"
     "        }\n"
     "        if (fn == nullptr && extensions != nullptr &&\n"
     "            std::strstr(extensions, \"GL_EXT_discard_framebuffer\") != nullptr) {\n"
     "            fn = reinterpret_cast<PFNGLDISCARDFRAMEBUFFEREXTPROC>(\n"
     "                eglGetProcAddress(\"glDiscardFramebufferEXT\"));\n"
     "            how = \"discarded (glDiscardFramebufferEXT)\";\n"
     "        }\n"
     "        TL_LOG_INFO(\"projector maps: depth and stencil %s after each draw (%s)\",\n"
     "                    fn != nullptr ? how : \"kept\", version != nullptr ? version : \"no version\");\n"
     "        return fn;\n"
     "    }();\n"
     "    if (discard == nullptr) return;\n"
     "    // The map's own frame buffer, never the window's (0, whose names differ).\n"
     "    GLint bound = 0;\n"
     "    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &bound);\n"
     "    if (bound == 0) return;\n"
     "    static const GLenum kAttachments[] = {GL_DEPTH_ATTACHMENT, GL_STENCIL_ATTACHMENT};\n"
     "    discard(GL_FRAMEBUFFER, 2, kAttachments);\n"
     "}\n\n"
     "}  // namespace renderer_detail\n"
     "#endif\n\n"
     "}  // namespace tl::render\n")
