#pragma once

#include <stdexcept>
#include <string>

#include "s2t/models.hpp"

namespace s2t {

class HttpError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

struct HttpResponse {
    int status_code = 0;
    std::string final_url;
    std::string body;
};

// Perform an HTTPS GET request (follows redirects).
HttpResponse http_get(const std::string& url, int timeout_seconds = 15);

// Fetch a public/link-shared Spotify playlist via Spotify's embed page (no API keys).
Playlist fetch_playlist_embed(const std::string& raw_url_or_id, int timeout_seconds = 15);

}  // namespace s2t
