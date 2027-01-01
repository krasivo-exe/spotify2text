#include "s2t/models.hpp"

#include <cctype>
#include <cstdio>
#include <cstdlib>

namespace s2t {

namespace {

void append_utf8_cp(std::string& out, uint32_t cp) {
    if (cp <= 0x7F) {
        out.push_back(static_cast<char>(cp));
    } else if (cp <= 0x7FF) {
        out.push_back(static_cast<char>(0xC0 | ((cp >> 6) & 0x1F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else if (cp <= 0xFFFF) {
        out.push_back(static_cast<char>(0xE0 | ((cp >> 12) & 0x0F)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else if (cp <= 0x10FFFF) {
        out.push_back(static_cast<char>(0xF0 | ((cp >> 18) & 0x07)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    }
}

std::string unescape_html(std::string_view s) {
    std::string out;
    out.reserve(s.size());
    for (size_t i = 0; i < s.size();) {
        if (s[i] == '&') {
            size_t semi = s.find(';', i + 1);
            if (semi != std::string_view::npos && semi - i <= 12) {
                std::string_view ent = s.substr(i + 1, semi - i - 1);
                if (ent == "amp") { out.push_back('&'); i = semi + 1; continue; }
                if (ent == "lt") { out.push_back('<'); i = semi + 1; continue; }
                if (ent == "gt") { out.push_back('>'); i = semi + 1; continue; }
                if (ent == "quot") { out.push_back('"'); i = semi + 1; continue; }
                if (ent == "apos" || ent == "#39" || ent == "#x27") { out.push_back('\''); i = semi + 1; continue; }
                if (ent == "nbsp") { out.push_back(' '); i = semi + 1; continue; }
                if (!ent.empty() && ent[0] == '#') {
                    int base = 10;
                    size_t num_start = 1;
                    if (ent.size() > 1 && (ent[1] == 'x' || ent[1] == 'X')) {
                        base = 16;
                        num_start = 2;
                    }
                    std::string num_str(ent.substr(num_start));
                    char* end_p = nullptr;
                    unsigned long cp = std::strtoul(num_str.c_str(), &end_p, base);
                    if (end_p && *end_p == '\0' && cp > 0 && cp <= 0x10FFFF) {
                        append_utf8_cp(out, static_cast<uint32_t>(cp));
                        i = semi + 1;
                        continue;
                    }
                }
            }
        }
        out.push_back(s[i++]);
    }
    return out;
}

}  // namespace

std::string Track::artists_str() const {
    std::string joined;
    for (size_t i = 0; i < artists.size(); ++i) {
        if (i > 0) joined += ", ";
        joined += artists[i];
    }
    return joined;
}

std::string Track::duration_str() const {
    return format_duration(duration_ms);
}

std::string format_duration(std::optional<int64_t> duration_ms) {
    if (!duration_ms.has_value() || *duration_ms < 0) return "";
    int64_t total_sec = *duration_ms / 1000;
    int64_t hours = total_sec / 3600;
    int64_t minutes = (total_sec % 3600) / 60;
    int64_t seconds = total_sec % 60;
    char buf[32];
    if (hours > 0) {
        std::snprintf(buf, sizeof(buf), "%lld:%02lld:%02lld",
                      static_cast<long long>(hours),
                      static_cast<long long>(minutes),
                      static_cast<long long>(seconds));
    } else {
        std::snprintf(buf, sizeof(buf), "%lld:%02lld",
                      static_cast<long long>(minutes),
                      static_cast<long long>(seconds));
    }
    return std::string(buf);
}

std::string format_total_runtime(const std::vector<Track>& tracks) {
    int64_t total_ms = 0;
    for (const auto& t : tracks) {
        if (t.duration_ms.has_value() && *t.duration_ms > 0) {
            total_ms += *t.duration_ms;
        }
    }
    if (total_ms <= 0) return "";
    int64_t total_min = total_ms / 60000;
    int64_t hours = total_min / 60;
    int64_t mins = total_min % 60;
    char buf[32];
    if (hours > 0) {
        std::snprintf(buf, sizeof(buf), "%lldh %lldm",
                      static_cast<long long>(hours),
                      static_cast<long long>(mins));
    } else {
        std::snprintf(buf, sizeof(buf), "%lldm", static_cast<long long>(mins));
    }
    return std::string(buf);
}

std::string slugify_filename(std::string_view name, std::string_view fallback) {
    std::string out;
    out.reserve(name.size());
    bool last_dash = false;
    for (unsigned char c : name) {
        if (std::isalnum(c)) {
            out.push_back(static_cast<char>(std::tolower(c)));
            last_dash = false;
        } else if (c == ' ' || c == '-' || c == '_') {
            if (!out.empty() && !last_dash) {
                out.push_back('-');
                last_dash = true;
            }
        }
    }
    while (!out.empty() && out.back() == '-') out.pop_back();
    if (out.size() > 80) out.resize(80);
    while (!out.empty() && out.back() == '-') out.pop_back();
    return out.empty() ? std::string(fallback) : out;
}

std::string clean_text(std::string_view raw) {
    std::string decoded = unescape_html(raw);
    // Replace UTF-8 non-breaking space (\xC2\xA0) with normal ASCII space
    std::string out;
    out.reserve(decoded.size());
    for (size_t i = 0; i < decoded.size(); ++i) {
        if (i + 1 < decoded.size() &&
            static_cast<unsigned char>(decoded[i]) == 0xC2 &&
            static_cast<unsigned char>(decoded[i + 1]) == 0xA0) {
            out.push_back(' ');
            ++i;
        } else {
            out.push_back(decoded[i]);
        }
    }
    size_t start = 0;
    while (start < out.size() && std::isspace(static_cast<unsigned char>(out[start]))) ++start;
    size_t end = out.size();
    while (end > start && std::isspace(static_cast<unsigned char>(out[end - 1]))) --end;
    return out.substr(start, end - start);
}

}  // namespace s2t
