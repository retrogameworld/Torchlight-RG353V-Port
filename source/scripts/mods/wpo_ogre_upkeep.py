"""wpa round 3 (helper): OGRE per-frame scene upkeep on the RG353V. CPU work only: the same objects reach the
render queue in the same order, the same nodes are updated in the same order, the same shaders are built.
ArkOS only (OGRE_EGL_ARKOS). Runs after the shared mods (wpe_ogre_core.py, wpj_ogre_scene.py).

A/B switch: env TL_WPA_OFF (read once per call site into a static). Unset = all on; "1", "all" or "r3" = all
off; a comma list of tags turns parts off:
  kids  : a scene node with 32 children or more keeps a side array of its children's world boxes (centre and
          half size, as Frustum::isVisible computes them) plus their subtree visibility flags, in child order.
          A child marks its slot dirty at the end of every SceneNode::_updateBounds (the only writer of a
          non-stale mWorldAABB) and in setSubtreeVisibilityFlags; any change of the parent's child vector
          (add/remove/clear, Node::mTlChildGen) rebuilds the array. _findVisibleObjects of such a parent runs
          the subtree-flag test and the six plane tests (Plane::getSide on the culling frustum's planes after
          updateFrustumPlanes(), far plane skipped at far distance 0, null box rejected, infinite box
          accepted: Frustum::isVisible exactly) over the array and calls only the children that pass, in the
          original order. A stale child (wpb r2 bounds), a child of another scene manager, a camera or culling
          frustum of any class but Camera/Frustum, and the debug drawer take the old per-child calls.
  upd   : Node::mChildrenToUpdate (an rb-tree set ordered by serial: an allocation per request) becomes a
          vector with an index in the child for duplicate checks and swap-remove; it is sorted by serial
          before the walk, so the same children are updated in the same order.
  rtss3 : SGScheme::synchronizeWithLightSettings skips the per-viewport walk of the lights affecting the
          frustum looking for area lights when the scene manager, its lights dirty counter (bumped by
          updateCachedLightInfos whenever the list, a light's type included, changes) and the list's
          size and storage are those of the last walk that found none; SGScheme::validate(material, group)
          looks only at the pending entries (wpb r2's mTlPending: every flagged entry, in mTechniqueEntries'
          order) instead of every technique entry of every material.
Verification: TL_WPA_CHECK=1 logs (stderr and Ogre.log) every difference: kids (per child: array verdict vs the
old early-outs and cam->isVisible(child box), slot box vs the child's box), upd (sorted vector vs set order is
by construction; a duplicate in the vector), rtss3 (cached area-light answer vs the walk; validate(material)
match vs the full walk)."""
import pathlib
import sys

from _modlib import edit

O = "external/ogre/"
N_H = O + "OgreMain/include/OgreNode.h"
N_C = O + "OgreMain/src/OgreNode.cpp"
SN_H = O + "OgreMain/include/OgreSceneNode.h"
SN_C = O + "OgreMain/src/OgreSceneNode.cpp"
FR_H = O + "OgreMain/include/OgreFrustum.h"
SG_H = O + "Components/RTShaderSystem/include/OgreShaderGenerator.h"
SG_C = O + "Components/RTShaderSystem/src/OgreShaderGenerator.cpp"

A = "#if defined(OGRE_EGL_ARKOS)\n"
E = "#endif\n"


def once(rel, old, new):
    """edit() that is also a no-op on a second run when old is part of new."""
    text = (pathlib.Path(sys.argv[1]) / rel).read_text(encoding="utf-8")
    if new in text:
        return
    edit(rel, old, new)


def once_all(rel, old, new, count):
    """Replace every one of exactly count occurrences of old; a no-op once applied (marker: new)."""
    path = pathlib.Path(sys.argv[1]) / rel
    text = path.read_text(encoding="utf-8")
    if new in text:
        return
    found = text.count(old)
    if found != count:
        sys.exit(f"wpa.py: {rel}: expected {count} of {old!r}, found {found}")
    path.write_text(text.replace(old, new), encoding="utf-8")


INCLUDES = (
    "#if defined(OGRE_EGL_ARKOS)\n"
    "#include <algorithm>\n"
    "#include <cstdarg>\n"
    "#include <cstdio>\n"
    "#include <cstdlib>\n"
    "#include <cstring>\n"
    "#include <typeinfo>\n"
    "#include <vector>\n"
    "#endif\n")

SWITCH = (
    "#if defined(OGRE_EGL_ARKOS)\n"
    "namespace {\n"
    "// TL wpa r3 (RG353V): A/B switch, read once by each caller into a static. TL_WPA_OFF unset = on;\n"
    "// \"1\"/\"all\"/\"r3\" = everything off; a comma list of tags (kids, upd, rtss3) turns those parts off.\n"
    "[[maybe_unused]] bool tlWpaOn(const char* part)\n"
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
    "        if ((len == n && !std::strncmp(p, part, n)) || (len == 2 && !std::strncmp(p, \"r3\", 2)))\n"
    "            return false;\n"
    "        if (!e)\n"
    "            break;\n"
    "        p = e + 1;\n"
    "    }\n"
    "    return true;\n"
    "}\n"
    "// TL_WPA_CHECK=1: verify this round's parts against the stock computation and log every difference.\n"
    "[[maybe_unused]] bool tlWpaCheck()\n"
    "{\n"
    "    static const bool on = [] {\n"
    "        const char* c = std::getenv(\"TL_WPA_CHECK\");\n"
    "        return c && *c && std::strcmp(c, \"0\") != 0;\n"
    "    }();\n"
    "    return on;\n"
    "}\n"
    "[[maybe_unused]] void tlWpaLog(const char* fmt, ...)\n"
    "{\n"
    "    char buf[512];\n"
    "    va_list ap;\n"
    "    va_start(ap, fmt);\n"
    "    std::vsnprintf(buf, sizeof(buf), fmt, ap);\n"
    "    va_end(ap);\n"
    "    std::fprintf(stderr, \"TL wpa check: %s\\n\", buf);\n"
    "    if (auto* lm = Ogre::LogManager::getSingletonPtr())\n"
    "        lm->logMessage(Ogre::String(\"TL wpa check: \") + buf);\n"
    "}\n"
    "}\n"
    "#endif // TL wpa r3 switch\n")

# =================================================================================================================
# Part upd (and the child-vector generation for part kids): Node
# =================================================================================================================
once(N_H,
     "        /// List of children which need updating, used if self is not out of date but children are\n"
     "        ChildUpdateSet mChildrenToUpdate;\n",
     "        /// List of children which need updating, used if self is not out of date but children are\n"
     "        ChildUpdateSet mChildrenToUpdate;\n" +
     A +
     "        /// Torchlight (RG353V, wpa r3 upd): mChildrenToUpdate as a vector (no tree node allocated per\n"
     "        /// request); sorted by serial before the walk (SerialLess), so the same children are updated in the\n"
     "        /// same order. mTlUpdIdx is this node's index in its parent's mTlUpd (checked, never trusted).\n"
     "        std::vector<Node*> mTlUpd;\n"
     "        uint32 mTlUpdIdx = 0xFFFFFFFF;\n"
     "        bool tlUpdHas(const Node* child) const\n"
     "        {\n"
     "            return child->mTlUpdIdx < mTlUpd.size() && mTlUpd[child->mTlUpdIdx] == child;\n"
     "        }\n"
     "        /// Torchlight (RG353V, wpa r3 kids): bumped by every change of mChildren (SceneNode's side array)\n"
     "        uint32 mTlChildGen = 0;\n" +
     E)

once(N_C,
     "#include \"OgreStableHeaders.h\"\n"
     "\n"
     "namespace Ogre {\n"
     "\n"
     "    Node::QueuedUpdates Node::msQueuedUpdates;\n",
     "#include \"OgreStableHeaders.h\"\n" +
     INCLUDES + SWITCH +
     A +
     "namespace {\n"
     "bool tlUpdOn()\n"
     "{\n"
     "    static const bool on = tlWpaOn(\"upd\");\n"
     "    return on;\n"
     "}\n"
     "}\n" +
     E +
     "\n"
     "namespace Ogre {\n"
     "\n"
     "    Node::QueuedUpdates Node::msQueuedUpdates;\n")

GEN = "\n#if defined(OGRE_EGL_ARKOS)\n        ++mTlChildGen;\n#endif\n"
once_all(N_C, "mChildren.push_back(child);\n", "mChildren.push_back(child);" + GEN, 1)
once_all(N_C, "mChildren.pop_back();\n", "mChildren.pop_back();" + GEN, 3)
once_all(N_C, "mChildren.clear();\n", "mChildren.clear();" + GEN, 1)
once_all(SN_C, "mChildren.clear();\n", "mChildren.clear();" + GEN, 2)

CLR = "\n#if defined(OGRE_EGL_ARKOS)\n            mTlUpd.clear();\n#endif\n"
once_all(N_C, "mChildrenToUpdate.clear();\n", "mChildrenToUpdate.clear();" + CLR, 3)

once(N_C,
     "                // Just update selected children\n"
     "                ChildUpdateSet::iterator it, itend;\n",
     A +
     "                // Torchlight (RG353V, wpa r3 upd): the vector, in serial order as the set (serials are\n"
     "                // unique); the set stays empty while this is on.\n"
     "                if (tlUpdOn() && !mTlUpd.empty())\n"
     "                {\n"
     "                    if (!std::is_sorted(mTlUpd.begin(), mTlUpd.end(), SerialLess()))\n"
     "                    {\n"
     "                        std::sort(mTlUpd.begin(), mTlUpd.end(), SerialLess());\n"
     "                        for (size_t i = 0; i < mTlUpd.size(); ++i)\n"
     "                            mTlUpd[i]->mTlUpdIdx = uint32(i);\n"
     "                    }\n"
     "                    if (tlWpaCheck())\n"
     "                    {\n"
     "                        for (size_t i = 1; i < mTlUpd.size(); ++i)\n"
     "                            if (!SerialLess()(mTlUpd[i - 1], mTlUpd[i]))\n"
     "                                tlWpaLog(\"upd ERROR node '%s': child update list not strictly ordered\",\n"
     "                                         mName.c_str());\n"
     "                        if (!mChildrenToUpdate.empty())\n"
     "                            tlWpaLog(\"upd ERROR node '%s': the set is not empty\", mName.c_str());\n"
     "                    }\n"
     "                    for (size_t i = 0; i < mTlUpd.size(); ++i)\n"
     "                        mTlUpd[i]->_update(true, false);\n"
     "                }\n" +
     E +
     "                // Just update selected children\n"
     "                ChildUpdateSet::iterator it, itend;\n")

once(N_C,
     "        mChildrenToUpdate.insert(child);\n",
     A +
     "        if (tlUpdOn())\n"
     "        {\n"
     "            if (!tlUpdHas(child))\n"
     "            {\n"
     "                child->mTlUpdIdx = uint32(mTlUpd.size());\n"
     "                mTlUpd.push_back(child);\n"
     "            }\n"
     "        }\n"
     "        else\n" +
     E +
     "        mChildrenToUpdate.insert(child);\n")

once(N_C,
     "        mChildrenToUpdate.erase(child);\n"
     "\n"
     "        // Propagate this up if we're done\n"
     "        if (mChildrenToUpdate.empty() && mParent && !mNeedChildUpdate)\n",
     A +
     "        if (tlUpdOn() && tlUpdHas(child))\n"
     "        {\n"
     "            const uint32 i = child->mTlUpdIdx;\n"
     "            Node* last = mTlUpd.back();\n"
     "            mTlUpd[i] = last;\n"
     "            last->mTlUpdIdx = i;\n"
     "            mTlUpd.pop_back();\n"
     "            child->mTlUpdIdx = 0xFFFFFFFF;\n"
     "        }\n" +
     E +
     "        mChildrenToUpdate.erase(child);\n"
     "\n"
     "        // Propagate this up if we're done\n" +
     A +
     "        if (mChildrenToUpdate.empty() && mTlUpd.empty() && mParent && !mNeedChildUpdate)\n"
     "#else\n"
     "        if (mChildrenToUpdate.empty() && mParent && !mNeedChildUpdate)\n" +
     E)

# =================================================================================================================
# Part kids: SceneNode side array of the children's boxes; Frustum accessor
# =================================================================================================================
once(FR_H,
     "        virtual float getFarClipDistance(void) const { return mFarDist; }\n",
     "        virtual float getFarClipDistance(void) const { return mFarDist; }\n" +
     A +
     "        /// Torchlight (RG353V, wpa r3 kids): the planes and the far distance Frustum::isVisible tests,\n"
     "        /// after updateFrustumPlanes() as there.\n"
     "        const Plane* _tlCullPlanes(float& farDist) const\n"
     "        {\n"
     "            updateFrustumPlanes();\n"
     "            farDist = mFarDist;\n"
     "            return mFrustumPlanes;\n"
     "        }\n" +
     E)

once(SN_H,
     "        uint32 mSubtreeVisibilityFlags;\n",
     "        uint32 mSubtreeVisibilityFlags;\n" +
     A +
     "        /// Torchlight (RG353V, wpa r3 kids): for a node with many children, each child's box (centre and\n"
     "        /// half size, as Frustum::isVisible derives them) and subtree flags, in child order. A child marks\n"
     "        /// its slot (mTlSlot) dirty when its box or flags change; a change of mChildren (mTlChildGen)\n"
     "        /// rebuilds the array.\n"
     "        struct TlKid\n"
     "        {\n"
     "            Vector3 centre;\n"
     "            Vector3 half;\n"
     "            uint32 flags;\n"
     "            uint32 kind; // 0 skip (null box), 1 test the box, 2 visible (infinite), 3 call the child\n"
     "        };\n"
     "        mutable std::vector<TlKid> mTlKids;\n"
     "        mutable std::vector<uint32> mTlKidsDirty;\n"
     "        mutable uint32 mTlKidsGen = 0;\n"
     "        mutable bool mTlKidsValid = false;\n"
     "        mutable uint32 mTlSlot = 0xFFFFFFFF;\n"
     "        /// tell the parent's side array this node's box or flags changed\n"
     "        void _tlMarkSlot(void) const;\n"
     "        void _tlFillKid(size_t i) const;\n"
     "        /// the children walk of _findVisibleObjects over the side array; false: take the old walk\n"
     "        bool _tlFindKids(Camera* cam, RenderQueue* queue, VisibleObjectsBoundsInfo* visibleBounds,\n"
     "                         bool displayNodes, bool onlyShadowCasters);\n" +
     E)

once(SN_H,
     "        void setSubtreeVisibilityFlags(uint32 flags) { mSubtreeVisibilityFlags = flags; }\n",
     A +
     "        void setSubtreeVisibilityFlags(uint32 flags)\n"
     "        {\n"
     "            mSubtreeVisibilityFlags = flags;\n"
     "            _tlMarkSlot();\n"
     "        }\n"
     "#else\n"
     "        void setSubtreeVisibilityFlags(uint32 flags) { mSubtreeVisibilityFlags = flags; }\n" +
     E)

once(SN_C,
     "#endif // TL wpb r2 switch\n",
     "#endif // TL wpb r2 switch\n" + INCLUDES + SWITCH)

once(SN_C,
     "    void SceneNode::_updateBounds(void)\n"
     "    {\n",
     "    void SceneNode::_updateBounds(void)\n"
     "    {\n" +
     A +
     "        // Torchlight (RG353V, wpa r3 kids): every return below leaves mWorldAABB/mTlBoundsStale as the\n"
     "        // parent's side array must see them.\n"
     "        struct TlMarkOnExit\n"
     "        {\n"
     "            const SceneNode* n;\n"
     "            ~TlMarkOnExit() { n->_tlMarkSlot(); }\n"
     "        } tlMarkOnExit{this};\n" +
     E)

once(SN_C,
     "        if (includeChildren)\n"
     "        {\n"
     "            for (auto child : getChildren())\n"
     "            {\n"
     "                SceneNode* sceneChild = static_cast<SceneNode*>(child);\n"
     "                sceneChild->_findVisibleObjects(cam, queue, visibleBounds, includeChildren, \n"
     "                    displayNodes, onlyShadowCasters);\n"
     "            }\n"
     "        }\n",
     "        if (includeChildren)\n"
     "        {\n" +
     A +
     "            if (!_tlFindKids(cam, queue, visibleBounds, displayNodes, onlyShadowCasters))\n" +
     E +
     "            for (auto child : getChildren())\n"
     "            {\n"
     "                SceneNode* sceneChild = static_cast<SceneNode*>(child);\n"
     "                sceneChild->_findVisibleObjects(cam, queue, visibleBounds, includeChildren, \n"
     "                    displayNodes, onlyShadowCasters);\n"
     "            }\n"
     "        }\n")

once(SN_C,
     "    //-----------------------------------------------------------------------\n"
     "    void SceneNode::_tlRecomputeBounds(void) const\n",
     "    //-----------------------------------------------------------------------\n"
     "    void SceneNode::_tlMarkSlot(void) const\n"
     "    {\n"
     "        const SceneNode* p = static_cast<const SceneNode*>(mParent);\n"
     "        if (!p || !p->mTlKidsValid)\n"
     "            return;\n"
     "        const ChildNodeMap& kids = p->getChildren();\n"
     "        if (mTlSlot < p->mTlKids.size() && mTlSlot < kids.size() && kids[mTlSlot] == this &&\n"
     "            p->mTlKidsDirty.size() < p->mTlKids.size())\n"
     "            p->mTlKidsDirty.push_back(mTlSlot);\n"
     "        else\n"
     "            p->mTlKidsValid = false;\n"
     "    }\n"
     "    //-----------------------------------------------------------------------\n"
     "    void SceneNode::_tlFillKid(size_t i) const\n"
     "    {\n"
     "        const SceneNode* c = static_cast<const SceneNode*>(getChildren()[i]);\n"
     "        c->mTlSlot = uint32(i);\n"
     "        TlKid& k = mTlKids[i];\n"
     "        k.flags = c->mSubtreeVisibilityFlags;\n"
     "        if (c->mCreator != mCreator)\n"
     "        {\n"
     "            k.flags = 0xFFFFFFFF; // its own creator's mask: the child tests it itself\n"
     "            k.kind = 3;\n"
     "        }\n"
     "        else if (c->mTlBoundsStale)\n"
     "            k.kind = 3; // no merged box: the child walks its own children\n"
     "        else if (c->mWorldAABB.isNull())\n"
     "            k.kind = 0;\n"
     "        else if (c->mWorldAABB.isInfinite())\n"
     "            k.kind = 2;\n"
     "        else\n"
     "        {\n"
     "            k.kind = 1;\n"
     "            k.centre = c->mWorldAABB.getCenter();\n"
     "            k.half = c->mWorldAABB.getHalfSize();\n"
     "        }\n"
     "    }\n"
     "    //-----------------------------------------------------------------------\n"
     "    bool SceneNode::_tlFindKids(Camera* cam, RenderQueue* queue, VisibleObjectsBoundsInfo* visibleBounds,\n"
     "                                bool displayNodes, bool onlyShadowCasters)\n"
     "    {\n"
     "        // Torchlight (RG353V, wpa r3 kids): the game hangs thousands of nodes under a few holders, and\n"
     "        // each camera of the frame (main view, light map, shadow map) called into every child for the\n"
     "        // subtree-flag test, the box test (a virtual Camera::isVisible) and a return: several cache\n"
     "        // misses per child. The same tests run here over a contiguous array of the children's boxes,\n"
     "        // and only the children that pass are called, in child order: the same objects are queued in\n"
     "        // the same order.\n"
     "        static const bool tlOn = tlWpaOn(\"kids\");\n"
     "        static const bool tlCull = tlWpbR2On(\"cull\");\n"
     "        const ChildNodeMap& kids = getChildren();\n"
     "        if (!tlOn || kids.size() < 32 || !mCreator || mCreator->getDebugDrawer())\n"
     "            return false;\n"
     "        // Camera::isVisible(box): the culling frustum's Frustum::isVisible, else its own\n"
     "        if (typeid(*cam) != typeid(Camera))\n"
     "            return false;\n"
     "        const Frustum* f = cam->getCullingFrustum();\n"
     "        if (!f)\n"
     "            f = cam;\n"
     "        else if (typeid(*f) == typeid(Camera))\n"
     "        {\n"
     "            if (static_cast<const Camera*>(f)->getCullingFrustum())\n"
     "                return false;\n"
     "        }\n"
     "        else if (typeid(*f) != typeid(Frustum))\n"
     "            return false;\n"
     "\n"
     "        const size_t n = kids.size();\n"
     "        if (!mTlKidsValid || mTlKidsGen != mTlChildGen || mTlKids.size() != n)\n"
     "        {\n"
     "            mTlKids.resize(n);\n"
     "            for (size_t i = 0; i < n; ++i)\n"
     "                _tlFillKid(i);\n"
     "            mTlKidsDirty.clear();\n"
     "            mTlKidsGen = mTlChildGen;\n"
     "            mTlKidsValid = true;\n"
     "        }\n"
     "        else if (!mTlKidsDirty.empty())\n"
     "        {\n"
     "            for (uint32 i : mTlKidsDirty)\n"
     "                if (i < n)\n"
     "                    _tlFillKid(i);\n"
     "            mTlKidsDirty.clear();\n"
     "        }\n"
     "\n"
     "        float farDist = 0;\n"
     "        const Plane* planes = f->_tlCullPlanes(farDist);\n"
     "        const bool skipFar = farDist == 0;\n"
     "        const uint32 mask = mCreator->_getCombinedVisibilityMask();\n"
     "        const bool check = tlWpaCheck();\n"
     "        static unsigned long tlCalls = 0, tlTested = 0, tlPassed = 0, tlErrors = 0, tlExtra = 0;\n"
     "        for (size_t i = 0; i < n; ++i)\n"
     "        {\n"
     "            const TlKid& k = mTlKids[i];\n"
     "            bool call;\n"
     "            if (k.flags != 0xFFFFFFFF && !(k.flags & mask))\n"
     "                call = false;\n"
     "            else if (k.kind == 1)\n"
     "            {\n"
     "                call = true;\n"
     "                for (int p = 0; p < 6; ++p)\n"
     "                {\n"
     "                    if (p == FRUSTUM_PLANE_FAR && skipFar)\n"
     "                        continue;\n"
     "                    if (planes[p].getSide(k.centre, k.half) == Plane::NEGATIVE_SIDE)\n"
     "                    {\n"
     "                        call = false;\n"
     "                        break;\n"
     "                    }\n"
     "                }\n"
     "            }\n"
     "            else\n"
     "                call = k.kind != 0;\n"
     "            SceneNode* c = static_cast<SceneNode*>(kids[i]);\n"
     "            if (check)\n"
     "            {\n"
     "                ++tlTested;\n"
     "                const AxisAlignedBox& box = c->mWorldAABB;\n"
     "                const bool oldSkip =\n"
     "                    (c->mSubtreeVisibilityFlags != 0xFFFFFFFF && c->mCreator &&\n"
     "                     !(c->mSubtreeVisibilityFlags & c->mCreator->_getCombinedVisibilityMask())) ||\n"
     "                    (tlCull && c->mObjectsByName.empty() && c->getChildren().empty()) ||\n"
     "                    (!c->mTlBoundsStale && ((tlCull && box.isNull()) || !cam->isVisible(box)));\n"
     "                if (!call && !oldSkip && ++tlErrors <= 20)\n"
     "                    tlWpaLog(\"kids ERROR node '%s' child %zu '%s': the array skips a child the old walk \"\n"
     "                             \"visits (kind %u)\", mName.c_str(), i, c->getName().c_str(), k.kind);\n"
     "                if (k.kind == 1 && !c->mTlBoundsStale &&\n"
     "                    (box.isNull() || box.isInfinite() || !(box.getCenter() == k.centre) ||\n"
     "                     !(box.getHalfSize() == k.half)) && ++tlErrors <= 20)\n"
     "                    tlWpaLog(\"kids ERROR node '%s' child %zu '%s': slot box out of date\", mName.c_str(), i,\n"
     "                             c->getName().c_str());\n"
     "                if (k.kind == 1 && !c->mTlBoundsStale && !box.isNull() && !box.isInfinite() &&\n"
     "                    (k.flags == 0xFFFFFFFF || (k.flags & mask)) && call != cam->isVisible(box) &&\n"
     "                    ++tlErrors <= 20)\n"
     "                    tlWpaLog(\"kids ERROR node '%s' child %zu: plane test %d, Camera::isVisible %d\",\n"
     "                             mName.c_str(), i, int(call), int(!call));\n"
     "                if (call && oldSkip)\n"
     "                    ++tlExtra;\n"
     "            }\n"
     "            if (call)\n"
     "            {\n"
     "                ++tlPassed;\n"
     "                c->_findVisibleObjects(cam, queue, visibleBounds, true, displayNodes, onlyShadowCasters);\n"
     "            }\n"
     "        }\n"
     "        if (check && ++tlCalls % 2000 == 0)\n"
     "            tlWpaLog(\"kids walks=%lu children tested=%lu called=%lu (old walk returned at once: %lu) \"\n"
     "                     \"errors=%lu\", tlCalls, tlTested, tlPassed, tlExtra, tlErrors);\n"
     "        return true;\n"
     "    }\n"
     "    //-----------------------------------------------------------------------\n"
     "    void SceneNode::_tlRecomputeBounds(void) const\n")

# =================================================================================================================
# Part rtss3: SGScheme
# =================================================================================================================
once(SG_H,
     "        bool mTlPendingAll = true;\n",
     "        bool mTlPendingAll = true;\n"
     "        /// Torchlight (RG353V, wpa r3 rtss3): the lights-affecting-frustum list the last area-light walk\n"
     "        /// found none in (scene manager, its lights dirty counter, the list's size and storage).\n"
     "        const SceneManager* mTlLightSM = nullptr;\n"
     "        unsigned long mTlLightCounter = 0;\n"
     "        size_t mTlLightSize = 0;\n"
     "        const void* mTlLightData = nullptr;\n"
     "        bool mTlLightValid = false;\n")

once(SG_C,
     "#endif // TL wpb r2 switch\n",
     "#endif // TL wpb r2 switch\n" + SWITCH)

once(SG_C,
     "        if (tlOn)\n"
     "        {\n"
     "            if (!curRenderState->haveAreaLights())\n"
     "                for (const Light* l : lightList)\n"
     "                    if (l->getType() == Light::LT_RECTLIGHT)\n"
     "                    {\n"
     "                        haveAreaLights = true;\n"
     "                        break;\n"
     "                    }\n"
     "        }\n",
     "        // Torchlight (RG353V, wpa r3 rtss3): the list is rebuilt (and the scene manager's lights dirty\n"
     "        // counter bumped) whenever a light, its type included, enters, leaves or changes; while the\n"
     "        // counter, the size and the storage are those of the last walk that found no area light, the\n"
     "        // answer is the same.\n"
     "        static const bool tlCacheOn = tlWpaOn(\"rtss3\");\n"
     "        const bool tlSame = tlCacheOn && mTlLightValid && mTlLightSM == sceneManager &&\n"
     "                            mTlLightCounter == sceneManager->_getLightsDirtyCounter() &&\n"
     "                            mTlLightSize == lightList.size() && mTlLightData == lightList.data();\n"
     "        if (tlOn && tlSame && !curRenderState->haveAreaLights())\n"
     "        {\n"
     "            if (tlWpaCheck())\n"
     "                for (const Light* l : lightList)\n"
     "                    if (l->getType() == Light::LT_RECTLIGHT)\n"
     "                        tlWpaLog(\"rtss3 ERROR scheme %s: a cached walk missed an area light\", mName.c_str());\n"
     "        }\n"
     "        else if (tlOn)\n"
     "        {\n"
     "            if (!curRenderState->haveAreaLights())\n"
     "            {\n"
     "                for (const Light* l : lightList)\n"
     "                    if (l->getType() == Light::LT_RECTLIGHT)\n"
     "                    {\n"
     "                        haveAreaLights = true;\n"
     "                        break;\n"
     "                    }\n"
     "                mTlLightValid = !haveAreaLights;\n"
     "                mTlLightSM = sceneManager;\n"
     "                mTlLightCounter = sceneManager->_getLightsDirtyCounter();\n"
     "                mTlLightSize = lightList.size();\n"
     "                mTlLightData = lightList.data();\n"
     "            }\n"
     "        }\n")

VH = ("bool ShaderGenerator::SGScheme::validate(const String& materialName, const String& groupName)\n"
      "{\n"
      "    // Synchronize with light settings.\n"
      "    synchronizeWithLightSettings();\n"
      "\n"
      "    // Synchronize with fog settings.\n"
      "    synchronizeWithFogSettings();\n"
      "\n")
once(SG_C,
     VH +
     "    // Find the desired technique.\n"
     "    bool doAutoDetect = groupName == ResourceGroupManager::AUTODETECT_RESOURCE_GROUP_NAME;\n"
     "    for (auto *t : mTechniqueEntries)\n"
     "    {\n",
     VH +
     "    // Find the desired technique.\n"
     "    bool doAutoDetect = groupName == ResourceGroupManager::AUTODETECT_RESOURCE_GROUP_NAME;\n" +
     A +
     "    // Torchlight (RG353V, wpa r3 rtss3): only a flagged entry can match, and while !mTlPendingAll every\n"
     "    // flagged entry is in mTlPending, in mTechniqueEntries' order (wpb r2): the same first match.\n"
     "    static const bool tlOn = tlWpaOn(\"rtss3\") && tlWpbR2On(\"rtss\");\n"
     "    const bool tlPending = tlOn && !mTlPendingAll;\n"
     "    SGTechnique* tlFull = nullptr;\n"
     "    if (tlPending && tlWpaCheck())\n"
     "        for (auto *t : mTechniqueEntries)\n"
     "        {\n"
     "            const SGMaterial* m = t->getParent();\n"
     "            if (m->getMaterialName() == materialName && (doAutoDetect || m->getGroupName() == groupName) &&\n"
     "                t->getBuildDestinationTechnique())\n"
     "            {\n"
     "                tlFull = t;\n"
     "                break;\n"
     "            }\n"
     "        }\n"
     "    bool tlFound = false;\n"
     "    for (auto *t : (tlPending ? mTlPending : mTechniqueEntries))\n"
     "    {\n"
     "        const SGMaterial* curMat = t->getParent();\n"
     "        if ((curMat->getMaterialName() == materialName) &&\n"
     "            ((doAutoDetect == true) || (curMat->getGroupName() == groupName)) && (t->getBuildDestinationTechnique())) {\n"
     "            if (tlPending && tlWpaCheck() && t != tlFull)\n"
     "                tlWpaLog(\"rtss3 ERROR scheme %s: validate(%s) matched another entry than the full walk\",\n"
     "                         mName.c_str(), materialName.c_str());\n"
     "            t->buildTargetRenderState();\n"
     "            tlFound = true;\n"
     "            break;\n"
     "        }\n"
     "    }\n"
     "    if (tlPending && tlWpaCheck() && !tlFound && tlFull)\n"
     "        tlWpaLog(\"rtss3 ERROR scheme %s: validate(%s) missed an entry\", mName.c_str(), materialName.c_str());\n"
     "    // (with tlPending false the loop above was the stock walk)\n"
     "    return tlFound;\n" +
     E +
     "    for (auto *t : mTechniqueEntries)\n"
     "    {\n")
