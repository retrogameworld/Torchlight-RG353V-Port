"""Helper wpa: OGRE core per-batch CPU overhead on the RG353V (render-queue rebuild, pass setup, RTSS per draw,
best-technique lookup). Pure CPU work removal: the GL calls issued are the same.

A/B switch at run time: TL_WPA_OFF unset = all on; "1" or "all" = all off; otherwise a comma list of the part
tags below turns only those off (read once per translation unit).
  queue  - render queue: only the pass lists filled this frame are cleared and clustered; no node allocation
           per queued renderable (OgreRenderQueueSortingGrouping)
  pass   - _setPass skips the geometry/tessellation/mesh/task bind loop when nothing of the kind can be bound
  visit  - sorted lists (transparents, particles, HUD): _setPass skipped when the same pass was just set by
           the same visitor call (what the pass-grouped lists already do)
  tech   - Material::getBestTechnique answers repeat (scheme, LOD) queries from a one-entry cache
Compile-time only (identical results by construction): Pass::hasGpuProgram/isProgrammable read a per-pass
bit mask; RTSS notifyRenderSingleObject uses the Switch build's static key and in-place any_cast.
"""
from _modlib import edit, edit_all

A = "#if defined(OGRE_EGL_ARKOS)\n"
E = "#endif\n"

SWITCH_HELPER = (
    A +
    "#include <cstdlib>\n"
    "#include <cstring>\n"
    "namespace {\n"
    "// Torchlight (RG353V, wpa): A/B switch. TL_WPA_OFF unset = on; \"1\" or \"all\" = off; else a comma list of\n"
    "// part tags turns those off. Callers keep the answer in a function-static: no getenv per call.\n"
    "bool tlWpaOn(const char* part)\n"
    "{\n"
    "    const char* off = std::getenv(\"TL_WPA_OFF\");\n"
    "    if (!off || !*off)\n"
    "        return true;\n"
    "    if (!std::strcmp(off, \"1\") || !std::strcmp(off, \"all\"))\n"
    "        return false;\n"
    "    const size_t n = std::strlen(part);\n"
    "    for (const char* p = off; *p;)\n"
    "    {\n"
    "        const char* e = std::strchr(p, ',');\n"
    "        const size_t len = e ? size_t(e - p) : std::strlen(p);\n"
    "        if (len == n && !std::strncmp(p, part, n))\n"
    "            return false;\n"
    "        if (!e)\n"
    "            break;\n"
    "        p = e + 1;\n"
    "    }\n"
    "    return true;\n"
    "}\n"
    "}\n" +
    E)

# ---------------------------------------------------------------------------------------------------------------
# Part queue: OgreRenderQueueSortingGrouping
# ---------------------------------------------------------------------------------------------------------------
H = "external/ogre/OgreMain/include/OgreRenderQueueSortingGrouping.h"
C = "external/ogre/OgreMain/src/OgreRenderQueueSortingGrouping.cpp"

edit(H,
     "        /// Sorted descending (can iterate backwards to get ascending)\n"
     "        RenderablePassList mSortedDescending;\n",
     "        /// Sorted descending (can iterate backwards to get ascending)\n"
     "        RenderablePassList mSortedDescending;\n" +
     A +
     "        /// Torchlight (RG353V): the entries of mGrouped whose list was empty when a renderable went in since\n"
     "        /// the last clear(). mGrouped keeps every pass ever queued, and clear() and sort() walked all of it\n"
     "        /// for every queue group of every viewport each frame. Map nodes do not move; removePassGroup()\n"
     "        /// drops an entry from here before erasing it. Every non-empty list is in here.\n"
     "        std::vector<PassGroupRenderableMap::value_type*> mTlTouched;\n" +
     E)
edit(H,
     "        QueuedRenderableCollection();\n",
     "        QueuedRenderableCollection();\n" +
     A +
     "        // mTlTouched points into this object's own map: never copied.\n"
     "        QueuedRenderableCollection(const QueuedRenderableCollection&) = delete;\n"
     "        QueuedRenderableCollection& operator=(const QueuedRenderableCollection&) = delete;\n" +
     E)

edit(C, "\nnamespace Ogre {\n", "\n" + SWITCH_HELPER + "namespace Ogre {\n")

edit(C,
     "    void QueuedRenderableCollection::clear(void)\n"
     "    {\n"
     "        for (auto& i : mGrouped)\n"
     "        {\n"
     "            // Clear the list associated with this pass, but leave the pass entry\n"
     "            i.second.clear();\n"
     "        }\n",
     "    void QueuedRenderableCollection::clear(void)\n"
     "    {\n" +
     A +
     "        static const bool tlOn = tlWpaOn(\"queue\");\n"
     "        if (tlOn)\n"
     "        {\n"
     "            for (auto* e : mTlTouched)\n"
     "                e->second.clear();\n"
     "        }\n"
     "        else\n" +
     E +
     "        for (auto& i : mGrouped)\n"
     "        {\n"
     "            // Clear the list associated with this pass, but leave the pass entry\n"
     "            i.second.clear();\n"
     "        }\n" +
     A +
     "        mTlTouched.clear();\n" +
     E)

edit(C,
     "        if (i != mGrouped.end())\n"
     "        {\n"
     "            // erase from map\n"
     "            mGrouped.erase(i);\n",
     "        if (i != mGrouped.end())\n"
     "        {\n" +
     A +
     "            mTlTouched.erase(std::remove(mTlTouched.begin(), mTlTouched.end(), &*i), mTlTouched.end());\n" +
     E +
     "            // erase from map\n"
     "            mGrouped.erase(i);\n")

edit(C,
     "            // cluster by submesh\n"
     "            for(auto& it : mGrouped)\n"
     "            {\n",
     "            // cluster by submesh\n" +
     A +
     "            // Only the lists filled this frame, and only those with two renderables or more (the Switch\n"
     "            // build's skip below): one or none is already clustered.\n"
     "            static const bool tlOn = tlWpaOn(\"queue\");\n"
     "            std::vector<PassGroupRenderableMap::value_type*> tlAll;\n"
     "            if (!tlOn)\n"
     "                for (auto& e : mGrouped)\n"
     "                    tlAll.push_back(&e);\n"
     "            for (auto* tlEntry : tlOn ? mTlTouched : tlAll)\n"
     "            {\n"
     "                auto& it = *tlEntry;\n"
     "                if (tlOn && it.second.size() < 2)\n"
     "                    continue;\n"
     "#else\n"
     "            for(auto& it : mGrouped)\n"
     "            {\n" +
     E)

edit(C,
     "            PassGroupRenderableMap::iterator i = mGrouped.emplace(pass, RenderableList()).first;\n"
     "\n"
     "            // Insert renderable\n"
     "            i->second.push_back(rend);\n",
     A +
     "            // emplace() built (and freed) a map node for every renderable queued, even when the pass\n"
     "            // already had one: find first, insert only when missing.\n"
     "            static const bool tlOn = tlWpaOn(\"queue\");\n"
     "            PassGroupRenderableMap::iterator i;\n"
     "            if (tlOn)\n"
     "            {\n"
     "                i = mGrouped.lower_bound(pass);\n"
     "                if (i == mGrouped.end() || mGrouped.key_comp()(pass, i->first))\n"
     "                    i = mGrouped.emplace_hint(i, pass, RenderableList());\n"
     "            }\n"
     "            else\n"
     "                i = mGrouped.emplace(pass, RenderableList()).first;\n"
     "            if (i->second.empty())\n"
     "                mTlTouched.push_back(&*i);\n"
     "#else\n"
     "            PassGroupRenderableMap::iterator i = mGrouped.emplace(pass, RenderableList()).first;\n" +
     E +
     "\n"
     "            // Insert renderable\n"
     "            i->second.push_back(rend);\n")

edit(C,
     "            PassGroupRenderableMap::iterator dstGroup = mGrouped.emplace(srcGroup.first, RenderableList()).first;\n",
     "            PassGroupRenderableMap::iterator dstGroup = mGrouped.emplace(srcGroup.first, RenderableList()).first;\n" +
     A +
     "            if (dstGroup->second.empty() && !srcGroup.second.empty())\n"
     "                mTlTouched.push_back(&*dstGroup);\n" +
     E)

# ---------------------------------------------------------------------------------------------------------------
# Pass: which program types it has, as a bit mask (hasGpuProgram was an out-of-line call and a pointer chase,
# 2.1% of the main thread). The mask is rebuilt wherever a program usage is created or dropped.
# ---------------------------------------------------------------------------------------------------------------
PH = "external/ogre/OgreMain/include/OgrePass.h"
PC = "external/ogre/OgreMain/src/OgrePass.cpp"

edit(PH,
     "        std::unique_ptr<GpuProgramUsage> mProgramUsage[GPT_PIPELINE_COUNT];\n",
     "        std::unique_ptr<GpuProgramUsage> mProgramUsage[GPT_PIPELINE_COUNT];\n" +
     A +
     "        /// Torchlight (RG353V): bit t set when mProgramUsage holds a usage of type t\n"
     "        uint8 mTlProgMask = 0;\n"
     "        void _tlUpdateProgramMask(void);\n" +
     E)
edit(PH,
     "            for (const auto& u : mProgramUsage)\n"
     "                if (u) return true;\n"
     "            return false;\n",
     A +
     "            return mTlProgMask != 0;\n"
     "#else\n"
     "            for (const auto& u : mProgramUsage)\n"
     "                if (u) return true;\n"
     "            return false;\n" +
     E)
edit(PH,
     "        bool hasGpuProgram(GpuProgramType programType) const;\n",
     A +
     "        bool hasGpuProgram(GpuProgramType programType) const { return ((mTlProgMask >> programType) & 1) != 0; }\n"
     "        /// Torchlight (RG353V): bit t set when this pass has a program of type t\n"
     "        uint8 _tlGetProgramMask(void) const { return mTlProgMask; }\n"
     "#else\n"
     "        bool hasGpuProgram(GpuProgramType programType) const;\n" +
     E)

edit(PC,
     "    bool Pass::hasGpuProgram(GpuProgramType programType) const {\n"
     "        return getProgramUsage(programType) != NULL;\n"
     "    }\n",
     A +
     "    void Pass::_tlUpdateProgramMask(void)\n"
     "    {\n"
     "        uint8 mask = 0;\n"
     "        for (const auto& u : mProgramUsage)\n"
     "            if (u)\n"
     "                mask |= uint8(1u << u->getType());\n"
     "        mTlProgMask = mask;\n"
     "    }\n"
     "#else\n"
     "    bool Pass::hasGpuProgram(GpuProgramType programType) const {\n"
     "        return getProgramUsage(programType) != NULL;\n"
     "    }\n" +
     E)
edit(PC,
     "            programUsage = othUsage ? std::make_unique<GpuProgramUsage>(*othUsage, this) : nullptr;\n"
     "        }\n",
     "            programUsage = othUsage ? std::make_unique<GpuProgramUsage>(*othUsage, this) : nullptr;\n"
     "        }\n" +
     A +
     "        _tlUpdateProgramMask();\n" +
     E)
edit(PC,
     "            programUsage->setProgram(program, resetParams);\n"
     "        }\n",
     "            programUsage->setProgram(program, resetParams);\n"
     "        }\n" +
     A +
     "        _tlUpdateProgramMask();\n" +
     E)
edit(PC,
     "        for (auto& u : mProgramUsage)\n"
     "            u.reset();\n",
     "        for (auto& u : mProgramUsage)\n"
     "            u.reset();\n" +
     A +
     "        _tlUpdateProgramMask();\n" +
     E)

# ---------------------------------------------------------------------------------------------------------------
# SceneManager: parts pass and visit
# ---------------------------------------------------------------------------------------------------------------
SH = "external/ogre/OgreMain/include/OgreSceneManager.h"
SC = "external/ogre/OgreMain/src/OgreSceneManager.cpp"

edit(SH,
     "        /// Gpu params that need rebinding (mask of GpuParamVariability)\n"
     "        uint16 mGpuParamsDirty;\n",
     "        /// Gpu params that need rebinding (mask of GpuParamVariability)\n"
     "        uint16 mGpuParamsDirty;\n" +
     A +
     "        /// Torchlight (RG353V): a geometry/tessellation/mesh/task program may be bound by _setPass\n"
     "        bool mTlExtraStagesBound = true;\n"
     "        /// Torchlight (RG353V): counts _setPass calls, so a visitor knows no other pass came in between\n"
     "        uint32 mTlSetPassSerial = 0;\n" +
     E)
edit(SH,
     "            /// Pass that was actually used at the grouping level\n"
     "            const Pass* mUsedPass;\n",
     "            /// Pass that was actually used at the grouping level\n"
     "            const Pass* mUsedPass;\n" +
     A +
     "            /// Torchlight (RG353V): pass of the last _setPass made by visit(RenderablePass*) in this\n"
     "            /// renderObjects() call, and the SceneManager's _setPass count right after it\n"
     "            const Pass* mTlLastPass = nullptr;\n"
     "            uint32 mTlLastSerial = 0;\n" +
     E)

edit(SC, "\nnamespace Ogre {\n", "\n" + SWITCH_HELPER + "namespace Ogre {\n")

edit(SC,
     "const Pass* SceneManager::_setPass(const Pass* pass, bool shadowDerivation)\n"
     "{\n",
     "const Pass* SceneManager::_setPass(const Pass* pass, bool shadowDerivation)\n"
     "{\n" +
     A +
     "    ++mTlSetPassSerial;\n" +
     E)

edit(SC,
     "    for(auto gptype : {GPT_DOMAIN_PROGRAM, GPT_HULL_PROGRAM, GPT_GEOMETRY_PROGRAM, GPT_MESH_PROGRAM, GPT_TASK_PROGRAM})\n",
     A +
     "    // GLES2 has none of these stages: the loop was five hasGpuProgram and five isGpuProgramBound calls per\n"
     "    // pass for nothing. Run it only when the pass has such a program, when one may still be bound from an\n"
     "    // earlier pass, or when the render system could take one.\n"
     "    static const bool tlPassOn = tlWpaOn(\"pass\");\n"
     "    const bool tlPassExtra = (pass->_tlGetProgramMask() &\n"
     "        ((1u << GPT_GEOMETRY_PROGRAM) | (1u << GPT_DOMAIN_PROGRAM) | (1u << GPT_HULL_PROGRAM) |\n"
     "         (1u << GPT_MESH_PROGRAM) | (1u << GPT_TASK_PROGRAM))) != 0;\n"
     "    const RenderSystemCapabilities* tlCaps = mDestRenderSystem->getCapabilities();\n"
     "    if (!tlPassOn || tlPassExtra || mTlExtraStagesBound || tlCaps->hasCapability(RSC_GEOMETRY_PROGRAM) ||\n"
     "        tlCaps->hasCapability(RSC_TESSELLATION_PROGRAM) || tlCaps->hasCapability(RSC_MESH_PROGRAM))\n" +
     E +
     "    for(auto gptype : {GPT_DOMAIN_PROGRAM, GPT_HULL_PROGRAM, GPT_GEOMETRY_PROGRAM, GPT_MESH_PROGRAM, GPT_TASK_PROGRAM})\n")
edit(SC,
     "    if (passSurfaceAndLightParams)\n"
     "    {\n"
     "        // Dynamic lighting enabled?\n",
     A +
     "    // after the loop (or with it skipped) exactly this pass's extra stages are bound\n"
     "    mTlExtraStagesBound = tlPassExtra;\n" +
     E +
     "    if (passSurfaceAndLightParams)\n"
     "    {\n"
     "        // Dynamic lighting enabled?\n")

edit(SC,
     "    if (targetSceneMgr->validateRenderableForRendering(rp->pass, rp->renderable))\n"
     "    {\n"
     "        mUsedPass = targetSceneMgr->_setPass(rp->pass);\n",
     "    if (targetSceneMgr->validateRenderableForRendering(rp->pass, rp->renderable))\n"
     "    {\n" +
     A +
     "        // Sorted lists (transparents, particles, every HUD element) set the full pass state for each\n"
     "        // renderable, also when it is the pass this visitor set for the previous one with no other\n"
     "        // _setPass since. The pass-grouped lists draw all their renderables after one _setPass; do the\n"
     "        // same here. Not with late material resolving or texture shadows (_setPass may swap the pass).\n"
     "        // The global params are flagged again, as _setPass did.\n"
     "        static const bool tlVisitOn = tlWpaOn(\"visit\");\n"
     "        if (tlVisitOn && rp->pass == mTlLastPass && mUsedPass == rp->pass &&\n"
     "            targetSceneMgr->mTlSetPassSerial == mTlLastSerial &&\n"
     "            !targetSceneMgr->isLateMaterialResolving() && !targetSceneMgr->isShadowTechniqueTextureBased())\n"
     "        {\n"
     "            targetSceneMgr->mGpuParamsDirty |= (uint16)GPV_GLOBAL;\n"
     "        }\n"
     "        else\n"
     "        {\n"
     "            mUsedPass = targetSceneMgr->_setPass(rp->pass);\n"
     "            mTlLastPass = rp->pass;\n"
     "            mTlLastSerial = targetSceneMgr->mTlSetPassSerial;\n"
     "        }\n"
     "#else\n"
     "        mUsedPass = targetSceneMgr->_setPass(rp->pass);\n" +
     E)

edit(SC,
     "    autoLights = doLightIteration;\n"
     "    manualLightList = _manualLightList;\n",
     A +
     "    mTlLastPass = nullptr;\n" +
     E +
     "    autoLights = doLightIteration;\n"
     "    manualLightList = _manualLightList;\n")

# ---------------------------------------------------------------------------------------------------------------
# Part tech: Material::getBestTechnique
# ---------------------------------------------------------------------------------------------------------------
MH = "external/ogre/OgreMain/include/OgreMaterial.h"
MC = "external/ogre/OgreMain/src/OgreMaterial.cpp"

edit(MH,
     "        /// Does this material require compilation?\n"
     "        bool mCompilationRequired;\n",
     "        /// Does this material require compilation?\n"
     "        bool mCompilationRequired;\n" +
     A +
     "        /// Torchlight (RG353V): last (scheme, LOD) answered from mBestTechniquesBySchemeList; dropped\n"
     "        /// whenever that map changes (insertSupportedTechnique, clearBestTechniqueList)\n"
     "        Technique* mTlBestTech = nullptr;\n"
     "        unsigned short mTlBestScheme = 0;\n"
     "        unsigned short mTlBestLod = 0;\n" +
     E)

edit(MC, "\nnamespace Ogre {\n", "\n" + SWITCH_HELPER + "namespace Ogre {\n")

edit(MC,
     "        mSupportedTechniques.push_back(t);\n"
     "        // get scheme\n",
     A +
     "        mTlBestTech = nullptr;\n" +
     E +
     "        mSupportedTechniques.push_back(t);\n"
     "        // get scheme\n")
edit(MC,
     "        mSupportedTechniques.clear();\n"
     "        mBestTechniquesBySchemeList.clear();\n",
     A +
     "        mTlBestTech = nullptr;\n" +
     E +
     "        mSupportedTechniques.clear();\n"
     "        mBestTechniquesBySchemeList.clear();\n")
edit(MC,
     "            auto si = mBestTechniquesBySchemeList.find(matMgr._getActiveSchemeIndex());\n"
     "            // scheme not found?\n"
     "            if (si == mBestTechniquesBySchemeList.end())\n"
     "            {\n",
     A +
     "            // Same scheme and LOD as the last call answered from the map: same answer (the map has not\n"
     "            // changed, or the cache would have been dropped). Never cached from the listener fallback.\n"
     "            static const bool tlOn = tlWpaOn(\"tech\");\n"
     "            const unsigned short tlScheme = matMgr._getActiveSchemeIndex();\n"
     "            if (tlOn && mTlBestTech && mTlBestScheme == tlScheme && mTlBestLod == lodIndex)\n"
     "                return mTlBestTech;\n"
     "            bool tlCache = tlOn;\n"
     "            auto si = mBestTechniquesBySchemeList.find(tlScheme);\n"
     "#else\n"
     "            auto si = mBestTechniquesBySchemeList.find(matMgr._getActiveSchemeIndex());\n" +
     E +
     "            // scheme not found?\n"
     "            if (si == mBestTechniquesBySchemeList.end())\n"
     "            {\n" +
     A +
     "                tlCache = false;\n" +
     E)
edit(MC,
     "                // LOD found\n"
     "                ret = li->second;\n"
     "            }\n"
     "\n"
     "            return ret;\n",
     "                // LOD found\n"
     "                ret = li->second;\n"
     "            }\n"
     "\n" +
     A +
     "            if (tlCache)\n"
     "            {\n"
     "                mTlBestTech = ret;\n"
     "                mTlBestScheme = tlScheme;\n"
     "                mTlBestLod = lodIndex;\n"
     "            }\n" +
     E +
     "            return ret;\n")

# ---------------------------------------------------------------------------------------------------------------
# Part rtss: the Switch build's notifyRenderSingleObject (static key, shared_ptr read in place). Both
# `#ifdef __SWITCH__` in this file are in that function.
# ---------------------------------------------------------------------------------------------------------------
edit("external/ogre/Components/RTShaderSystem/src/OgreShaderGenerator.cpp",
     "#ifdef __SWITCH__", "#if defined(__SWITCH__) || defined(OGRE_EGL_ARKOS)", count=2)
