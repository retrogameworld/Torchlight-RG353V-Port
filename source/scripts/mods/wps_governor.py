"""WP-D round 4 (PERF.md), ArkOS only: adaptive render trades behind a frame-budget governor.

core/wpd_r4_governor.h (overlay arkos-wip/wpd) measures the main thread's busy time each frame and
picks a level 0..3; level 0 (every calm scene, menus, cinematics, loading) renders exactly as before.
core/wpd_r4_switch.h: TL_WPD_OFF=1/all everything off, r4 this round, or a trade's tag.

  r4maps   level >= 1: the light map and the shadow map on alternate frames (each projector held
           where its map was drawn), when map_res left them every frame and TL_MAP_ALTERNATE is unset.
  r4outline level 3: the see-through (render-behind) outline only for units within
           TL_WPD_OUTLINE_DIST (8) of the hero; the hero and the pet always keep it.
  (r4minimap, r4shadow, r4parts: not done in this round; see the report.)
"""
from _modlib import edit

ARK = "#if defined(TL_PLATFORM_ARKOS)\n"

# ---------------------------------------------------------------- renderer_impl.h
I = "src/render/renderer_impl.h"
edit(I,
     '#include "render/gpu_timer.h"\n' + ARK + '#include "core/perf_tuning.h"\n#endif\n',
     '#include "render/gpu_timer.h"\n' + ARK + '#include "core/perf_tuning.h"\n'
     '#include "core/wpd_r4_governor.h"\n#include "core/wpd_r4_switch.h"\n#endif\n')
edit(I,
     "                owner->frame_phases.passes = &owner->gpu_timer;\n"
     "                owner->schedule_projector_maps();\n",
     "                owner->frame_phases.passes = &owner->gpu_timer;\n"
     "                owner->wpd_govern();  // PORT (ArkOS, wpd r4): this frame's trade level first\n"
     "                owner->schedule_projector_maps();\n")
edit(I,
     "        Ogre::Vector3 shadow_at = Ogre::Vector3::ZERO;\n"
     "    } projector_schedule;\n"
     "    void schedule_projector_maps();\n",
     "        Ogre::Vector3 shadow_at = Ogre::Vector3::ZERO;\n"
     "        /// PORT (ArkOS, wpd r4): TL_MAP_ALTERNATE was given (the governor leaves it alone), and\n"
     "        /// the governor has mode 0 drawing on alternate frames now (r4maps, level >= 1).\n"
     "        bool wpd_explicit = false;\n"
     "        bool wpd_engaged = false;\n"
     "    } projector_schedule;\n"
     "    void schedule_projector_maps();\n"
     "    /// PORT (ArkOS, wpd r4): the frame-budget governor's step (core/wpd_r4_governor.h), at\n"
     "    /// each frame's start, and the trades that follow its level outside the projector maps.\n"
     "    void wpd_govern();\n")

# r4outline: ViewRenderables drops the outline (not the body) of a far unit at level 3.
edit(I,
     "            render_behind_swap(rend, priority, technique, queue, *behind, gpu)) {\n"
     "            return true;\n",
     "            render_behind_swap(rend, priority, technique, queue, *behind, gpu)) {\n"
     + ARK +
     "            // PORT (ArkOS, wpd r4 'r4outline'): at governor level 3 a unit farther than\n"
     "            // TL_WPD_OUTLINE_DIST from the hero keeps its body (queued on 0x58 just above)\n"
     "            // but not its see-through outline; the hero and the pet always keep theirs.\n"
     "            if (wpd_outline_far2 > 0.0f && wpd_outline_dropped(rend)) return false;\n"
     "#endif\n"
     "            return true;\n")
edit(I,
     "    bool behind_in_play = false;\n};\n",
     "    bool behind_in_play = false;\n"
     + ARK +
     "    /// PORT (ArkOS, wpd r4): set each frame by Renderer::Impl::wpd_govern(); 0 = every\n"
     "    /// outline as before. The squared ground distance past which a unit loses it.\n"
     "    float wpd_outline_far2 = 0.0f;\n"
     "    const Ogre::SceneNode* wpd_hero = nullptr;\n"
     "    const Ogre::SceneNode* wpd_pet = nullptr;\n"
     "    bool wpd_outline_dropped(Ogre::Renderable* rend) const {\n"
     "        const auto* sub = dynamic_cast<const Ogre::SubEntity*>(rend);\n"
     "        if (sub == nullptr || wpd_hero == nullptr) return false;\n"
     "        const Ogre::SceneNode* node = sub->getParent()->getParentSceneNode();\n"
     "        if (node == nullptr || node == wpd_hero || node == wpd_pet) return false;\n"
     "        const Ogre::Vector3 d = node->_getDerivedPosition() - wpd_hero->_getDerivedPosition();\n"
     "        return d.x * d.x + d.z * d.z > wpd_outline_far2;\n"
     "    }\n"
     "#endif\n"
     "};\n")

# ---------------------------------------------------------------- renderer_level.cpp
L = "src/render/renderer_level.cpp"
edit(L,
     "            const int asked = std::atoi(env);\n"
     "            s.mode = asked < 0",
     "            const int asked = std::atoi(env);\n"
     "            s.wpd_explicit = true;\n"
     "            s.mode = asked < 0")
edit(L,
     "    if (s.mode == 0) return;\n"
     "    const bool odd = (++s.frame & 1u) != 0;\n"
     "    const bool draw_light = s.fresh || s.mode == 2 || odd;\n",
     "    int mode = s.mode;\n"
     "    // PORT (ArkOS, wpd r4 'r4maps'): while the frame is over budget (governor level >= 1) mode\n"
     "    // 0 runs as mode 1. Each turn on or off draws both maps that frame (fresh); off again, both\n"
     "    // targets are auto-updated as before and the projectors stay where aim_light_map() puts them.\n"
     "    if (mode == 0 && !s.wpd_explicit && tl::core::wpd_r4_maps()) {\n"
     "        const bool engage = tl::core::wpd_r4_level() >= 1;\n"
     "        if (engage != s.wpd_engaged) {\n"
     "            s.wpd_engaged = engage;\n"
     "            s.fresh = true;\n"
     "            if (!engage) {\n"
     "                if (Ogre::RenderTarget* target = light_map_target()) target->setAutoUpdated(true);\n"
     "                if (Ogre::RenderTarget* target = shadow_map_target()) target->setAutoUpdated(true);\n"
     "            }\n"
     "        }\n"
     "        if (engage) mode = 1;\n"
     "    }\n"
     "    if (mode == 0) return;\n"
     "    const bool odd = (++s.frame & 1u) != 0;\n"
     "    const bool draw_light = s.fresh || mode == 2 || odd;\n")
edit(L,
     ARK + "/// PORT (ArkOS speed work, PERF.md stage 1.2): at each frame's start (FrameClock), which\n",
     ARK + "/// PORT (ArkOS, wpd r4): the governor's step. Playing = a level is up (its light map made) and\n"
     "/// no title menu, loading screen, bag or vendor screen, or cinematic is up: anything else is\n"
     "/// level 0 at once. The level changes and a line every ~5 s go to the log.\n"
     "void Renderer::Impl::wpd_govern() {\n"
     "    static const int lock = tl::perf::frame_lock();\n"
     "    tl::core::WpdGovernor& governor = tl::core::wpd_r4_governor();\n"
     "    const bool playing = !config.headless && light_map_target() != nullptr &&\n"
     "                         !title_menu_running && !loading.visible() &&\n"
     "                         !inventory_menu.visible() && !ui_in_cinematic();\n"
     "    if (governor.step(lock, playing)) {\n"
     "        TL_LOG_INFO(\"wpd governor: level %d (busy ema %.1f ms, up %.1f, down %.1f)\",\n"
     "                    governor.level(), static_cast<double>(governor.ema_ms()),\n"
     "                    static_cast<double>(governor.up_ms()), static_cast<double>(governor.down_ms()));\n"
     "    }\n"
     "    // r4outline (level 3): far units lose the see-through outline (ViewRenderables).\n"
     "    static const bool outline_on = tl::core::wpd_r4_outline();\n"
     "    static const float outline_dist = tl::core::wpd_r4_outline_dist();\n"
     "    const bool cut = outline_on && playing && governor.level() >= 2 && subject_node != nullptr;\n"
     "    g_view_renderables.wpd_outline_far2 = cut ? outline_dist * outline_dist : 0.0f;\n"
     "    g_view_renderables.wpd_hero = cut ? subject_node : nullptr;\n"
     "    g_view_renderables.wpd_pet = cut ? pet_node : nullptr;\n"
     "    tl::core::WpdGovernor::Window window;\n"
     "    if (governor.take_window(window)) {\n"
     "        unsigned total = 0;\n"
     "        for (const unsigned n : window.frames_at) total += n;\n"
     "        const double share = total > 0 ? 100.0 / static_cast<double>(total) : 0.0;\n"
     "        TL_LOG_INFO(\"  wpd governor: busy %.2f ms a frame (%u sampled, %u late); level 0/1/2/3 \"\n"
     "                    \"%.0f%%/%.0f%%/%.0f%%/%.0f%% of %u frames; %u level changes%s\",\n"
     "                    window.samples > 0 ? window.busy_sum_ms / static_cast<double>(window.samples)\n"
     "                                       : 0.0,\n"
     "                    window.samples, window.late, window.frames_at[0] * share,\n"
     "                    window.frames_at[1] * share, window.frames_at[2] * share,\n"
     "                    window.frames_at[3] * share, total, window.changes,\n"
     "                    governor.forced() >= 0 ? \" (forced by TL_WPD_GOV)\" : \"\");\n"
     "    }\n"
     "}\n\n"
     "/// PORT (ArkOS speed work, PERF.md stage 1.2): at each frame's start (FrameClock), which\n")
