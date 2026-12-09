#include "core/perf_tuning.h"

#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

namespace tl::perf {
namespace {

const std::map<std::string, std::string>& values() {
    static const std::map<std::string, std::string> v = [] {
        std::map<std::string, std::string> m;
        std::ifstream f("config.txt");
        std::string line;
        while (std::getline(f, line)) {
            if (line.empty() || line[0] == '#') continue;
            const size_t eq = line.find('=');
            if (eq == std::string::npos) continue;
            std::string key = line.substr(0, eq), value = line.substr(eq + 1);
            while (!value.empty() && (value.back() == '\r' || value.back() == ' ')) value.pop_back();
            m[key] = value;
        }
        return m;
    }();
    return v;
}

float number(const char* key, float fallback, float lo, float hi) {
    const auto it = values().find(key);
    if (it == values().end() || it->second.empty()) return fallback;
    return std::clamp(static_cast<float>(std::atof(it->second.c_str())), lo, hi);
}

}  // namespace

float render_scale() { return number("render_scale", 1.0f, 0.5f, 1.0f); }
float particles() { return number("particles", 1.0f, 0.2f, 1.0f); }
int map_res() { return static_cast<int>(number("map_res", 512, 128, 512)); }
int frame_lock() { return static_cast<int>(number("frame_lock", 0, 0, 60)); }
int aniso() { return static_cast<int>(number("aniso", 4, 1, 4)); }
int hud_rate() { return static_cast<int>(number("hud_rate", 1, 1, 4)); }
int scene_msaa() { return static_cast<int>(number("scene_msaa", 4, 0, 4)); }
bool pipeline() { return number("pipeline", 1, 0, 1) > 0.5f; }

void set_value(const char* key, const std::string& value) {
    std::vector<std::string> lines;
    {
        std::ifstream f("config.txt");
        std::string line;
        while (std::getline(f, line)) lines.push_back(line);
    }
    const std::string prefix = std::string(key) + "=";
    bool found = false;
    for (std::string& line : lines) {
        if (line.compare(0, prefix.size(), prefix) == 0) {
            line = prefix + value;
            found = true;
        }
    }
    if (!found) lines.push_back(prefix + value);
    std::ofstream out("config.txt", std::ios::trunc);
    for (const std::string& line : lines) out << line << '\n';
}

}  // namespace tl::perf
