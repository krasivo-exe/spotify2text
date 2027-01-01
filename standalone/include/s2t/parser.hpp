#pragma once

#include <functional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>

namespace s2t {

class InvalidSpotifyLinkError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

using RedirectResolver = std::function<std::string(const std::string&)>;

bool is_base62_id(std::string_view s);

std::string parse_playlist_id(
    std::string_view raw_input,
    const RedirectResolver& resolve_redirect = nullptr);

std::string canonical_playlist_url(std::string_view playlist_id);
std::pair<std::string, std::string> canonical_track_url(std::string_view uri_or_id);

}  // namespace s2t
