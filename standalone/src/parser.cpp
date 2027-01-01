#include "s2t/parser.hpp"

#include <algorithm>
#include <cctype>
#include <vector>

namespace s2t {

namespace {

std::string to_lower(std::string_view s) {
    std::string out(s);
    std::transform(out.begin(), out.end(), out.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return out;
}

std::string trim_quotes_and_ws(std::string_view s) {
    size_t start = 0;
    size_t end = s.size();
    while (start < end && (std::isspace(static_cast<unsigned char>(s[start])) ||
                           s[start] == '"' || s[start] == '\'' || s[start] == '<')) {
        ++start;
    }
    while (end > start && (std::isspace(static_cast<unsigned char>(s[end - 1])) ||
                           s[end - 1] == '"' || s[end - 1] == '\'' || s[end - 1] == '>')) {
        --end;
    }
    return std::string(s.substr(start, end - start));
}

std::vector<std::string> split(std::string_view s, char delim) {
    std::vector<std::string> parts;
    size_t pos = 0;
    while (pos <= s.size()) {
        size_t next = s.find(delim, pos);
        if (next == std::string_view::npos) {
            if (pos < s.size()) parts.emplace_back(s.substr(pos));
            break;
        }
        if (next > pos) parts.emplace_back(s.substr(pos, next - pos));
        pos = next + 1;
    }
    return parts;
}

bool is_spotify_host(const std::string& host) {
    return host == "open.spotify.com" || host == "play.spotify.com" ||
           host == "spotify.com" || host == "www.spotify.com";
}

bool is_short_host(const std::string& host) {
    return host == "spotify.link" || host == "spoti.fi" || host == "spotify.app.link";
}

}  // namespace

bool is_base62_id(std::string_view s) {
    if (s.size() != 22) return false;
    for (unsigned char c : s) {
        if (!std::isalnum(c)) return false;
    }
    return true;
}

std::string parse_playlist_id(
    std::string_view raw_input,
    const RedirectResolver& resolve_redirect) {
    std::string value = trim_quotes_and_ws(raw_input);
    if (value.empty()) {
        throw InvalidSpotifyLinkError(
            "Empty input. Paste a Spotify playlist URL, URI, or 22-character ID.");
    }

    // 1. Bare 22-char base62 ID
    if (is_base62_id(value)) {
        return value;
    }

    // 2. Spotify URI: spotify:playlist:<id> or spotify:user:<name>:playlist:<id>
    if (to_lower(value.substr(0, 8)) == "spotify:") {
        auto parts = split(value, ':');
        std::string kind;
        std::string item_id;
        if (parts.size() == 3) {
            kind = to_lower(parts[1]);
            item_id = parts[2];
        } else if (parts.size() == 5 && to_lower(parts[1]) == "user") {
            kind = to_lower(parts[3]);
            item_id = parts[4];
        }
        if (!kind.empty()) {
            if (kind != "playlist") {
                throw InvalidSpotifyLinkError(
                    "Expected a Spotify playlist, but got a '" + kind + "' URI.");
            }
            if (!is_base62_id(item_id)) {
                throw InvalidSpotifyLinkError("Invalid Spotify playlist ID '" + item_id + "'.");
            }
            return item_id;
        }
    }

    // 3. URL parsing (handle with or without scheme)
    std::string url = value;
    size_t scheme_pos = url.find("://");
    if (scheme_pos == std::string::npos) {
        size_t slash = url.find('/');
        if (slash != std::string::npos) {
            std::string host_try = to_lower(url.substr(0, slash));
            if (is_spotify_host(host_try) || is_short_host(host_try)) {
                url = "https://" + url;
                scheme_pos = 5;
            }
        }
    }

    if (scheme_pos != std::string::npos) {
        size_t host_start = scheme_pos + 3;
        size_t path_start = url.find('/', host_start);
        size_t query_start = url.find_first_of("?#", host_start);
        size_t host_end = std::min(path_start, query_start);
        std::string host_port = url.substr(host_start, host_end - host_start);
        size_t colon = host_port.find(':');
        std::string host = to_lower(colon == std::string::npos ? host_port : host_port.substr(0, colon));

        if (is_short_host(host)) {
            if (!resolve_redirect) {
                throw InvalidSpotifyLinkError(
                    "Short Spotify links require network redirect resolution.");
            }
            std::string resolved = resolve_redirect(url);
            if (resolved.empty() || resolved == url) {
                throw InvalidSpotifyLinkError(
                    "Short link did not redirect to a Spotify playlist URL.");
            }
            return parse_playlist_id(resolved, resolve_redirect);
        }

        if (is_spotify_host(host) && path_start != std::string::npos) {
            size_t path_end = url.find_first_of("?#", path_start);
            std::string path = url.substr(path_start, path_end - path_start);
            auto segs = split(path, '/');

            size_t idx = 0;
            while (idx < segs.size()) {
                std::string seg = to_lower(segs[idx]);
                if (seg.rfind("intl-", 0) == 0 || seg == "embed" ||
                    seg == "embed-podcast" || seg == "embed-legacy") {
                    ++idx;
                } else if (seg == "user" && idx + 1 < segs.size()) {
                    idx += 2;
                } else {
                    break;
                }
            }

            if (idx + 1 < segs.size()) {
                std::string kind = to_lower(segs[idx]);
                std::string item_id = segs[idx + 1];
                if (kind != "playlist") {
                    throw InvalidSpotifyLinkError(
                        "Expected a Spotify playlist URL, but got a '" + kind + "' link.");
                }
                if (!is_base62_id(item_id)) {
                    throw InvalidSpotifyLinkError(
                        "Invalid Spotify playlist ID '" + item_id + "' in URL.");
                }
                return item_id;
            }
        }
    }

    throw InvalidSpotifyLinkError(
        "Unrecognized Spotify playlist link or ID. Expected a URL like "
        "https://open.spotify.com/playlist/<id> or URI spotify:playlist:<id>.");
}

std::string canonical_playlist_url(std::string_view playlist_id) {
    return "https://open.spotify.com/playlist/" + std::string(playlist_id);
}

std::pair<std::string, std::string> canonical_track_url(std::string_view uri_or_id) {
    if (uri_or_id.empty()) return {"", ""};
    if (uri_or_id.size() > 8 && to_lower(uri_or_id.substr(0, 8)) == "spotify:") {
        auto parts = split(uri_or_id, ':');
        if (parts.size() >= 3) {
            std::string kind = to_lower(parts[parts.size() - 2]);
            std::string id = parts.back();
            return {id, "https://open.spotify.com/" + kind + "/" + id};
        }
    }
    if (is_base62_id(uri_or_id)) {
        std::string id(uri_or_id);
        return {id, "https://open.spotify.com/track/" + id};
    }
    return {"", ""};
}

}  // namespace s2t
