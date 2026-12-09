"""wqd: a loot table's "units by type" without a walk of every item each time. The first kill of a session
(and the first of each new treasure table) stalled ~85 ms in `get_units_by_type`: every item's UNITTYPE looked
up by name (a case-folding map) and tested, for each type a spawn class names, results never kept.
Now each item's type id is found once (items sorted by upper-cased NAME, as the walk sorted its picks) and each
type's list is kept; the lists are the same items in the same order. TL_WQD_OFF=1: the original walk. ArkOS only."""
from _modlib import edit

F = "src/core/world_effects.cpp"

edit(F,
     "#include <algorithm>\n#include <cmath>\n",
     "#include <algorithm>\n#include <cmath>\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "#include <cstdlib>\n"
     "#include <map>\n"
     "#include <vector>\n"
     "#endif\n")

edit(F,
     "    context.get_units_by_type =\n"
     "        [this, items_by_type](uint32_t type_id) -> std::vector<tl::core::SpawnUnitData> {\n",
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "    // TL wqd: each item's type id once, then each type's list kept (see get_units_by_type).\n"
     "    struct TlTypeCache {\n"
     "        const void* owner = nullptr;\n"
     "        size_t items = 0;\n"
     "        std::vector<std::pair<uint32_t, const tl::core::ItemStats*>> sorted;\n"
     "        std::map<uint32_t, std::vector<tl::core::SpawnUnitData>> by_type;\n"
     "    };\n"
     "    static TlTypeCache tl_type_cache;\n"
     "    static const bool tl_wqd_on = std::getenv(\"TL_WQD_OFF\") == nullptr;\n"
     "#endif\n"
     "    context.get_units_by_type =\n"
     "        [this, items_by_type](uint32_t type_id) -> std::vector<tl::core::SpawnUnitData> {\n")

edit(F,
     "        ensure_item_index();\n"
     "        std::vector<std::pair<std::string, const tl::core::ItemStats*>> ordered;\n"
     "        for (const auto& [key, item] : items.all()) {\n",
     "        ensure_item_index();\n"
     "#if defined(TL_PLATFORM_ARKOS)\n"
     "        if (tl_wqd_on) {\n"
     "            TlTypeCache& cache = tl_type_cache;\n"
     "            if (cache.owner != this || cache.items != items.all().size()) {\n"
     "                cache = TlTypeCache{};\n"
     "                cache.owner = this;\n"
     "                cache.items = items.all().size();\n"
     "                std::vector<std::pair<std::string, const tl::core::ItemStats*>> named;\n"
     "                for (const auto& [key, item] : items.all()) {\n"
     "                    if (item.unittype.empty()) continue;\n"
     "                    named.emplace_back(tl::core::upper_ascii(item.name), &item);\n"
     "                }\n"
     "                std::stable_sort(named.begin(), named.end(),\n"
     "                                 [](const auto& a, const auto& b) { return a.first < b.first; });\n"
     "                cache.sorted.reserve(named.size());\n"
     "                for (const auto& [upper, item] : named)\n"
     "                    cache.sorted.emplace_back(unit_types.id_of(item->unittype), item);\n"
     "            }\n"
     "            const auto kept = cache.by_type.find(type_id);\n"
     "            if (kept != cache.by_type.end()) return kept->second;\n"
     "            std::vector<tl::core::SpawnUnitData> found;\n"
     "            for (const auto& [id, item] : cache.sorted)\n"
     "                if (unit_types.isa(id, type_id)) found.push_back(spawn_data_of(*item));\n"
     "            cache.by_type.emplace(type_id, found);\n"
     "            return found;\n"
     "        }\n"
     "#endif\n"
     "        std::vector<std::pair<std::string, const tl::core::ItemStats*>> ordered;\n"
     "        for (const auto& [key, item] : items.all()) {\n")
