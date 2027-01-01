#include "s2t/formatters.hpp"

#include <sstream>
#include <unordered_map>

#include "s2t/json.hpp"

namespace s2t {

namespace {

std::string render_template(std::string_view tpl, const Track& t) {
    std::unordered_map<std::string_view, std::string> vars;
    vars.emplace("position", std::to_string(t.position));
    vars.emplace("index", std::to_string(t.position));
    vars.emplace("title", t.title);
    vars.emplace("name", t.title);
    std::string artists_joined = t.artists_str();
    vars.emplace("artists", artists_joined.empty() ? "Unknown Artist" : artists_joined);
    vars.emplace("artist", t.artists.empty() ? "Unknown Artist" : t.artists.front());
    vars.emplace("album", t.album);
    vars.emplace("duration", t.duration_str());
    vars.emplace("duration_ms", t.duration_ms.has_value() ? std::to_string(*t.duration_ms) : "");
    vars.emplace("release_date", t.release_date);
    vars.emplace("explicit", (t.explicit_flag.has_value() && *t.explicit_flag) ? "explicit" : "");
    vars.emplace("track_id", t.track_id);
    vars.emplace("id", t.track_id);
    vars.emplace("url", t.url);
    vars.emplace("uri", t.uri);
    vars.emplace("added_at", t.added_at);

    std::string out;
    out.reserve(tpl.size() + 32);
    for (size_t i = 0; i < tpl.size();) {
        if (tpl[i] == '{') {
            size_t close = tpl.find('}', i + 1);
            if (close != std::string_view::npos) {
                std::string_view key = tpl.substr(i + 1, close - i - 1);
                auto it = vars.find(key);
                if (it != vars.end()) {
                    out += it->second;
                    i = close + 1;
                    continue;
                }
            }
        }
        out.push_back(tpl[i++]);
    }

    // Remove empty " ()" if url/duration was missing
    size_t empty_parens = 0;
    while ((empty_parens = out.find(" ()", empty_parens)) != std::string::npos) {
        out.erase(empty_parens, 3);
    }
    while (!out.empty() && (out.back() == ' ' || out.back() == '\t')) {
        out.pop_back();
    }
    return out;
}

std::string csv_escape(std::string_view field) {
    bool needs_quotes = false;
    for (char c : field) {
        if (c == ',' || c == '"' || c == '\n' || c == '\r') {
            needs_quotes = true;
            break;
        }
    }
    if (!needs_quotes) return std::string(field);
    std::string out;
    out.reserve(field.size() + 4);
    out.push_back('"');
    for (char c : field) {
        if (c == '"') out += "\"\"";
        else out.push_back(c);
    }
    out.push_back('"');
    return out;
}

void write_json_str(std::ostringstream& out, std::string_view s) {
    out << '"' << json_escape(s) << '"';
}

}  // namespace

std::string format_text(const Playlist& playlist, const TextFormatOptions& opts) {
    std::ostringstream out;
    bool wrote_any = false;

    if (opts.include_header && !opts.plain) {
        out << "# " << playlist.name << " (";
        if (!playlist.owner.empty()) {
            out << "by " << playlist.owner << ", ";
        }
        out << playlist.tracks.size() << " tracks)\n";
        if (!playlist.url.empty()) {
            out << playlist.url << "\n";
        }
        out << "\n";
        wrote_any = true;
    }

    std::string tpl = !opts.custom_template.empty()
                          ? opts.custom_template
                          : (opts.plain ? "{artists} - {title}" : "{position}. {artists} - {title}");
    if (opts.custom_template.empty() && opts.include_urls) {
        tpl += " ({url})";
    }

    for (const auto& track : playlist.tracks) {
        out << render_template(tpl, track) << "\n";
        wrote_any = true;
    }

    return wrote_any ? out.str() : "";
}

std::string format_json(const Playlist& playlist, const JsonFormatOptions& opts) {
    std::ostringstream out;
    const std::string nl = opts.compact ? "" : "\n";
    const std::string sp = opts.compact ? "" : " ";
    const std::string i1 = opts.compact ? "" : "  ";
    const std::string i2 = opts.compact ? "" : "    ";
    const std::string i3 = opts.compact ? "" : "      ";

    out << "{" << nl;
    out << i1 << "\"id\":" << sp; write_json_str(out, playlist.playlist_id); out << "," << nl;
    out << i1 << "\"name\":" << sp; write_json_str(out, playlist.name); out << "," << nl;
    out << i1 << "\"owner\":" << sp; write_json_str(out, playlist.owner); out << "," << nl;
    out << i1 << "\"description\":" << sp; write_json_str(out, playlist.description); out << "," << nl;
    out << i1 << "\"url\":" << sp; write_json_str(out, playlist.url); out << "," << nl;
    out << i1 << "\"source\":" << sp; write_json_str(out, playlist.source); out << "," << nl;
    out << i1 << "\"total_tracks\":" << sp << playlist.effective_total_tracks() << "," << nl;
    out << i1 << "\"fetched_tracks\":" << sp << playlist.tracks.size() << "," << nl;
    out << i1 << "\"truncated\":" << sp << (playlist.truncated ? "true" : "false") << "," << nl;
    out << i1 << "\"tracks\":" << sp << "[";

    if (!playlist.tracks.empty()) {
        out << nl;
        for (size_t idx = 0; idx < playlist.tracks.size(); ++idx) {
            const auto& t = playlist.tracks[idx];
            out << i2 << "{" << nl;
            out << i3 << "\"position\":" << sp << t.position << "," << nl;
            out << i3 << "\"title\":" << sp; write_json_str(out, t.title); out << "," << nl;
            out << i3 << "\"artists\":" << sp << "[";
            for (size_t a = 0; a < t.artists.size(); ++a) {
                if (a > 0) out << "," << sp;
                write_json_str(out, t.artists[a]);
            }
            out << "]," << nl;
            out << i3 << "\"album\":" << sp; write_json_str(out, t.album); out << "," << nl;
            out << i3 << "\"duration_ms\":" << sp;
            if (t.duration_ms.has_value()) out << *t.duration_ms; else out << "null";
            out << "," << nl;
            out << i3 << "\"release_date\":" << sp; write_json_str(out, t.release_date); out << "," << nl;
            out << i3 << "\"explicit\":" << sp;
            if (t.explicit_flag.has_value()) out << (*t.explicit_flag ? "true" : "false"); else out << "null";
            out << "," << nl;
            out << i3 << "\"track_id\":" << sp; write_json_str(out, t.track_id); out << "," << nl;
            out << i3 << "\"uri\":" << sp; write_json_str(out, t.uri); out << "," << nl;
            out << i3 << "\"url\":" << sp; write_json_str(out, t.url); out << "," << nl;
            out << i3 << "\"added_at\":" << sp; write_json_str(out, t.added_at); out << "," << nl;
            out << i3 << "\"artists_str\":" << sp; write_json_str(out, t.artists_str()); out << "," << nl;
            out << i3 << "\"duration\":" << sp; write_json_str(out, t.duration_str()); out << nl;
            out << i2 << "}";
            if (idx + 1 < playlist.tracks.size()) out << ",";
            out << nl;
        }
        out << i1;
    }

    out << "]" << nl << "}\n";
    return out.str();
}

std::string format_csv(const Playlist& playlist, const CsvFormatOptions& opts) {
    std::ostringstream out;
    if (opts.include_header) {
        out << "position,title,artists,album,duration_ms,duration,release_date,explicit,track_id,url,uri\n";
    }
    for (const auto& t : playlist.tracks) {
        out << t.position << ','
            << csv_escape(t.title) << ','
            << csv_escape(t.artists_str()) << ','
            << csv_escape(t.album) << ','
            << (t.duration_ms.has_value() ? std::to_string(*t.duration_ms) : "") << ','
            << csv_escape(t.duration_str()) << ','
            << csv_escape(t.release_date) << ','
            << (t.explicit_flag.has_value() ? (*t.explicit_flag ? "true" : "false") : "") << ','
            << csv_escape(t.track_id) << ','
            << csv_escape(t.url) << ','
            << csv_escape(t.uri) << '\n';
    }
    return out.str();
}

}  // namespace s2t
