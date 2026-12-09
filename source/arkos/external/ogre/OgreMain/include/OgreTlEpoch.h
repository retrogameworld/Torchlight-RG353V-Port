// Torchlight (RG353V, wpd round 3, part "r3skin"): one counter, bumped whenever something changes
// that can change which technique a sub-entity draws with, whether that technique's vertex program
// skins, or an entity's sub-entities: materials compiled, loaded, unloaded or flagged for a
// recompile, techniques made, removed or copied, passes made or moved, a pass's programs set, a
// program's skeletal flag changed, a sub-entity given another material, an entity (de)initialised.
// GpuSkinning::step() skips its walk while it stands still. Main thread only; never decreases.
#ifndef __OgreTlEpoch_H__
#define __OgreTlEpoch_H__

#include "OgrePrerequisites.h"

#if defined(OGRE_EGL_ARKOS)
namespace Ogre {
    /// Defined in OgreMaterial.cpp.
    extern _OgreExport unsigned long gTlEpoch;
    inline void _tlBumpEpoch(void) { ++gTlEpoch; }
    inline unsigned long _tlEpoch(void) { return gTlEpoch; }
}
#endif

#endif
