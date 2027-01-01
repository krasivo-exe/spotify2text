#pragma once

#include <string>

#include "s2t/models.hpp"

namespace s2t {

struct TextFormatOptions {
    bool include_header = true;
    bool plain = false;
    bool include_urls = false;
    std::string custom_template;
};

struct JsonFormatOptions {
    bool compact = false;
};

struct CsvFormatOptions {
    bool include_header = true;
};

std::string format_text(const Playlist& playlist, const TextFormatOptions& opts = {});
std::string format_json(const Playlist& playlist, const JsonFormatOptions& opts = {});
std::string format_csv(const Playlist& playlist, const CsvFormatOptions& opts = {});

}  // namespace s2t
