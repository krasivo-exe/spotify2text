#include "s2t/embed.hpp"

#include <algorithm>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <sstream>

#include "s2t/json.hpp"
#include "s2t/parser.hpp"

namespace s2t {

namespace {

std::vector<std::string> split_artists_subtitle(std::string_view subtitle) {
    std::vector<std::string> out;
    size_t pos = 0;
    while (pos <= subtitle.size()) {
        size_t comma = subtitle.find(',', pos);
        std::string_view slice =
            (comma == std::string_view::npos) ? subtitle.substr(pos) : subtitle.substr(pos, comma - pos);
        std::string cleaned = clean_text(slice);
        if (!cleaned.empty()) out.push_back(std::move(cleaned));
        if (comma == std::string_view::npos) break;
        pos = comma + 1;
    }
    return out;
}

std::vector<std::string> extract_artists(const JsonValue& item) {
    if (const auto* arr = item.find("artists"); arr && arr->is_array()) {
        std::vector<std::string> names;
        for (const auto& entry : arr->as_array()) {
            if (entry.is_object()) {
                if (const auto* n = entry.find("name"); n && n->is_string()) {
                    std::string cleaned = clean_text(n->as_string());
                    if (!cleaned.empty()) names.push_back(std::move(cleaned));
                }
            } else if (entry.is_string()) {
                std::string cleaned = clean_text(entry.as_string());
                if (!cleaned.empty()) names.push_back(std::move(cleaned));
            }
        }
        if (!names.empty()) return names;
    }
    if (const auto* sub = item.find("subtitle"); sub && sub->is_string()) {
        return split_artists_subtitle(sub->as_string());
    }
    return {};
}

std::string find_next_data_json(std::string_view html) {
    // Locate <script ... id="__NEXT_DATA__" ...> ... </script>
    size_t pos = 0;
    while (pos < html.size()) {
        size_t script_open = html.find("<script", pos);
        if (script_open == std::string_view::npos) break;
        size_t tag_end = html.find('>', script_open);
        if (tag_end == std::string_view::npos) break;

        std::string_view open_tag = html.substr(script_open, tag_end - script_open + 1);
        bool has_id = open_tag.find("id=\"__NEXT_DATA__\"") != std::string_view::npos ||
                      open_tag.find("id='__NEXT_DATA__'") != std::string_view::npos;
        if (has_id) {
            size_t content_start = tag_end + 1;
            size_t script_close = html.find("</script>", content_start);
            if (script_close == std::string_view::npos) {
                throw EmbedParseError("Unterminated __NEXT_DATA__ script block in HTML.");
            }
            return std::string(html.substr(content_start, script_close - content_start));
        }
        pos = tag_end + 1;
    }
    throw EmbedParseError(
        "Could not locate playlist data (__NEXT_DATA__) in Spotify embed HTML. "
        "The playlist may be private or the file is not a Spotify embed page.");
}

Playlist parse_embed_entity(const JsonValue& entity, std::string_view playlist_id_hint, std::string source_label) {
    std::string pid(playlist_id_hint);
    if (pid.empty()) {
        if (const auto* uri_v = entity.find("uri"); uri_v && uri_v->is_string()) {
            auto [extracted_id, _] = canonical_track_url(uri_v->as_string());
            pid = extracted_id;
        }
        if (pid.empty()) {
            if (const auto* id_v = entity.find("id"); id_v && id_v->is_string()) {
                pid = clean_text(id_v->as_string());
            }
        }
    }

    Playlist pl;
    pl.playlist_id = pid;
    pl.url = pid.empty() ? "" : canonical_playlist_url(pid);
    pl.source = std::move(source_label);

    if (const auto* n = entity.find("name"); n && n->is_string()) {
        pl.name = clean_text(n->as_string());
    }
    if (pl.name.empty()) {
        if (const auto* t = entity.find("title"); t && t->is_string()) {
            pl.name = clean_text(t->as_string());
        }
    }
    if (pl.name.empty()) {
        pl.name = pid.empty() ? "Spotify Playlist" : ("Playlist " + pid);
    }

    if (const auto* sub = entity.find("subtitle"); sub && sub->is_string()) {
        pl.owner = clean_text(sub->as_string());
    }
    if (const auto* desc = entity.find("description"); desc && desc->is_string()) {
        pl.description = clean_text(desc->as_string());
    }

    if (const auto* track_list = entity.find("trackList"); track_list && track_list->is_array()) {
        int pos = 1;
        for (const auto& item : track_list->as_array()) {
            if (!item.is_object()) continue;
            std::string title;
            if (const auto* t = item.find("title"); t && t->is_string()) {
                title = clean_text(t->as_string());
            }
            if (title.empty()) {
                if (const auto* n = item.find("name"); n && n->is_string()) {
                    title = clean_text(n->as_string());
                }
            }
            if (title.empty()) continue;

            Track tr;
            tr.position = pos++;
            tr.title = std::move(title);
            tr.artists = extract_artists(item);

            if (const auto* alb = item.find("album")) {
                if (alb->is_object()) {
                    if (const auto* an = alb->find("name"); an && an->is_string()) {
                        tr.album = clean_text(an->as_string());
                    }
                    if (const auto* rd = alb->find("releaseDate"); rd && rd->is_string()) {
                        tr.release_date = clean_text(rd->as_string());
                    } else if (const auto* rd2 = alb->find("release_date"); rd2 && rd2->is_string()) {
                        tr.release_date = clean_text(rd2->as_string());
                    }
                } else if (alb->is_string()) {
                    tr.album = clean_text(alb->as_string());
                }
            }

            if (const auto* d = item.find("duration"); d && d->is_number()) {
                tr.duration_ms = d->as_int();
            } else if (const auto* dm = item.find("durationMs"); dm && dm->is_number()) {
                tr.duration_ms = dm->as_int();
            }

            if (const auto* ex = item.find("isExplicit"); ex && ex->is_bool()) {
                tr.explicit_flag = ex->as_bool();
            } else if (const auto* ex2 = item.find("explicit"); ex2 && ex2->is_bool()) {
                tr.explicit_flag = ex2->as_bool();
            }

            if (const auto* u = item.find("uri"); u && u->is_string()) {
                tr.uri = clean_text(u->as_string());
            }
            std::string raw_id = tr.uri;
            if (raw_id.empty()) {
                if (const auto* idv = item.find("id"); idv && idv->is_string()) {
                    raw_id = clean_text(idv->as_string());
                }
            }
            auto [tid, turl] = canonical_track_url(raw_id);
            tr.track_id = std::move(tid);
            tr.url = std::move(turl);

            pl.tracks.push_back(std::move(tr));
        }
    }

    if (const auto* tc = entity.find("totalCount"); tc && tc->is_number()) {
        pl.total_tracks = static_cast<int>(tc->as_int());
    } else {
        pl.total_tracks = static_cast<int>(pl.tracks.size());
    }

    pl.truncated = static_cast<int>(pl.tracks.size()) >= kEmbedTrackLimit ||
                   (pl.total_tracks.has_value() && *pl.total_tracks > static_cast<int>(pl.tracks.size()));
    return pl;
}

}  // namespace

Playlist parse_embed_html(std::string_view page_html, std::string_view playlist_id) {
    std::string json_payload = find_next_data_json(page_html);
    JsonValue root;
    try {
        root = parse_json(json_payload);
    } catch (const JsonError& exc) {
        throw EmbedParseError(std::string("Failed to parse Spotify embed JSON: ") + exc.what());
    }

    const JsonValue* entity = root.find_path({"props", "pageProps", "state", "data", "entity"});
    if (!entity || !entity->is_object()) {
        throw EmbedParseError(
            "Playlist not found or is private. Public/link-shared playlists can be fetched without API keys.");
    }
    return parse_embed_entity(*entity, playlist_id, "embed");
}

Playlist parse_offline_json(std::string_view json_text) {
    JsonValue root;
    try {
        root = parse_json(json_text);
    } catch (const JsonError& exc) {
        throw EmbedParseError(std::string("Invalid JSON file: ") + exc.what());
    }

    // Variant 1: raw __NEXT_DATA__ JSON dump
    if (const auto* entity = root.find_path({"props", "pageProps", "state", "data", "entity"});
        entity && entity->is_object()) {
        return parse_embed_entity(*entity, "", "offline-json");
    }

    // Variant 2: spotify2text exported JSON format
    if (const auto* tracks_val = root.find("tracks"); tracks_val && tracks_val->is_array()) {
        Playlist pl;
        pl.source = "offline-json";
        if (const auto* id = root.find("id"); id && id->is_string()) pl.playlist_id = clean_text(id->as_string());
        if (const auto* name = root.find("name"); name && name->is_string()) pl.name = clean_text(name->as_string());
        if (pl.name.empty()) pl.name = "Imported Playlist";
        if (const auto* owner = root.find("owner"); owner && owner->is_string()) pl.owner = clean_text(owner->as_string());
        if (const auto* desc = root.find("description"); desc && desc->is_string()) pl.description = clean_text(desc->as_string());
        if (const auto* url = root.find("url"); url && url->is_string()) {
            pl.url = clean_text(url->as_string());
        } else if (!pl.playlist_id.empty()) {
            pl.url = canonical_playlist_url(pl.playlist_id);
        }
        if (const auto* trunc = root.find("truncated"); trunc && trunc->is_bool()) {
            pl.truncated = trunc->as_bool();
        }

        int pos = 1;
        for (const auto& entry : tracks_val->as_array()) {
            if (!entry.is_object()) continue;
            Track tr;
            tr.position = pos++;
            if (const auto* p = entry.find("position"); p && p->is_number()) tr.position = static_cast<int>(p->as_int());
            if (const auto* t = entry.find("title"); t && t->is_string()) tr.title = clean_text(t->as_string());
            if (tr.title.empty()) continue;

            tr.artists = extract_artists(entry);
            if (tr.artists.empty()) {
                if (const auto* astr = entry.find("artists_str"); astr && astr->is_string()) {
                    tr.artists = split_artists_subtitle(astr->as_string());
                }
            }
            if (const auto* alb = entry.find("album"); alb && alb->is_string()) tr.album = clean_text(alb->as_string());
            if (const auto* dm = entry.find("duration_ms"); dm && dm->is_number()) tr.duration_ms = dm->as_int();
            if (const auto* rd = entry.find("release_date"); rd && rd->is_string()) tr.release_date = clean_text(rd->as_string());
            if (const auto* ex = entry.find("explicit"); ex && ex->is_bool()) tr.explicit_flag = ex->as_bool();
            if (const auto* tid = entry.find("track_id"); tid && tid->is_string()) tr.track_id = clean_text(tid->as_string());
            if (const auto* uri = entry.find("uri"); uri && uri->is_string()) tr.uri = clean_text(uri->as_string());
            if (const auto* u = entry.find("url"); u && u->is_string()) tr.url = clean_text(u->as_string());
            if (const auto* aa = entry.find("added_at"); aa && aa->is_string()) tr.added_at = clean_text(aa->as_string());

            if (tr.url.empty() && (!tr.uri.empty() || !tr.track_id.empty())) {
                auto [cid, curl] = canonical_track_url(!tr.uri.empty() ? tr.uri : tr.track_id);
                if (tr.track_id.empty()) tr.track_id = cid;
                tr.url = curl;
            }
            pl.tracks.push_back(std::move(tr));
        }

        if (const auto* tot = root.find("total_tracks"); tot && tot->is_number()) {
            pl.total_tracks = static_cast<int>(tot->as_int());
        } else {
            pl.total_tracks = static_cast<int>(pl.tracks.size());
        }
        return pl;
    }

    throw EmbedParseError(
        "Unrecognized JSON structure. Expected a spotify2text JSON export or Spotify __NEXT_DATA__ payload.");
}

Playlist load_offline_file(const std::string& file_path) {
    constexpr std::uintmax_t kMaxOfflineFileBytes = 16 * 1024 * 1024;  // 16 MB safety cap
    std::error_code ec;
    auto file_size = std::filesystem::file_size(file_path, ec);
    if (!ec && file_size > kMaxOfflineFileBytes) {
        throw EmbedParseError("File exceeds 16 MB safety limit: " + file_path);
    }

    std::ifstream in(file_path, std::ios::binary);
    if (!in) {
        throw EmbedParseError("Could not open file: " + file_path);
    }
    std::string content;
    content.reserve(ec ? 0 : static_cast<size_t>(file_size));
    char buf[8192];
    while (in.read(buf, sizeof(buf)) || in.gcount() > 0) {
        size_t got = static_cast<size_t>(in.gcount());
        if (content.size() + got > kMaxOfflineFileBytes) {
            throw EmbedParseError("File exceeds 16 MB safety limit: " + file_path);
        }
        content.append(buf, got);
    }

    // Trim leading BOM / whitespace to inspect content type
    size_t i = 0;
    if (content.size() >= 3 &&
        static_cast<unsigned char>(content[0]) == 0xEF &&
        static_cast<unsigned char>(content[1]) == 0xBB &&
        static_cast<unsigned char>(content[2]) == 0xBF) {
        i = 3;
    }
    while (i < content.size() && std::isspace(static_cast<unsigned char>(content[i]))) ++i;

    if (i < content.size() && content[i] == '{') {
        return parse_offline_json(std::string_view(content).substr(i));
    }

    Playlist pl = parse_embed_html(content);
    pl.source = "offline-html";
    return pl;
}

}  // namespace s2t
