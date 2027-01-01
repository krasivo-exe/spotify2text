#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace s2t {

struct Track {
    int position = 0;
    std::string title;
    std::vector<std::string> artists;
    std::string album;
    std::optional<int64_t> duration_ms;
    std::string release_date;
    std::optional<bool> explicit_flag;
    std::string track_id;
    std::string uri;
    std::string url;
    std::string added_at;

    std::string artists_str() const;
    std::string duration_str() const;
};

struct Playlist {
    std::string playlist_id;
    std::string name;
    std::string url;
    std::string owner;
    std::string description;
    std::string source = "embed";
    std::optional<int> total_tracks;
    bool truncated = false;
    std::vector<Track> tracks;

    int effective_total_tracks() const {
        return total_tracks.value_or(static_cast<int>(tracks.size()));
    }
};

std::string format_duration(std::optional<int64_t> duration_ms);
std::string format_total_runtime(const std::vector<Track>& tracks);
std::string slugify_filename(std::string_view name, std::string_view fallback = "playlist");
std::string clean_text(std::string_view raw);

}  // namespace s2t
