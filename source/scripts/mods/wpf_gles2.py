"""wpb (helper): GLES2 render system, fewer GL calls and less CPU per draw. ArkOS only (OGRE_EGL_ARKOS).
A/B switch: env TL_WPB_OFF (read once). Unset = all on; "1" or "all" = all off; a comma list of part tags
(state, uniform, vao, tex) turns only those parts off.
  state   : redundant-state filter in GLES2RenderSystem (blend, depth, depth bias, cull/front face,
            alpha-to-coverage), glActiveTexture and glUseProgram filters.
  uniform : per-stage uniform lists, byte compare against what this GL program already holds,
            no shared_ptr copies per draw.
  vao     : cheap VAO needsUpdate check, no glBindVertexArray when that VAO is already bound.
  tex     : no load/touch walk for loaded textures, no TexturePtr copies per texture unit."""
from _modlib import edit

O = "external/ogre/"
RS_CPP = O + "RenderSystems/GLES2/src/OgreGLES2RenderSystem.cpp"
RS_H = O + "RenderSystems/GLES2/include/OgreGLES2RenderSystem.h"
SC_CPP = O + "RenderSystems/GLES2/src/OgreGLES2StateCacheManager.cpp"
SC_H = O + "RenderSystems/GLES2/include/OgreGLES2StateCacheManager.h"
LP_CPP = O + "RenderSystems/GLES2/src/GLSLES/src/OgreGLSLESLinkProgram.cpp"
LP_H = O + "RenderSystems/GLES2/src/GLSLES/include/OgreGLSLESLinkProgram.h"
VAO_CPP = O + "RenderSystems/GLSupport/src/OgreGLVertexArrayObject.cpp"
VAO_H = O + "RenderSystems/GLSupport/include/OgreGLVertexArrayObject.h"
ORS_CPP = O + "OgreMain/src/OgreRenderSystem.cpp"
TUS_CPP = O + "OgreMain/src/OgreTextureUnitState.cpp"


def prelude(flags):
    """The TL_WPB_OFF parser plus one flag per part used in this file (anonymous namespace)."""
    lines = "".join(f'const bool kTlWpb{t.capitalize()} = tlWpbOn("{t}");\n' for t in flags)
    return (
        "#if defined(OGRE_EGL_ARKOS)\n"
        "#include <cstdlib>\n"
        "#include <cstring>\n"
        "namespace {\n"
        "// TL wpb (ArkOS): A/B switch, read once. TL_WPB_OFF unset = on; \"1\"/\"all\" = everything off;\n"
        "// a comma list of part tags (state, uniform, vao, tex) turns those parts off.\n"
        "bool tlWpbOn(const char* tag)\n"
        "{\n"
        "    const char* e = std::getenv(\"TL_WPB_OFF\");\n"
        "    if (!e || !*e)\n"
        "        return true;\n"
        "    if (!std::strcmp(e, \"1\") || !std::strcmp(e, \"all\"))\n"
        "        return false;\n"
        "    const size_t n = std::strlen(tag);\n"
        "    for (const char* p = e; *p;)\n"
        "    {\n"
        "        const char* q = std::strchr(p, ',');\n"
        "        const size_t len = q ? size_t(q - p) : std::strlen(p);\n"
        "        if (len == n && !std::strncmp(p, tag, n))\n"
        "            return false;\n"
        "        if (!q)\n"
        "            break;\n"
        "        p = q + 1;\n"
        "    }\n"
        "    return true;\n"
        "}\n"
        + lines +
        "}\n"
        "#endif\n\n"
    )


# ---------------------------------------------------------------- GLES2RenderSystem.h
edit(RS_H,
     "            /// State cache manager which responsible to reduce redundant state changes\n"
     "            GLES2StateCacheManager* mStateCacheManager;\n",
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            // TL wpb: the values the state setters last sent; an unchanged call returns before GL.\n"
     "            // Every flag is cleared by _tlInvalidateState (render target, frame end, clears, context).\n"
     "            bool mTlBlendValid = false, mTlDepthValid = false, mTlBiasValid = false;\n"
     "            bool mTlCullValid = false, mTlA2CValid = false;\n"
     "            ColourBlendState mTlBlend;\n"
     "            bool mTlDepthTest = false, mTlDepthWrite = false;\n"
     "            CompareFunction mTlDepthFunc = CMPF_ALWAYS_PASS;\n"
     "            float mTlBiasConst = 0.0f, mTlBiasSlope = 0.0f;\n"
     "            int mTlCullKey = 0;\n"
     "            bool mTlA2C = false;\n"
     "#endif\n"
     "            /// State cache manager which responsible to reduce redundant state changes\n"
     "            GLES2StateCacheManager* mStateCacheManager;\n")
edit(RS_H,
     "            GLES2StateCacheManager * _getStateCacheManager() { return mStateCacheManager; }\n",
     "            GLES2StateCacheManager * _getStateCacheManager() { return mStateCacheManager; }\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            /// TL wpb: forget every remembered GL state (the next setter call reaches GL).\n"
     "            void _tlInvalidateState();\n"
     "#endif\n")

# ---------------------------------------------------------------- GLES2RenderSystem.cpp
edit(RS_CPP,
     "#include \"OgreGLMultiRenderTarget.h\"\n\n#if OGRE_PLATFORM == OGRE_PLATFORM_APPLE_IOS\n",
     "#include \"OgreGLMultiRenderTarget.h\"\n\n"
     + prelude(["state", "uniform", "tex"]) +
     "#if OGRE_PLATFORM == OGRE_PLATFORM_APPLE_IOS\n")

# _setTexture: no TexturePtr copy, no touch() walk for a loaded texture (part tex)
edit(RS_CPP,
     "        mStateCacheManager->activateGLTextureUnit(stage);\n"
     "        if (enabled)\n"
     "        {\n"
     "            GLES2TexturePtr tex = static_pointer_cast<GLES2Texture>(texPtr);\n",
     "        mStateCacheManager->activateGLTextureUnit(stage);\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        if (enabled && kTlWpbTex)\n"
     "        {\n"
     "            // TL wpb: same as below without the shared_ptr copy; touch() of a loaded\n"
     "            // texture is load() (returns) plus ResourceManager::_notifyResourceTouched (empty).\n"
     "            GLES2Texture* tex = static_cast<GLES2Texture*>(texPtr.get());\n"
     "            mCurTexMipCount = 0;\n"
     "            if (!tex->isLoaded())\n"
     "                tex->touch();\n"
     "            mTextureTypes[stage] = tex->getGLES2TextureTarget();\n"
     "            mCurTexMipCount = tex->getNumMipmaps();\n"
     "            mStateCacheManager->bindGLTexture(mTextureTypes[stage], tex->getGLID());\n"
     "            if (stage < OGRE_MAX_TEXTURE_LAYERS)\n"
     "                mSamplerTextures[stage] = tex->getGLID() ? tex : NULL;\n"
     "            return;\n"
     "        }\n"
     "#endif\n"
     "        if (enabled)\n"
     "        {\n"
     "            GLES2TexturePtr tex = static_pointer_cast<GLES2Texture>(texPtr);\n")

# invalidation helper
edit(RS_CPP,
     "    void GLES2RenderSystem::_setLineWidth(float width)\n",
     "#if defined(OGRE_EGL_ARKOS)\n"
     "    void GLES2RenderSystem::_tlInvalidateState()\n"
     "    {\n"
     "        mTlBlendValid = mTlDepthValid = mTlBiasValid = mTlCullValid = mTlA2CValid = false;\n"
     "        if (mStateCacheManager)\n"
     "            mStateCacheManager->tlInvalidate();\n"
     "        GLSLESLinkProgram::_tlForgetUsedProgram();\n"
     "    }\n"
     "\n"
     "    static bool tlSameBlend(const ColourBlendState& a, const ColourBlendState& b)\n"
     "    {\n"
     "        return a.writeR == b.writeR && a.writeG == b.writeG && a.writeB == b.writeB &&\n"
     "               a.writeA == b.writeA && a.sourceFactor == b.sourceFactor &&\n"
     "               a.destFactor == b.destFactor && a.sourceFactorAlpha == b.sourceFactorAlpha &&\n"
     "               a.destFactorAlpha == b.destFactorAlpha && a.operation == b.operation &&\n"
     "               a.alphaOperation == b.alphaOperation;\n"
     "    }\n"
     "#endif\n\n"
     "    void GLES2RenderSystem::_setLineWidth(float width)\n")

# alpha to coverage
edit(RS_CPP,
     "        if (getCapabilities()->hasCapability(RSC_ALPHA_TO_COVERAGE))\n"
     "        {\n"
     "            if ((func != CMPF_ALWAYS_PASS) && alphaToCoverage)\n",
     "        if (getCapabilities()->hasCapability(RSC_ALPHA_TO_COVERAGE))\n"
     "        {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            if (kTlWpbState)\n"
     "            {\n"
     "                const bool a2c = (func != CMPF_ALWAYS_PASS) && alphaToCoverage;\n"
     "                if (mTlA2CValid && mTlA2C == a2c)\n"
     "                    return;\n"
     "                mTlA2CValid = true;\n"
     "                mTlA2C = a2c;\n"
     "            }\n"
     "#endif\n"
     "            if ((func != CMPF_ALWAYS_PASS) && alphaToCoverage)\n")

# end of a render: forget (raw GL outside OGRE runs between renders)
edit(RS_CPP,
     "    void GLES2RenderSystem::_endFrame(void)\n    {\n",
     "    void GLES2RenderSystem::_endFrame(void)\n    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        _tlInvalidateState();\n"
     "#endif\n")

# culling (key includes the front-face flip)
edit(RS_CPP,
     "        mCullingMode = mode;\n",
     "        mCullingMode = mode;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        if (kTlWpbState)\n"
     "        {\n"
     "            const int key = int(mode) | (flipFrontFace() ? 16 : 0);\n"
     "            if (mTlCullValid && mTlCullKey == key)\n"
     "                return;\n"
     "            mTlCullValid = true;\n"
     "            mTlCullKey = key;\n"
     "        }\n"
     "#endif\n")

# depth
edit(RS_CPP,
     "    void GLES2RenderSystem::_setDepthBufferParams(bool depthTest, bool depthWrite, CompareFunction depthFunction)\n"
     "    {\n",
     "    void GLES2RenderSystem::_setDepthBufferParams(bool depthTest, bool depthWrite, CompareFunction depthFunction)\n"
     "    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        if (kTlWpbState)\n"
     "        {\n"
     "            if (mTlDepthValid && mTlDepthTest == depthTest && mTlDepthWrite == depthWrite &&\n"
     "                mTlDepthFunc == depthFunction)\n"
     "                return;\n"
     "            mTlDepthValid = true;\n"
     "            mTlDepthTest = depthTest;\n"
     "            mTlDepthWrite = depthWrite;\n"
     "            mTlDepthFunc = depthFunction;\n"
     "        }\n"
     "#endif\n")

# depth bias
edit(RS_CPP,
     "    void GLES2RenderSystem::_setDepthBias(float constantBias, float slopeScaleBias)\n"
     "    {\n",
     "    void GLES2RenderSystem::_setDepthBias(float constantBias, float slopeScaleBias)\n"
     "    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        if (kTlWpbState)\n"
     "        {\n"
     "            if (mTlBiasValid && mTlBiasConst == constantBias && mTlBiasSlope == slopeScaleBias)\n"
     "                return;\n"
     "            mTlBiasValid = true;\n"
     "            mTlBiasConst = constantBias;\n"
     "            mTlBiasSlope = slopeScaleBias;\n"
     "        }\n"
     "#endif\n")

# blend
edit(RS_CPP,
     "        // record this\n"
     "        mCurrentBlend = state;\n",
     "        // record this\n"
     "        mCurrentBlend = state;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        if (kTlWpbState)\n"
     "        {\n"
     "            if (mTlBlendValid && tlSameBlend(mTlBlend, state))\n"
     "                return;\n"
     "            mTlBlendValid = true;\n"
     "            mTlBlend = state;\n"
     "        }\n"
     "#endif\n")

# stencil (not a filtered state, but over-invalidate; only stencil shadows/compositors call it)
edit(RS_CPP,
     "    void GLES2RenderSystem::setStencilState(const StencilState& state)\n"
     "    {\n",
     "    void GLES2RenderSystem::setStencilState(const StencilState& state)\n"
     "    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        _tlInvalidateState();\n"
     "#endif\n")

# clears change colour/depth masks behind the filter
edit(RS_CPP,
     "                                            float depth, unsigned short stencil)\n"
     "    {\n",
     "                                            float depth, unsigned short stencil)\n"
     "    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        _tlInvalidateState();\n"
     "#endif\n")

# context switch: before and after (new state cache manager, deferred VAO deletes)
edit(RS_CPP,
     "    void GLES2RenderSystem::_switchContext(GLContext *context)\n"
     "    {\n",
     "    void GLES2RenderSystem::_switchContext(GLContext *context)\n"
     "    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        _tlInvalidateState();\n"
     "#endif\n")
edit(RS_CPP,
     "        mStateCacheManager = mCurrentContext->createOrRetrieveStateCacheManager<GLES2StateCacheManager>();\n"
     "        _completeDeferredVaoFboDestruction();\n",
     "        mStateCacheManager = mCurrentContext->createOrRetrieveStateCacheManager<GLES2StateCacheManager>();\n"
     "        _completeDeferredVaoFboDestruction();\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        _tlInvalidateState();\n"
     "#endif\n")

# VAO deletion
edit(RS_CPP,
     "            OGRE_CHECK_GL_ERROR(glDeleteVertexArraysOES(1, &vao));\n",
     "        {\n"
     "            OGRE_CHECK_GL_ERROR(glDeleteVertexArraysOES(1, &vao));\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            if (mStateCacheManager)\n"
     "                mStateCacheManager->tlInvalidate();\n"
     "#endif\n"
     "        }\n")

# one-time context init and initialiseContext
edit(RS_CPP,
     "    void GLES2RenderSystem::_oneTimeContextInitialization()\n"
     "    {\n",
     "    void GLES2RenderSystem::_oneTimeContextInitialization()\n"
     "    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        _tlInvalidateState();\n"
     "#endif\n")
edit(RS_CPP,
     "        mStateCacheManager = mCurrentContext->createOrRetrieveStateCacheManager<GLES2StateCacheManager>();\n\n"
     "        if(hasMinGLVersion(3, 0)) {\n",
     "        mStateCacheManager = mCurrentContext->createOrRetrieveStateCacheManager<GLES2StateCacheManager>();\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        _tlInvalidateState();\n"
     "#endif\n\n"
     "        if(hasMinGLVersion(3, 0)) {\n")

# render target change
edit(RS_CPP,
     "        mActiveRenderTarget = target;\n",
     "        mActiveRenderTarget = target;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        _tlInvalidateState();\n"
     "#endif\n")

# uniforms: no shared_ptr copies, link-program fast path
edit(RS_CPP,
     "    void GLES2RenderSystem::bindGpuProgramParameters(GpuProgramType gptype, const GpuProgramParametersPtr& params, uint16 mask)\n"
     "    {\n",
     "    void GLES2RenderSystem::bindGpuProgramParameters(GpuProgramType gptype, const GpuProgramParametersPtr& params, uint16 mask)\n"
     "    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        if (kTlWpbUniform)\n"
     "        {\n"
     "            // TL wpb: the shared_ptr is copied only when it changes, and a link program (no\n"
     "            // separate shader objects) is updated through a const reference.\n"
     "            if (mActiveParameters[gptype] != params)\n"
     "                mActiveParameters[gptype] = params;\n"
     "            try\n"
     "            {\n"
     "                GLSLESProgramCommon* program = mProgramManager->getActiveProgram();\n"
     "                if (!mCurrentCapabilities->hasCapability(RSC_SEPARATE_SHADER_OBJECTS))\n"
     "                    static_cast<GLSLESLinkProgram*>(program)->_tlUpdateUniforms(*params, mask, gptype);\n"
     "                else\n"
     "                    program->updateUniforms(params, mask, gptype);\n"
     "            }\n"
     "            catch (Exception&)\n"
     "            {\n"
     "                return;\n"
     "            }\n"
     "            if (mask & (uint16)GPV_GLOBAL)\n"
     "                params->_updateSharedParams();\n"
     "            return;\n"
     "        }\n"
     "#endif\n")

# ---------------------------------------------------------------- GLES2StateCacheManager
edit(SC_H,
     "        /// Stores the last bound texture id\n"
     "        GLuint mLastBoundTexID;\n",
     "        /// Stores the last bound texture id\n"
     "        GLuint mLastBoundTexID;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        /// TL wpb: mActiveVertexArray / mActiveTextureUnit are what GL holds (else unknown).\n"
     "        bool mTlVaoKnown = false;\n"
     "        bool mTlUnitKnown = false;\n"
     "    public:\n"
     "        void tlInvalidate() { mTlVaoKnown = false; mTlUnitKnown = false; }\n"
     "#endif\n")
edit(SC_CPP,
     "#include \"OgreRoot.h\"\n\nnamespace Ogre {\n",
     "#include \"OgreRoot.h\"\n\n" + prelude(["state", "vao"]) + "namespace Ogre {\n")
edit(SC_CPP,
     "        mActiveVertexArray = 0;\n",
     "        mActiveVertexArray = 0;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        mTlVaoKnown = false;\n"
     "        mTlUnitKnown = false;\n"
     "#endif\n")
edit(SC_CPP,
     "#else\n"
     "        OGRE_CHECK_GL_ERROR(glBindVertexArrayOES(vao));\n"
     "#endif\n",
     "#else\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        // TL wpb: the element array binding is re-sent every draw by _render, so only the\n"
     "        // redundant VAO bind is dropped.\n"
     "        if (kTlWpbVao && mTlVaoKnown && mActiveVertexArray == vao)\n"
     "            return;\n"
     "        mActiveVertexArray = vao;\n"
     "        mTlVaoKnown = true;\n"
     "#endif\n"
     "        OGRE_CHECK_GL_ERROR(glBindVertexArrayOES(vao));\n"
     "#endif\n")
edit(SC_CPP,
     "            return true;\n"
     "#endif\n"
     "\n"
     "        OGRE_CHECK_GL_ERROR(glActiveTexture(GL_TEXTURE0 + unit));\n",
     "            return true;\n"
     "#endif\n"
     "\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        if (kTlWpbState && mTlUnitKnown && mActiveTextureUnit == unit)\n"
     "            return true;\n"
     "        mTlUnitKnown = true;\n"
     "#endif\n"
     "        OGRE_CHECK_GL_ERROR(glActiveTexture(GL_TEXTURE0 + unit));\n")

# ---------------------------------------------------------------- GLSLESLinkProgram
edit(LP_H,
     "        void updateUniforms(GpuProgramParametersSharedPtr params, uint16 mask, GpuProgramType fromProgType) override;\n"
     "    };\n",
     "        void updateUniforms(GpuProgramParametersSharedPtr params, uint16 mask, GpuProgramType fromProgType) override;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        /// TL wpb: updateUniforms by reference; a uniform whose bytes this GL program already\n"
     "        /// holds is not sent again.\n"
     "        void _tlUpdateUniforms(const GpuProgramParameters& params, uint16 mask, GpuProgramType fromProgType);\n"
     "        /// TL wpb: the program GL has in use is unknown (next activate() calls glUseProgram).\n"
     "        static void _tlForgetUsedProgram();\n"
     "    private:\n"
     "        struct TlUniform\n"
     "        {\n"
     "            uint32 ref;    // index in mGLUniformReferences\n"
     "            uint32 offset; // in mTlShadow\n"
     "            uint32 size;   // bytes; 0 = not remembered (always sent)\n"
     "        };\n"
     "        std::vector<TlUniform> mTlUniforms[GPT_COUNT];\n"
     "        uint16 mTlVariability[GPT_COUNT] = {};\n"
     "        bool mTlVariabilityKnown[GPT_COUNT] = {};\n"
     "        std::vector<uchar> mTlShadow;\n"
     "        std::vector<uchar> mTlShadowSet;\n"
     "        bool mTlBuilt = false;\n"
     "        void _tlBuild();\n"
     "#endif\n"
     "    };\n")

edit(LP_CPP,
     "#include \"OgreGLNativeSupport.h\"\n\nnamespace Ogre {\n",
     "#include \"OgreGLNativeSupport.h\"\n\n" + prelude(["state", "uniform"]) +
     "#if defined(OGRE_EGL_ARKOS)\n"
     "namespace {\n"
     "// TL wpb: the program last given to glUseProgram (only while known).\n"
     "GLuint sTlUsedProgram = 0;\n"
     "bool sTlUsedProgramKnown = false;\n"
     "}\n"
     "#endif\n\n"
     "namespace Ogre {\n")
edit(LP_CPP,
     "    GLSLESLinkProgram::~GLSLESLinkProgram(void)\n"
     "    {\n",
     "    GLSLESLinkProgram::~GLSLESLinkProgram(void)\n"
     "    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        sTlUsedProgramKnown = false;\n"
     "#endif\n")
edit(LP_CPP,
     "            buildGLUniformReferences();\n"
     "        }\n"
     "\n"
     "        if (mLinked)\n"
     "        {\n"
     "            OGRE_CHECK_GL_ERROR(glUseProgram( mGLProgramHandle ));\n",
     "            buildGLUniformReferences();\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            // a new GL program object: it holds no uniform values yet\n"
     "            mTlBuilt = false;\n"
     "            sTlUsedProgramKnown = false;\n"
     "#endif\n"
     "        }\n"
     "\n"
     "        if (mLinked)\n"
     "        {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "            if (kTlWpbState && sTlUsedProgramKnown && sTlUsedProgram == mGLProgramHandle)\n"
     "                return;\n"
     "            sTlUsedProgram = mGLProgramHandle;\n"
     "            sTlUsedProgramKnown = true;\n"
     "#endif\n"
     "            OGRE_CHECK_GL_ERROR(glUseProgram( mGLProgramHandle ));\n")

TL_UPDATE = r'''
#if defined(OGRE_EGL_ARKOS)
    //-----------------------------------------------------------------------
    void GLSLESLinkProgram::_tlForgetUsedProgram()
    {
        sTlUsedProgramKnown = false;
    }
    //-----------------------------------------------------------------------
    void GLSLESLinkProgram::_tlBuild()
    {
        for (auto& v : mTlUniforms)
            v.clear();
        uint32 offset = 0;
        for (size_t i = 0; i < mGLUniformReferences.size(); ++i)
        {
            const GLUniformReference& r = mGLUniformReferences[i];
            if (unsigned(r.mSourceProgType) >= unsigned(GPT_COUNT))
                continue;
            const GpuConstantDefinition* def = r.mConstantDef;
            uint32 size = uint32(def->elementSize * def->arraySize * 4);
            if (size > 4096)
                size = 0; // large arrays are always sent
            TlUniform u = {uint32(i), offset, size};
            mTlUniforms[r.mSourceProgType].push_back(u);
            offset += size;
        }
        mTlShadow.assign(offset, 0);
        mTlShadowSet.assign(mGLUniformReferences.size(), 0);
        for (auto& k : mTlVariabilityKnown)
            k = false;
        mTlBuilt = true;
    }
    //-----------------------------------------------------------------------
    void GLSLESLinkProgram::_tlUpdateUniforms(const GpuProgramParameters& params, uint16 mask,
                                              GpuProgramType fromProgType)
    {
        if (!mTlBuilt)
            _tlBuild();
        if (unsigned(fromProgType) >= unsigned(GPT_COUNT))
            return;
        // No uniform of this stage has a variability this call updates (the OR is refreshed by
        // every call that includes GPV_GLOBAL, i.e. the first object of each pass).
        if (!(mask & (uint16)GPV_GLOBAL) && mTlVariabilityKnown[fromProgType] &&
            !(mask & mTlVariability[fromProgType]))
            return;

        uint16 variability = 0;
        for (const TlUniform& u : mTlUniforms[fromProgType])
        {
            const GLUniformReference& ref = mGLUniformReferences[u.ref];
            const GpuConstantDefinition* def = ref.mConstantDef;
            variability |= def->variability;
            if (!(def->variability & mask))
                continue;

            GLsizei glArraySize = (GLsizei)def->arraySize;
            const void* val = def->isSampler() ? (const void*)params.getRegPointer(def->physicalIndex)
                                               : (const void*)params.getFloatPointer(def->physicalIndex);
            if (u.size)
            {
                // same bytes as this program already holds: the glUniform call would change nothing
                uchar* shadow = &mTlShadow[u.offset];
                if (mTlShadowSet[u.ref] && std::memcmp(shadow, val, u.size) == 0)
                    continue;
                std::memcpy(shadow, val, u.size);
                mTlShadowSet[u.ref] = 1;
            }
            const GLfloat* f = (const GLfloat*)val;
            const GLint* iv = (const GLint*)val;
            const GLint location = ref.mLocation;

            switch (def->constType)
            {
            case GCT_FLOAT1:
                OGRE_CHECK_GL_ERROR(glUniform1fv(location, glArraySize, f));
                break;
            case GCT_FLOAT2:
                OGRE_CHECK_GL_ERROR(glUniform2fv(location, glArraySize, f));
                break;
            case GCT_FLOAT3:
                OGRE_CHECK_GL_ERROR(glUniform3fv(location, glArraySize, f));
                break;
            case GCT_FLOAT4:
                OGRE_CHECK_GL_ERROR(glUniform4fv(location, glArraySize, f));
                break;
            case GCT_MATRIX_2X2:
                OGRE_CHECK_GL_ERROR(glUniformMatrix2fv(location, glArraySize, GL_FALSE, f));
                break;
            case GCT_MATRIX_3X3:
                OGRE_CHECK_GL_ERROR(glUniformMatrix3fv(location, glArraySize, GL_FALSE, f));
                break;
            case GCT_MATRIX_4X4:
                OGRE_CHECK_GL_ERROR(glUniformMatrix4fv(location, glArraySize, GL_FALSE, f));
                break;
            case GCT_MATRIX_2X3:
                OGRE_CHECK_GL_ERROR(glUniformMatrix2x3fv(location, glArraySize, GL_FALSE, f));
                break;
            case GCT_MATRIX_2X4:
                OGRE_CHECK_GL_ERROR(glUniformMatrix2x4fv(location, glArraySize, GL_FALSE, f));
                break;
            case GCT_MATRIX_3X2:
                OGRE_CHECK_GL_ERROR(glUniformMatrix3x2fv(location, glArraySize, GL_FALSE, f));
                break;
            case GCT_MATRIX_3X4:
                OGRE_CHECK_GL_ERROR(glUniformMatrix3x4fv(location, glArraySize, GL_FALSE, f));
                break;
            case GCT_MATRIX_4X2:
                OGRE_CHECK_GL_ERROR(glUniformMatrix4x2fv(location, glArraySize, GL_FALSE, f));
                break;
            case GCT_MATRIX_4X3:
                OGRE_CHECK_GL_ERROR(glUniformMatrix4x3fv(location, glArraySize, GL_FALSE, f));
                break;
            case GCT_SAMPLER1D:
            case GCT_SAMPLER1DSHADOW:
            case GCT_SAMPLER2D:
            case GCT_SAMPLER2DSHADOW:
            case GCT_SAMPLER3D:
            case GCT_SAMPLERCUBE:
            case GCT_SAMPLERCUBESHADOW:
            case GCT_SAMPLER2DARRAY:
            case GCT_SAMPLER2DARRAYSHADOW:
            case GCT_INT1:
                OGRE_CHECK_GL_ERROR(glUniform1iv(location, glArraySize, iv));
                break;
            case GCT_INT2:
                OGRE_CHECK_GL_ERROR(glUniform2iv(location, glArraySize, iv));
                break;
            case GCT_INT3:
                OGRE_CHECK_GL_ERROR(glUniform3iv(location, glArraySize, iv));
                break;
            case GCT_INT4:
                OGRE_CHECK_GL_ERROR(glUniform4iv(location, glArraySize, iv));
                break;
            default:
                break;
            }
        }
        if (mask & (uint16)GPV_GLOBAL)
        {
            mTlVariability[fromProgType] = variability;
            mTlVariabilityKnown[fromProgType] = true;
        }
    }
#endif
'''

edit(LP_CPP,
     "    void GLSLESLinkProgram::updateUniforms(GpuProgramParametersSharedPtr params, \n"
     "        uint16 mask, GpuProgramType fromProgType)\n"
     "    {\n",
     TL_UPDATE.lstrip("\n") +
     "    //-----------------------------------------------------------------------\n"
     "    void GLSLESLinkProgram::updateUniforms(GpuProgramParametersSharedPtr params, \n"
     "        uint16 mask, GpuProgramType fromProgType)\n"
     "    {\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        if (kTlWpbUniform)\n"
     "        {\n"
     "            _tlUpdateUniforms(*params, mask, fromProgType);\n"
     "            return;\n"
     "        }\n"
     "#endif\n")

# ---------------------------------------------------------------- GLVertexArrayObject
edit(VAO_H,
     "        std::vector<uint32> mInstanceAttribsBound;\n"
     "        size_t mVertexStart;\n",
     "        std::vector<uint32> mInstanceAttribsBound;\n"
     "        size_t mVertexStart;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        /// TL wpb: the binding's buffers as bindToGpu last saw them (source, buffer, instance data).\n"
     "        struct TlBound\n"
     "        {\n"
     "            unsigned short source;\n"
     "            HardwareVertexBuffer* buffer;\n"
     "            bool instance;\n"
     "        };\n"
     "        std::vector<TlBound> mTlBound;\n"
     "        bool mTlBoundValid = false;\n"
     "#endif\n")
edit(VAO_CPP,
     "#include \"OgreGLRenderSystemCommon.h\"\n\nnamespace Ogre {\n",
     "#include \"OgreGLRenderSystemCommon.h\"\n\n" + prelude(["vao"]) + "namespace Ogre {\n")
edit(VAO_CPP,
     "        if(mNeedsUpdate)\n"
     "            return true;\n",
     "        if(mNeedsUpdate)\n"
     "            return true;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        // TL wpb: the binding holds the very buffers bindToGpu bound (same element list, as\n"
     "        // notifyChanged sets mNeedsUpdate) and the same vertex start: nothing to update. Any\n"
     "        // difference falls through to the full check.\n"
     "        if (kTlWpbVao && mTlBoundValid && vertexStart == mVertexStart)\n"
     "        {\n"
     "            const VertexBufferBinding::VertexBufferBindingMap& bindings = vertexBufferBinding->getBindings();\n"
     "            if (bindings.size() == mTlBound.size())\n"
     "            {\n"
     "                bool same = true;\n"
     "                auto rec = mTlBound.begin();\n"
     "                for (const auto& b : bindings)\n"
     "                {\n"
     "                    if (b.first != rec->source || b.second.get() != rec->buffer ||\n"
     "                        (b.second && b.second->isInstanceData() != rec->instance))\n"
     "                    {\n"
     "                        same = false;\n"
     "                        break;\n"
     "                    }\n"
     "                    ++rec;\n"
     "                }\n"
     "                if (same)\n"
     "                    return false;\n"
     "            }\n"
     "        }\n"
     "#endif\n")
edit(VAO_CPP,
     "        mVertexStart = vertexStart;\n"
     "        mNeedsUpdate = false;\n",
     "        mVertexStart = vertexStart;\n"
     "        mNeedsUpdate = false;\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        mTlBound.clear();\n"
     "        for (const auto& b : vertexBufferBinding->getBindings())\n"
     "            mTlBound.push_back({b.first, b.second.get(), b.second && b.second->isInstanceData()});\n"
     "        mTlBoundValid = true;\n"
     "#endif\n")

# ---------------------------------------------------------------- OgreRenderSystem.cpp (part tex)
edit(ORS_CPP,
     "#include \"OgreRTShaderConfig.h\"\n#endif\n\nnamespace Ogre {\n",
     "#include \"OgreRTShaderConfig.h\"\n#endif\n\n" + prelude(["tex"]) + "namespace Ogre {\n")
edit(ORS_CPP,
     "        // This method is only ever called to set a texture unit to valid details\n"
     "        // The method _disableTextureUnit is called to turn a unit off\n"
     "        TexturePtr tex = tl._getTexturePtr();\n",
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        // TL wpb: the common case (a texture, not failing, no UAV, shader-only render system)\n"
     "        // without the TexturePtr copy; anything else takes the path below.\n"
     "        if (kTlWpbTex && !getCapabilities()->hasCapability(RSC_FIXED_FUNCTION))\n"
     "        {\n"
     "            const TexturePtr& t = tl._getTexturePtr();\n"
     "            if (t && !tl.isTextureLoadFailing() && tl.getUnorderedAccessMipLevel() <= -1)\n"
     "            {\n"
     "                _setTexture(texUnit, true, t);\n"
     "                _setSampler(texUnit, *tl.getSampler());\n"
     "                return;\n"
     "            }\n"
     "        }\n"
     "#endif\n"
     "        // This method is only ever called to set a texture unit to valid details\n"
     "        // The method _disableTextureUnit is called to turn a unit off\n"
     "        TexturePtr tex = tl._getTexturePtr();\n")

# ---------------------------------------------------------------- OgreTextureUnitState.cpp (part tex)
edit(TUS_CPP,
     "#include \"OgreHardwarePixelBuffer.h\"\n\nnamespace Ogre {\n",
     "#include \"OgreHardwarePixelBuffer.h\"\n\n" + prelude(["tex"]) + "namespace Ogre {\n")
edit(TUS_CPP,
     "    void TextureUnitState::ensureLoaded(size_t frame) const\n"
     "    {\n"
     "        const TexturePtr& tex = mFramePtrs[frame];\n"
     "        if (!tex || mTextureLoadFailed || !checkTexCalcSettings(tex))\n"
     "            return;\n",
     "    void TextureUnitState::ensureLoaded(size_t frame) const\n"
     "    {\n"
     "        const TexturePtr& tex = mFramePtrs[frame];\n"
     "#if defined(OGRE_EGL_ARKOS)\n"
     "        // TL wpb: a loaded texture with this unit's gamma, no effects (so the tex-calc check\n"
     "        // passes) and no UAV: setGamma and load() below would change nothing.\n"
     "        if (kTlWpbTex && tex && !mTextureLoadFailed && mEffects.empty() &&\n"
     "            mUnorderedAccessMipLevel < 0 && tex->getGamma() == mGamma && tex->isLoaded())\n"
     "            return;\n"
     "#endif\n"
     "        if (!tex || mTextureLoadFailed || !checkTexCalcSettings(tex))\n"
     "            return;\n")
