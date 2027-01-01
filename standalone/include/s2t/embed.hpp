#pragma once

#include <stdexcept>
#include <string>
#include <string_view>

#include "s2t/models.hpp"

namespace s2t {

constexpr int kEmbedTrackLimit = 100;

class EmbedParseError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

// Parse Spotify's public embed HTML (__NEXT_DATA__ script payload) into a Playlist.
Playlist parse_embed_html(std::string_view page_html, std::string_view playlist_id = "");

// Parse a previously exported spotify2text JSON (or raw __NEXT_DATA__ JSON) offline.
Playlist parse_offline_json(std::string_view json_text);

// Auto-detect and load a local saved .html or .json file completely offline.
Playlist load_offline_file(const std::string& file_path);

}  // namespace s2t
