"""ArkOS test switch: TL_SEED=<n> seeds the game's rand() with n instead of the clock (srand(time(0))), so a
benchmark loads the same dungeon floor, monsters and champions on every run and builds can be compared on equal
scenes. Unset (the normal case), the game seeds from the clock exactly as before."""
from _modlib import edit

edit("src/core/random.h",
     "inline void seed_crt_from_time() {\n"
     "    crt_random().seed_with(static_cast<uint32_t>(std::time(nullptr)));\n"
     "}\n",
     "inline void seed_crt_from_time() {\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // PORT (ArkOS, tests): TL_SEED fixes the seed (scripts/mods/arkos_testseed.py).\n"
     "    if (const char* fixed = std::getenv(\"TL_SEED\")) {\n"
     "        crt_random().seed_with(static_cast<uint32_t>(std::strtoul(fixed, nullptr, 10)));\n"
     "        return;\n"
     "    }\n"
     "#endif\n"
     "    crt_random().seed_with(static_cast<uint32_t>(std::time(nullptr)));\n"
     "}\n")

edit("src/core/random.h",
     "#include <cstring>\n",
     "#include <cstring>\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include <cstdlib>\n"
     "#endif\n")

# The new game's seed (it picks every floor's layout) from TL_SEED too, instead of the volatile generator.
edit("src/render/renderer_session.cpp",
     "    tl::core::game_seed().seed =\n"
     "        tl::core::roll_game_seed(tl::core::kLevelSeedSetting, tl::core::volatile_random());\n",
     "    tl::core::game_seed().seed =\n"
     "        tl::core::roll_game_seed(tl::core::kLevelSeedSetting, tl::core::volatile_random());\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // PORT (ArkOS, tests): TL_SEED fixes the game seed too (scripts/mods/arkos_testseed.py).\n"
     "    if (const char* fixed = std::getenv(\"TL_SEED\")) {\n"
     "        tl::core::game_seed().seed = static_cast<int32_t>(std::strtol(fixed, nullptr, 10));\n"
     "    }\n"
     "#endif\n")

# The volatile generator (dungeon salts, the game seed's roll) from TL_SEED instead of the tick count.
edit("src/core/random.h",
     "inline RunicRandom& volatile_random() {\n"
     "    static RunicRandom generator(static_cast<uint32_t>(get_tick_count()));\n",
     "inline RunicRandom& volatile_random() {\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // PORT (ArkOS, tests): TL_SEED fixes it (scripts/mods/arkos_testseed.py).\n"
     "    static RunicRandom generator(std::getenv(\"TL_SEED\") != nullptr\n"
     "                                     ? static_cast<uint32_t>(std::strtoul(std::getenv(\"TL_SEED\"), nullptr, 10))\n"
     "                                     : static_cast<uint32_t>(get_tick_count()));\n"
     "#else\n"
     "    static RunicRandom generator(static_cast<uint32_t>(get_tick_count()));\n"
     "#endif\n")
