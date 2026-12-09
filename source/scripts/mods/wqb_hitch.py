"""wqb (diagnostics): the stutter log. A frame over 50 ms (the game's own "long frame" line, logs=1) also
says what it made for the first time: RTSS shader generation, GLSL compiles and links, GL programs taken
from the shader cache, and resource loads by type with the slowest by name. Counters only; no behaviour
change. ArkOS only."""
from _modlib import edit

O = "external/ogre/"
RES_CPP = O + "OgreMain/src/OgreResource.cpp"
PROG_CPP = O + "RenderSystems/GLES2/src/GLSLES/src/OgreGLSLESProgram.cpp"
LP_CPP = O + "RenderSystems/GLES2/src/GLSLES/src/OgreGLSLESLinkProgram.cpp"
IMPL_H = "src/render/renderer_impl.h"
WD_CPP = "src/core/world_diagnostics.cpp"

# ---------------------------------------------------------------- Resource::load, own time by type
edit(RES_CPP,
     '#include "OgreStableHeaders.h"\n',
     '#include "OgreStableHeaders.h"\n'
     '#if defined(OGRE_EGL_ARKOS)\n'
     '#include "OgreTlHitch.h"\n'
     '#include <cstdio>\n'
     'extern "C" { struct ogre_tl_hitch_t ogre_tl_hitch; }\n'
     'namespace {\n'
     '// TL wqb: a resource load\'s own time (a mesh loading its materials counts only itself).\n'
     'struct TlLoadTimer\n'
     '{\n'
     '    static thread_local TlLoadTimer* sTop;\n'
     '    TlLoadTimer* mParent;\n'
     '    unsigned long long mStart, mChild = 0;\n'
     '    int mKind;\n'
     '    const Ogre::String& mName;\n'
     '    TlLoadTimer(const Ogre::String& type, const Ogre::String& name)\n'
     '        : mParent(sTop), mStart(ogre_tl_hitch_now()), mName(name)\n'
     '    {\n'
     '        mKind = type == "Texture" ? 0 : type == "Mesh" ? 1 : type == "Material" ? 2\n'
     '              : type == "Skeleton" ? 3 : (type == "HighLevelGpuProgram" || type == "GpuProgram") ? 4 : 5;\n'
     '        sTop = this;\n'
     '    }\n'
     '    ~TlLoadTimer()\n'
     '    {\n'
     '        const unsigned long long all = ogre_tl_hitch_now() - mStart;\n'
     '        const unsigned long long own = all > mChild ? all - mChild : 0;\n'
     '        sTop = mParent;\n'
     '        if (mParent) mParent->mChild += all;\n'
     '        ogre_tl_hitch.load_ns[mKind] += own;\n'
     '        ogre_tl_hitch.load_n[mKind]++;\n'
     '        if (own > ogre_tl_hitch.worst_load_ns)\n'
     '        {\n'
     '            static const char* const kKinds[6] = {"tex", "mesh", "mat", "skel", "prog", "other"};\n'
     '            ogre_tl_hitch.worst_load_ns = own;\n'
     '            std::snprintf(ogre_tl_hitch.worst_load, sizeof ogre_tl_hitch.worst_load, "%s %s",\n'
     '                          kKinds[mKind], mName.c_str());\n'
     '        }\n'
     '    }\n'
     '};\n'
     'thread_local TlLoadTimer* TlLoadTimer::sTop = nullptr;\n'
     '}\n'
     '#endif\n')

edit(RES_CPP,
     "            keepChecking = false;\n"
     "        }\n"
     "\n"
     "        // Scope lock for actual loading\n",
     "            keepChecking = false;\n"
     "        }\n"
     "\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        static const String kTlNoType;\n"
     "        TlLoadTimer tlLoadTimer(mCreator ? mCreator->getResourceType() : kTlNoType, mName);\n"
     "#endif\n"
     "        // Scope lock for actual loading\n")

# ---------------------------------------------------------------- GLSL compile / link (OGRE's timer)
edit(PROG_CPP,
     "#include <chrono>\n\n// Torchlight (patches/ogre/0023)",
     "#include <chrono>\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "#include \"OgreTlHitch.h\"\n"
     "#endif\n\n// Torchlight (patches/ogre/0023)")

edit(PROG_CPP,
     "        const unsigned long long ns = shaderTimerNow() - mStarted;\n"
     "        ogre_gles2_shader_stats_t& s = ogre_gles2_shader_stats;\n",
     "        const unsigned long long ns = shaderTimerNow() - mStarted;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        if (mLink) { ogre_tl_hitch.link_ns += ns; ogre_tl_hitch.links++; }\n"
     "        else { ogre_tl_hitch.compile_ns += ns; ogre_tl_hitch.compiles++; }\n"
     "#endif\n"
     "        ogre_gles2_shader_stats_t& s = ogre_gles2_shader_stats;\n")

# ---------------------------------------------------------------- a GL program's first use
edit(LP_CPP,
     '#include "OgreGLSLESLinkProgram.h"\n',
     '#include "OgreGLSLESLinkProgram.h"\n'
     '#if defined(OGRE_EGL_ARKOS)\n'
     '#include "OgreTlHitch.h"\n'
     '#endif\n')

edit(LP_CPP,
     "        if (!mLinked)\n"
     "        {\n"
     "            glGetError(); // Clean up the error. Otherwise will flood log.\n",
     "        if (!mLinked)\n"
     "        {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            const unsigned long long tlActivate0 = ogre_tl_hitch_now();\n"
     "            bool tlFromCache = false;\n"
     "#endif\n"
     "            glGetError(); // Clean up the error. Otherwise will flood log.\n")

edit(LP_CPP,
     "            mLinked = getMicrocodeFromCache(hash, mGLProgramHandle);\n",
     "            mLinked = getMicrocodeFromCache(hash, mGLProgramHandle);\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            tlFromCache = mLinked;\n"
     "#endif\n")

edit(LP_CPP,
     "            buildGLUniformReferences();\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            // a new GL program object: it holds no uniform values yet\n",
     "            buildGLUniformReferences();\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            ogre_tl_hitch.prog_ns += ogre_tl_hitch_now() - tlActivate0;\n"
     "            ogre_tl_hitch.progs++;\n"
     "            if (tlFromCache) ogre_tl_hitch.binaries++;\n"
     "#endif\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            // a new GL program object: it holds no uniform values yet\n")

# ---------------------------------------------------------------- RTSS generation for a material
edit(IMPL_H,
     '#include "render/renderer.h"\n',
     '#include "render/renderer.h"\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include <OgreTlHitch.h>\n'
     '#include <cstdio>\n'
     '#endif\n')

edit(IMPL_H,
     "        if (!generator_->hasRenderState(scheme_name)) return nullptr;\n"
     "\n"
     "        if (!generator_->createShaderBasedTechnique(*original, Ogre::MSN_DEFAULT, scheme_name)) {\n",
     "        if (!generator_->hasRenderState(scheme_name)) return nullptr;\n"
     "\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        // TL wqb: the stutter log's RTSS time, this material's shaders made and loaded.\n"
     "        struct TlRtssTimer {\n"
     "            const Ogre::Material* material;\n"
     "            unsigned long long t0 = ogre_tl_hitch_now();\n"
     "            ~TlRtssTimer() {\n"
     "                if (&ogre_tl_hitch == nullptr) return;\n"
     "                const unsigned long long ns = ogre_tl_hitch_now() - t0;\n"
     "                ogre_tl_hitch.rtss_ns += ns;\n"
     "                ogre_tl_hitch.rtss++;\n"
     "                if (ns > ogre_tl_hitch.worst_rtss_ns) {\n"
     "                    ogre_tl_hitch.worst_rtss_ns = ns;\n"
     "                    std::snprintf(ogre_tl_hitch.worst_rtss, sizeof ogre_tl_hitch.worst_rtss, \"%s\",\n"
     "                                  material->getName().c_str());\n"
     "                }\n"
     "            }\n"
     "        } tl_rtss_timer{original};\n"
     "#endif\n"
     "        if (!generator_->createShaderBasedTechnique(*original, Ogre::MSN_DEFAULT, scheme_name)) {\n")

# ---------------------------------------------------------------- the long-frame line
edit(WD_CPP,
     '#include <cstring>\n',
     '#include <cstring>\n'
     '#if defined(TL_PLATFORM_ARKOS)\n'
     '#include "../../external/ogre/OgreMain/include/OgreTlHitch.h"\n'
     '#include "core/section_profile.h"\n'
     '#include <cstdio>\n'
     '#include <utility>\n'
     '// TL wqb: the stutter lines go to stderr whatever logs= says (the launcher keeps it as log.txt);\n'
     '// a frame under 50 ms writes nothing.\n'
     '#define TL_STUTTER(fmt, ...) std::fprintf(stderr, "stutter:" fmt "\\n", __VA_ARGS__)\n'
     '#endif\n')

edit(WD_CPP,
     "    if (total_us <= 50000) return;\n"
     "    TL_LOG_INFO(\"long frame: %.1f ms (drive %.1f, advance %.1f, render %.1f)\",\n"
     "                static_cast<double>(total_us) * 0.001, static_cast<double>(drive_us) * 0.001,\n"
     "                static_cast<double>(advance_us) * 0.001, static_cast<double>(render_us) * 0.001);\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqb: what this frame made for the first time (deltas of OGRE's running totals).\n"
     "    static ogre_tl_hitch_t prev{};\n"
     "    ogre_tl_hitch_t now{};\n"
     "    if (&ogre_tl_hitch != nullptr) {\n"
     "        now = ogre_tl_hitch;\n"
     "        ogre_tl_hitch.worst_load_ns = 0;\n"
     "        ogre_tl_hitch.worst_rtss_ns = 0;\n"
     "        ogre_tl_hitch.worst_load[0] = 0;\n"
     "        ogre_tl_hitch.worst_rtss[0] = 0;\n"
     "    }\n"
     "    const ogre_tl_hitch_t before = prev;\n"
     "    prev = now;\n"
     "    static SectionTotals sections_prev{};\n"
     "    const SectionTotals sections_now = section_totals();\n"
     "    const SectionTotals sections_before = sections_prev;\n"
     "    sections_prev = sections_now;\n"
     "#endif\n"
     "    if (total_us <= 50000) return;\n"
     "    TL_LOG_INFO(\"long frame: %.1f ms (drive %.1f, advance %.1f, render %.1f)\",\n"
     "                static_cast<double>(total_us) * 0.001, static_cast<double>(drive_us) * 0.001,\n"
     "                static_cast<double>(advance_us) * 0.001, static_cast<double>(render_us) * 0.001);\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    TL_STUTTER(\" %.1f ms on %s %d (drive %.1f, advance %.1f, render %.1f)\",\n"
     "               static_cast<double>(total_us) * 0.001,\n"
     "               level_dungeon.empty() ? \"town\" : level_dungeon.c_str(), level_depth,\n"
     "               static_cast<double>(drive_us) * 0.001, static_cast<double>(advance_us) * 0.001,\n"
     "               static_cast<double>(render_us) * 0.001);\n"
     "    auto ms = [](unsigned long long a, unsigned long long b) { return static_cast<double>(a - b) * 1e-6; };\n"
     "    TL_STUTTER(\"  made: rtss %u %.1f ms (worst %.1f %s); compiles %u %.1f ms; links %u %.1f ms; \"\n"
     "                \"programs %u (%u cached) %.1f ms\",\n"
     "                now.rtss - before.rtss, ms(now.rtss_ns, before.rtss_ns), now.worst_rtss_ns * 1e-6,\n"
     "                now.worst_rtss, now.compiles - before.compiles, ms(now.compile_ns, before.compile_ns),\n"
     "                now.links - before.links, ms(now.link_ns, before.link_ns), now.progs - before.progs,\n"
     "                now.binaries - before.binaries, ms(now.prog_ns, before.prog_ns));\n"
     "    TL_STUTTER(\"  loads: tex %u %.1f, mesh %u %.1f, mat %u %.1f, skel %u %.1f, prog %u %.1f, other %u \"\n"
     "                \"%.1f ms; worst %.1f ms %s\",\n"
     "                now.load_n[0] - before.load_n[0], ms(now.load_ns[0], before.load_ns[0]),\n"
     "                now.load_n[1] - before.load_n[1], ms(now.load_ns[1], before.load_ns[1]),\n"
     "                now.load_n[2] - before.load_n[2], ms(now.load_ns[2], before.load_ns[2]),\n"
     "                now.load_n[3] - before.load_n[3], ms(now.load_ns[3], before.load_ns[3]),\n"
     "                now.load_n[4] - before.load_n[4], ms(now.load_ns[4], before.load_ns[4]),\n"
     "                now.load_n[5] - before.load_n[5], ms(now.load_ns[5], before.load_ns[5]),\n"
     "                now.worst_load_ns * 1e-6, now.worst_load);\n"
     "#endif\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    {\n"
     "        // The update's sections in this frame, largest first (top 5 over 2 ms).\n"
     "        constexpr int kSections = static_cast<int>(Section::Count);\n"
     "        std::pair<double, int> parts[kSections];\n"
     "        for (int i = 0; i < kSections; ++i) {\n"
     "            const uint64_t a = sections_now.ns[i], b = sections_before.ns[i];\n"
     "            parts[i] = {a >= b ? static_cast<double>(a - b) * 1e-6 : static_cast<double>(a) * 1e-6, i};\n"
     "        }\n"
     "        std::sort(parts, parts + kSections, [](const auto& x, const auto& y) { return x.first > y.first; });\n"
     "        char line[256];\n"
     "        int used = std::snprintf(line, sizeof line, \"  sections:\");\n"
     "        for (int i = 0; i < 5 && parts[i].first >= 2.0 && used < static_cast<int>(sizeof line); ++i)\n"
     "            used += std::snprintf(line + used, sizeof line - static_cast<size_t>(used), \" %s %.1f;\",\n"
     "                                  section_name(static_cast<Section>(parts[i].second)), parts[i].first);\n"
     "        TL_STUTTER(\"%s\", line);\n"
     "    }\n"
     "#endif\n")
