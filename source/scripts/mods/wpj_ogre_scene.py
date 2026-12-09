"""wpb round 2 (helper): OGRE scene graph, render queue and RTSS scheme upkeep on the RG353V. CPU work only:
the same objects reach the render queue in the same order, and the same passes are drawn in the same order.
ArkOS only (OGRE_EGL_ARKOS). Runs after the shared mods (wpe_ogre_core.py edited the render queue first).

A/B switch: env TL_WPB_OFF (read once per call site into a static). Unset = all on; "1" or "all" = all off;
a comma list of tags turns parts off; "r2" turns off all four parts of this round (round 1's wpf tags,
state/uniform/vao/tex, are separate):
  bounds : SceneNode::_updateBounds is lazy for a node with no objects of its own and 32 children or more
           (the root, the game's holder nodes): no merge of every child's box each _update; a parent of a
           stale child is stale too (unless it has objects: then it merges the child's exact box).
           _getWorldAABB() recomputes a stale box on demand, so every reader still gets the exact box.
           _findVisibleObjects does not test a stale node's own box and goes on to its children, which are
           each tested against their own box (a stale node has no objects of its own to queue).
  cull   : _findVisibleObjects returns at once for a node with no objects and no children (no debug drawer)
           and for a null box, before the virtual isVisible call (which returns false for a null box).
  qclear : the pass-grouped visitor visits only the lists filled since the last clear() (wpe's mTlTouched,
           which holds every non-empty list), sorted with the map's own comparator: no walk over every pass
           ever queued, per collection, per priority group, per queue group, per viewport.
  rtss   : SGScheme::validate looks only at the techniques whose build flag may be set (new entries since the
           last validate), in mTechniqueEntries' order, instead of every technique of every material each
           time a material gets its shader technique; the area-light walk only runs while the render state
           has no area lights, and stops at the first one.
Verification: TL_WPB_CHECK=1 logs (stderr and Ogre.log) any difference: bounds (stale box vs the eager box,
children that would be queued where the eager box culled), qclear (visited (pass, count) sequence vs a full map
walk, first 20000 visits), rtss (a flagged technique missed; counts of out-of-date validates and builds)."""
from _modlib import edit

O = "external/ogre/"
SN_H = O + "OgreMain/include/OgreSceneNode.h"
SN_C = O + "OgreMain/src/OgreSceneNode.cpp"
RQ_H = O + "OgreMain/include/OgreRenderQueueSortingGrouping.h"
RQ_C = O + "OgreMain/src/OgreRenderQueueSortingGrouping.cpp"
SG_H = O + "Components/RTShaderSystem/include/OgreShaderGenerator.h"
SG_C = O + "Components/RTShaderSystem/src/OgreShaderGenerator.cpp"

A = "#if defined(OGRE_EGL_ARKOS)\n"
E = "#endif\n"


def once(rel, old, new):
    """edit() that is also a no-op on a second run when old is part of new."""
    import pathlib
    import sys
    text = (pathlib.Path(sys.argv[1]) / rel).read_text(encoding="utf-8")
    if new in text:
        return
    edit(rel, old, new)


SWITCH = (
    "#if defined(OGRE_EGL_ARKOS)\n"
    "#include <cstdarg>\n"
    "#include <cstdio>\n"
    "#include <cstdlib>\n"
    "#include <cstring>\n"
    "namespace {\n"
    "// TL wpb r2 (RG353V): A/B switch, read once by each caller into a static. TL_WPB_OFF unset = on;\n"
    "// \"1\"/\"all\" = everything off; a comma list of tags (bounds, cull, qclear, rtss; r2 = all four) turns\n"
    "// those parts off.\n"
    "[[maybe_unused]] bool tlWpbR2On(const char* part)\n"
    "{\n"
    "    const char* off = std::getenv(\"TL_WPB_OFF\");\n"
    "    if (!off || !*off)\n"
    "        return true;\n"
    "    if (!std::strcmp(off, \"1\") || !std::strcmp(off, \"all\"))\n"
    "        return false;\n"
    "    const size_t n = std::strlen(part);\n"
    "    for (const char* p = off; *p;)\n"
    "    {\n"
    "        const char* e = std::strchr(p, ',');\n"
    "        const size_t len = e ? size_t(e - p) : std::strlen(p);\n"
    "        if ((len == n && !std::strncmp(p, part, n)) || (len == 2 && !std::strncmp(p, \"r2\", 2)))\n"
    "            return false;\n"
    "        if (!e)\n"
    "            break;\n"
    "        p = e + 1;\n"
    "    }\n"
    "    return true;\n"
    "}\n"
    "// TL_WPB_CHECK=1: verify this round's parts against the stock computation and log every difference.\n"
    "[[maybe_unused]] bool tlWpbCheck()\n"
    "{\n"
    "    static const bool on = [] {\n"
    "        const char* c = std::getenv(\"TL_WPB_CHECK\");\n"
    "        return c && *c && std::strcmp(c, \"0\") != 0;\n"
    "    }();\n"
    "    return on;\n"
    "}\n"
    "[[maybe_unused]] void tlWpbLog(const char* fmt, ...)\n"
    "{\n"
    "    char buf[512];\n"
    "    va_list ap;\n"
    "    va_start(ap, fmt);\n"
    "    std::vsnprintf(buf, sizeof(buf), fmt, ap);\n"
    "    va_end(ap);\n"
    "    std::fprintf(stderr, \"TL wpb check: %s\\n\", buf);\n"
    "    if (auto* lm = Ogre::LogManager::getSingletonPtr())\n"
    "        lm->logMessage(Ogre::String(\"TL wpb check: \") + buf);\n"
    "}\n"
    "}\n"
    "#endif // TL wpb r2 switch\n")

# =================================================================================================================
# Parts bounds + cull: SceneNode
# =================================================================================================================
once(SN_H,
     "        /// World-Axis aligned bounding box, updated only through _update\n"
     "        AxisAlignedBox mWorldAABB;\n",
     "        /// World-Axis aligned bounding box, updated only through _update\n" +
     A +
     "        /// Torchlight (RG353V, wpb r2 bounds): not merged by _updateBounds while mTlBoundsStale (a node\n"
     "        /// with no objects of its own and many children, or one with a stale child and no objects);\n"
     "        /// _getWorldAABB() then recomputes it, so every reader gets the exact box.\n"
     "        mutable AxisAlignedBox mWorldAABB;\n"
     "        mutable bool mTlBoundsStale = false;\n"
     "        /// merge of the objects' and the children's exact boxes; clears mTlBoundsStale\n"
     "        void _tlRecomputeBounds(void) const;\n"
     "        /// TL_WPB_CHECK: the box the stock _updateBounds would hold (no caching, no side effects here)\n"
     "        AxisAlignedBox _tlEagerBox(void) const;\n"
     "        /// TL_WPB_CHECK: where the eager box culls this stale node, no child may pass its own test\n"
     "        void _tlCheckCull(const Camera* cam) const;\n"
     "#else\n"
     "        AxisAlignedBox mWorldAABB;\n" +
     E)

once(SN_H,
     "        const AxisAlignedBox& _getWorldAABB(void) const { return mWorldAABB; }\n",
     A +
     "        const AxisAlignedBox& _getWorldAABB(void) const\n"
     "        {\n"
     "            if (mTlBoundsStale)\n"
     "                _tlRecomputeBounds();\n"
     "            return mWorldAABB;\n"
     "        }\n"
     "#else\n"
     "        const AxisAlignedBox& _getWorldAABB(void) const { return mWorldAABB; }\n" +
     E)

once(SN_C,
     "#include \"OgreStableHeaders.h\"\n"
     "\n"
     "namespace Ogre {\n",
     "#include \"OgreStableHeaders.h\"\n"
     "\n" +
     SWITCH +
     A +
     "#include <unordered_map>\n"
     "namespace {\n"
     "// TL_WPB_CHECK only: the eager box of each stale node at its last _updateBounds, and the counts.\n"
     "std::unordered_map<const Ogre::SceneNode*, Ogre::AxisAlignedBox>& tlCheckBoxes()\n"
     "{\n"
     "    static std::unordered_map<const Ogre::SceneNode*, Ogre::AxisAlignedBox> boxes;\n"
     "    return boxes;\n"
     "}\n"
     "struct TlBoundsStats\n"
     "{\n"
     "    unsigned long lazy = 0, recomputes = 0, aabbChecks = 0, cullChecks = 0, errors = 0;\n"
     "};\n"
     "TlBoundsStats& tlStats()\n"
     "{\n"
     "    static TlBoundsStats s;\n"
     "    return s;\n"
     "}\n"
     "void tlBoundsError(const char* what, const Ogre::SceneNode* node)\n"
     "{\n"
     "    TlBoundsStats& s = tlStats();\n"
     "    if (++s.errors <= 20)\n"
     "        tlWpbLog(\"bounds ERROR %s at node '%s' (%zu children)\", what, node->getName().c_str(),\n"
     "                 node->getChildren().size());\n"
     "}\n"
     "void tlBoundsSummary()\n"
     "{\n"
     "    const TlBoundsStats& s = tlStats();\n"
     "    if (s.lazy % 3000 == 0)\n"
     "        tlWpbLog(\"bounds lazy=%lu recomputes=%lu aabb-checks=%lu cull-checks=%lu errors=%lu\", s.lazy,\n"
     "                 s.recomputes, s.aabbChecks, s.cullChecks, s.errors);\n"
     "}\n"
     "}\n" +
     E +
     "\n"
     "namespace Ogre {\n")

once(SN_C,
     "    SceneNode::~SceneNode()\n"
     "    {\n",
     "    SceneNode::~SceneNode()\n"
     "    {\n" +
     A +
     "        if (tlWpbCheck())\n"
     "            tlCheckBoxes().erase(this);\n" +
     E)

once(SN_C,
     "    void SceneNode::_updateBounds(void)\n"
     "    {\n"
     "        // Reset bounds first\n",
     "    void SceneNode::_updateBounds(void)\n"
     "    {\n" +
     A +
     "        // Torchlight (RG353V, wpb r2 bounds): _update runs this on every node of a dirty path, and the root\n"
     "        // (and the game's holder nodes) are on that path every frame, for every viewport: a merge of the\n"
     "        // box of every child, thousands of level pieces, each a cache miss. That box is only the\n"
     "        // early-out of _findVisibleObjects. A node with no objects of its own and 32 children or more\n"
     "        // leaves it stale; so does such a node with a stale child. _getWorldAABB() recomputes it.\n"
     "        static const bool tlOn = tlWpbR2On(\"bounds\");\n"
     "        if (tlOn)\n"
     "        {\n"
     "            const ChildNodeMap& tlKids = getChildren();\n"
     "            if (mObjectsByName.empty())\n"
     "            {\n"
     "                bool tlStale = tlKids.size() >= 32;\n"
     "                for (size_t i = 0; !tlStale && i < tlKids.size(); ++i)\n"
     "                    tlStale = static_cast<const SceneNode*>(tlKids[i])->mTlBoundsStale;\n"
     "                if (tlStale)\n"
     "                {\n"
     "                    mTlBoundsStale = true;\n"
     "                    if (tlWpbCheck())\n"
     "                    {\n"
     "                        tlCheckBoxes()[this] = _tlEagerBox();\n"
     "                        ++tlStats().lazy;\n"
     "                        tlBoundsSummary();\n"
     "                    }\n"
     "                    return;\n"
     "                }\n"
     "            }\n"
     "            // As below; a stale child (only under a node with objects) gives its exact box.\n"
     "            mTlBoundsStale = false;\n"
     "            mWorldAABB.setNull();\n"
     "            for (auto *o : mObjectsByName)\n"
     "                mWorldAABB.merge(o->getWorldBoundingBox(true));\n"
     "            for (auto child : tlKids)\n"
     "                mWorldAABB.merge(static_cast<const SceneNode*>(child)->_getWorldAABB());\n"
     "            return;\n"
     "        }\n" +
     E +
     "        // Reset bounds first\n")

once(SN_C,
     "    //-----------------------------------------------------------------------\n"
     "    void SceneNode::_findVisibleObjects(Camera* cam, RenderQueue* queue, \n",
     A +
     "    //-----------------------------------------------------------------------\n"
     "    void SceneNode::_tlRecomputeBounds(void) const\n"
     "    {\n"
     "        // The same merge, in the same order, as the eager _updateBounds: the same box.\n"
     "        mWorldAABB.setNull();\n"
     "        for (auto *o : mObjectsByName)\n"
     "            mWorldAABB.merge(o->getWorldBoundingBox(true));\n"
     "        for (auto child : getChildren())\n"
     "            mWorldAABB.merge(static_cast<const SceneNode*>(child)->_getWorldAABB());\n"
     "        mTlBoundsStale = false;\n"
     "        if (tlWpbCheck())\n"
     "        {\n"
     "            ++tlStats().recomputes;\n"
     "            auto it = tlCheckBoxes().find(this);\n"
     "            if (it != tlCheckBoxes().end())\n"
     "            {\n"
     "                ++tlStats().aabbChecks;\n"
     "                if (!(it->second == mWorldAABB))\n"
     "                    tlBoundsError(\"_getWorldAABB differs from the eager box\", this);\n"
     "            }\n"
     "        }\n"
     "    }\n"
     "    //-----------------------------------------------------------------------\n"
     "    AxisAlignedBox SceneNode::_tlEagerBox(void) const\n"
     "    {\n"
     "        AxisAlignedBox box;\n"
     "        for (auto *o : mObjectsByName)\n"
     "            box.merge(o->getWorldBoundingBox(true));\n"
     "        for (auto child : getChildren())\n"
     "        {\n"
     "            const SceneNode* c = static_cast<const SceneNode*>(child);\n"
     "            box.merge(c->mTlBoundsStale ? c->_tlEagerBox() : c->mWorldAABB);\n"
     "        }\n"
     "        return box;\n"
     "    }\n"
     "    //-----------------------------------------------------------------------\n"
     "    void SceneNode::_tlCheckCull(const Camera* cam) const\n"
     "    {\n"
     "        const AxisAlignedBox eager = _tlEagerBox();\n"
     "        const bool culled = !cam->isVisible(eager);\n"
     "        for (auto child : getChildren())\n"
     "        {\n"
     "            const AxisAlignedBox box = static_cast<const SceneNode*>(child)->_tlEagerBox();\n"
     "            ++tlStats().cullChecks;\n"
     "            if (!eager.contains(box))\n"
     "                tlBoundsError(\"a child's box lies outside the eager box\", this);\n"
     "            if (culled && cam->isVisible(box))\n"
     "                tlBoundsError(\"a child passes where the eager box was culled\", this);\n"
     "        }\n"
     "    }\n" +
     E +
     "    //-----------------------------------------------------------------------\n"
     "    void SceneNode::_findVisibleObjects(Camera* cam, RenderQueue* queue, \n")

once(SN_C,
     "        // Check self visible\n"
     "        if (!cam->isVisible(mWorldAABB))\n"
     "            return;\n",
     A +
     "        // Torchlight (RG353V, wpb r2 cull): a node with nothing to queue and nothing to draw is done; a\n"
     "        // null box (such a node's after _updateBounds) is rejected before the virtual isVisible, which\n"
     "        // returns false for it.\n"
     "        static const bool tlCullOn = tlWpbR2On(\"cull\");\n"
     "        if (tlCullOn && mObjectsByName.empty() && getChildren().empty() &&\n"
     "            !(mCreator && mCreator->getDebugDrawer()))\n"
     "            return;\n"
     "        // wpb r2 bounds: a stale node has no merged box and no objects of its own; each child is tested\n"
     "        // against its own box below. (A box inside a box the frustum rejects is rejected too: the same\n"
     "        // objects are queued, in the same order.)\n"
     "        const bool tlStale = mTlBoundsStale;\n"
     "        if (tlStale)\n"
     "        {\n"
     "            if (tlWpbCheck())\n"
     "                _tlCheckCull(cam);\n"
     "        }\n"
     "        else if ((tlCullOn && mWorldAABB.isNull()) || !cam->isVisible(mWorldAABB))\n"
     "            return;\n"
     "#else\n"
     "        // Check self visible\n"
     "        if (!cam->isVisible(mWorldAABB))\n"
     "            return;\n" +
     E)

once(SN_C,
     "        if (mCreator && mCreator->getDebugDrawer())\n"
     "        {\n"
     "            mCreator->getDebugDrawer()->drawSceneNode(this);\n"
     "        }\n",
     "        if (mCreator && mCreator->getDebugDrawer())\n"
     "        {\n" +
     A +
     "            // a stale node is drawn only when its exact box is visible, as before\n"
     "            if (!tlStale || cam->isVisible(_getWorldAABB()))\n"
     "                mCreator->getDebugDrawer()->drawSceneNode(this);\n"
     "#else\n"
     "            mCreator->getDebugDrawer()->drawSceneNode(this);\n" +
     E +
     "        }\n")

# =================================================================================================================
# Part qclear: QueuedRenderableCollection::acceptVisitorGrouped (wpe already clears only the touched lists)
# =================================================================================================================
once(RQ_H,
     "        std::vector<PassGroupRenderableMap::value_type*> mTlTouched;\n",
     "        /// (wpb r2 qclear: mutable, acceptVisitorGrouped sorts it into the map's order before visiting)\n"
     "        mutable std::vector<PassGroupRenderableMap::value_type*> mTlTouched;\n")

once(RQ_C,
     "#endif\n"
     "namespace Ogre {\n",
     "#endif\n" +
     SWITCH +
     A +
     "namespace {\n"
     "// TL_WPB_CHECK: the visited (pass, count) sequence against a full walk of the map, first 20000 visits.\n"
     "template <class Map, class Touched>\n"
     "void tlCheckGrouped(const Map& grouped, const Touched& touched)\n"
     "{\n"
     "    static unsigned long visits = 0, bad = 0;\n"
     "    if (visits >= 20000)\n"
     "        return;\n"
     "    ++visits;\n"
     "    std::vector<std::pair<const void*, size_t>> full, part;\n"
     "    for (const auto& e : grouped)\n"
     "        if (!e.second.empty())\n"
     "            full.emplace_back(e.first, e.second.size());\n"
     "    const void* prev = nullptr;\n"
     "    for (const auto* e : touched)\n"
     "    {\n"
     "        if (e == prev || e->second.empty())\n"
     "            continue;\n"
     "        prev = e;\n"
     "        part.emplace_back(e->first, e->second.size());\n"
     "    }\n"
     "    if (full != part && ++bad <= 20)\n"
     "        tlWpbLog(\"qclear ERROR visit %lu: %zu lists visited, map walk %zu (map %zu entries)\", visits,\n"
     "                 part.size(), full.size(), grouped.size());\n"
     "    if (visits % 2000 == 0)\n"
     "        tlWpbLog(\"qclear visits=%lu errors=%lu (last: %zu lists of %zu map entries)\", visits, bad,\n"
     "                 part.size(), grouped.size());\n"
     "}\n"
     "}\n" +
     E +
     "namespace Ogre {\n")

once(RQ_C,
     "    void QueuedRenderableCollection::acceptVisitorGrouped(\n"
     "        QueuedRenderableVisitor* visitor) const\n"
     "    {\n",
     "    void QueuedRenderableCollection::acceptVisitorGrouped(\n"
     "        QueuedRenderableVisitor* visitor) const\n"
     "    {\n" +
     A +
     "        // Torchlight (RG353V, wpb r2 qclear): mGrouped keeps every pass ever queued; walking it (an rb-tree\n"
     "        // increment per pass) for every collection of every priority group of every queue group of every\n"
     "        // viewport cost more than the few lists filled. mTlTouched holds every non-empty list (wpe):\n"
     "        // sorted with the map's own comparator (pass hash, then the pass's serial: a strict total order\n"
     "        // on the distinct passes the map holds) it is the map's order, without the empty entries.\n"
     "        static const bool tlOn = tlWpbR2On(\"qclear\");\n"
     "        if (tlOn)\n"
     "        {\n"
     "            const auto tlLess = [this](const PassGroupRenderableMap::value_type* a,\n"
     "                                       const PassGroupRenderableMap::value_type* b)\n"
     "            { return mGrouped.key_comp()(a->first, b->first); };\n"
     "            if (!std::is_sorted(mTlTouched.begin(), mTlTouched.end(), tlLess))\n"
     "                std::sort(mTlTouched.begin(), mTlTouched.end(), tlLess);\n"
     "            if (tlWpbCheck())\n"
     "                tlCheckGrouped(mGrouped, mTlTouched);\n"
     "            const PassGroupRenderableMap::value_type* tlPrev = nullptr;\n"
     "            for (size_t i = 0; i < mTlTouched.size(); ++i)\n"
     "            {\n"
     "                PassGroupRenderableMap::value_type* e = mTlTouched[i];\n"
     "                // Fast bypass if this group is now empty (or listed twice)\n"
     "                if (e == tlPrev || e->second.empty())\n"
     "                    continue;\n"
     "                tlPrev = e;\n"
     "                visitor->visit(e->first, e->second);\n"
     "            }\n"
     "            return;\n"
     "        }\n" +
     E)

# =================================================================================================================
# Part rtss: ShaderGenerator::SGScheme
# =================================================================================================================
once(SG_H,
     "        // Current fog mode.\n"
     "        FogMode mFogMode;\n",
     "        // Current fog mode.\n"
     "        FogMode mFogMode;\n" +
     A +
     "        /// Torchlight (RG353V, wpb r2 rtss): the entries whose build flag may be set, in mTechniqueEntries'\n"
     "        /// order; unless mTlPendingAll (after invalidate: any may be, validate() walks them all).\n"
     "        std::vector<SGTechnique*> mTlPending;\n"
     "        bool mTlPendingAll = true;\n" +
     E)

once(SG_C,
     "#include \"OgreShaderPrecompiledHeaders.h\"\n",
     "#include \"OgreShaderPrecompiledHeaders.h\"\n" + SWITCH)

once(SG_C,
     "    mTechniqueEntries.push_back(techEntry);\n",
     "    mTechniqueEntries.push_back(techEntry);\n" +
     A +
     "    mTlPending.push_back(techEntry);\n" +
     E)

once(SG_C,
     "        if (curTechEntry == techEntry)\n"
     "        {\n"
     "            mTechniqueEntries.erase(itTech);\n"
     "            break;\n"
     "        }\n"
     "    }\n",
     "        if (curTechEntry == techEntry)\n"
     "        {\n"
     "            mTechniqueEntries.erase(itTech);\n"
     "            break;\n"
     "        }\n"
     "    }\n" +
     A +
     "    mTlPending.erase(std::remove(mTlPending.begin(), mTlPending.end(), techEntry), mTlPending.end());\n" +
     E)

once(SG_C,
     "            // Turn on the build destination technique flag.\n"
     "            curTechEntry->setBuildDestinationTechnique(true);\n",
     "            // Turn on the build destination technique flag.\n"
     "            curTechEntry->setBuildDestinationTechnique(true);\n" +
     A +
     "            mTlPendingAll = true;\n" +
     E)

once(SG_C,
     "    // Turn on the build destination technique flag of all techniques.\n",
     A +
     "    mTlPendingAll = true;\n" +
     E +
     "    // Turn on the build destination technique flag of all techniques.\n")

once(SG_C,
     "    // Build render state for each technique and acquire GPU programs.\n"
     "    for (SGTechnique* curTechEntry : mTechniqueEntries)\n"
     "    {\n"
     "        if (curTechEntry->getBuildDestinationTechnique())\n"
     "            curTechEntry->buildTargetRenderState();\n"
     "    }\n",
     A +
     "    // Torchlight (RG353V, wpb r2 rtss): the scheme goes out of date each time a material gets its shader\n"
     "    // technique (addTechniqueEntry), and this walked every technique of every material for the new ones.\n"
     "    // mTlPending holds every entry whose flag can be set (added since, or still flagged), in\n"
     "    // mTechniqueEntries' order: the same techniques are built in the same order.\n"
     "    static const bool tlOn = tlWpbR2On(\"rtss\");\n"
     "    static unsigned long tlOutOfDate = 0, tlFull = 0, tlBuilt = 0;\n"
     "    ++tlOutOfDate;\n"
     "    if (tlOn && !mTlPendingAll)\n"
     "    {\n"
     "        for (size_t i = 0; i < mTlPending.size(); ++i)\n"
     "        {\n"
     "            if (mTlPending[i]->getBuildDestinationTechnique())\n"
     "            {\n"
     "                mTlPending[i]->buildTargetRenderState();\n"
     "                ++tlBuilt;\n"
     "            }\n"
     "        }\n"
     "        mTlPending.erase(std::remove_if(mTlPending.begin(), mTlPending.end(),\n"
     "                                        [](SGTechnique* t) { return !t->getBuildDestinationTechnique(); }),\n"
     "                         mTlPending.end());\n"
     "        if (tlWpbCheck())\n"
     "            for (SGTechnique* t : mTechniqueEntries)\n"
     "                if (t->getBuildDestinationTechnique() &&\n"
     "                    std::find(mTlPending.begin(), mTlPending.end(), t) == mTlPending.end())\n"
     "                    tlWpbLog(\"rtss ERROR scheme %s: a flagged technique is not pending\", mName.c_str());\n"
     "    }\n"
     "    else\n"
     "    {\n"
     "        ++tlFull;\n"
     "        for (SGTechnique* curTechEntry : mTechniqueEntries)\n"
     "        {\n"
     "            if (curTechEntry->getBuildDestinationTechnique())\n"
     "            {\n"
     "                curTechEntry->buildTargetRenderState();\n"
     "                ++tlBuilt;\n"
     "            }\n"
     "        }\n"
     "        mTlPending.clear();\n"
     "        for (SGTechnique* t : mTechniqueEntries)\n"
     "            if (t->getBuildDestinationTechnique())\n"
     "                mTlPending.push_back(t);\n"
     "        mTlPendingAll = false;\n"
     "    }\n"
     "    if (tlWpbCheck() && tlOutOfDate % 100 == 1)\n"
     "        tlWpbLog(\"rtss scheme %s: out-of-date validates=%lu full walks=%lu techniques built=%lu entries=%zu\",\n"
     "                 mName.c_str(), tlOutOfDate, tlFull, tlBuilt, mTechniqueEntries.size());\n"
     "#else\n"
     "    // Build render state for each technique and acquire GPU programs.\n"
     "    for (SGTechnique* curTechEntry : mTechniqueEntries)\n"
     "    {\n"
     "        if (curTechEntry->getBuildDestinationTechnique())\n"
     "            curTechEntry->buildTargetRenderState();\n"
     "    }\n" +
     E)

once(SG_C,
     "        // area lights a costy, so we check whether there are any in the scene\n"
     "        bool haveAreaLights = false;\n"
     "        for (const Light* l : lightList)\n"
     "            haveAreaLights = haveAreaLights || l->getType() == Light::LT_RECTLIGHT;\n",
     "        // area lights a costy, so we check whether there are any in the scene\n"
     "        bool haveAreaLights = false;\n" +
     A +
     "        // Torchlight (RG353V, wpb r2 rtss): the answer is only read while the render state has no area\n"
     "        // lights yet, and the first one settles it (each light is a pointer chase, per viewport).\n"
     "        static const bool tlOn = tlWpbR2On(\"rtss\");\n"
     "        if (tlOn)\n"
     "        {\n"
     "            if (!curRenderState->haveAreaLights())\n"
     "                for (const Light* l : lightList)\n"
     "                    if (l->getType() == Light::LT_RECTLIGHT)\n"
     "                    {\n"
     "                        haveAreaLights = true;\n"
     "                        break;\n"
     "                    }\n"
     "        }\n"
     "        else\n" +
     E +
     "        for (const Light* l : lightList)\n"
     "            haveAreaLights = haveAreaLights || l->getType() == Light::LT_RECTLIGHT;\n")
