#include <cassert>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>

#include "s2t/embed.hpp"
#include "s2t/formatters.hpp"
#include "s2t/json.hpp"
#include "s2t/models.hpp"
#include "s2t/parser.hpp"

namespace fs = std::filesystem;

namespace {

int g_passed = 0;

void check(bool cond, const char* expr, int line) {
    if (!cond) {
        std::cerr << "FAIL at line " << line << ": " << expr << "\n";
        std::exit(1);
    }
    ++g_passed;
}

#define CHECK(expr) check((expr), #expr, __LINE__)

void test_json_parser() {
    auto v = s2t::parse_json(R"({
        "name": "Caf\u00e9 \uD83C\uDFB5",
        "count": 42,
        "flag": true,
        "empty": null,
        "nested": {"arr": [1, "two", false]}
    })");
    CHECK(v.is_object());
    CHECK(v.find("name")->as_string() == "Café 🎵");
    CHECK(v.find("count")->as_int() == 42);
    CHECK(v.find("flag")->as_bool() == true);
    CHECK(v.find("empty")->is_null());
    const auto* arr = v.find_path({"nested", "arr"});
    CHECK(arr != nullptr && arr->is_array() && arr->as_array().size() == 3);
    CHECK(arr->as_array()[1].as_string() == "two");

    bool threw = false;
    try {
        (void)s2t::parse_json("{bad json}");
    } catch (const s2t::JsonError&) {
        threw = true;
    }
    CHECK(threw);
}

void test_url_parser() {
    const std::string id = "67aGGBTJ6cCpXWBVPm0kmg";
    CHECK(s2t::parse_playlist_id("https://open.spotify.com/playlist/" + id + "?si=abc&pt=123") == id);
    CHECK(s2t::parse_playlist_id("open.spotify.com/playlist/" + id) == id);
    CHECK(s2t::parse_playlist_id("https://open.spotify.com/intl-de/playlist/" + id) == id);
    CHECK(s2t::parse_playlist_id("https://open.spotify.com/embed/playlist/" + id) == id);
    CHECK(s2t::parse_playlist_id("https://open.spotify.com/user/spotify/playlist/" + id) == id);
    CHECK(s2t::parse_playlist_id("spotify:playlist:" + id) == id);
    CHECK(s2t::parse_playlist_id("spotify:user:alice:playlist:" + id) == id);
    CHECK(s2t::parse_playlist_id("  \"" + id + "\"  ") == id);

    auto fake_resolver = [&](const std::string& short_u) {
        CHECK(short_u == "https://spotify.link/abc");
        return "https://open.spotify.com/playlist/" + id;
    };
    CHECK(s2t::parse_playlist_id("https://spotify.link/abc", fake_resolver) == id);

    bool rejected_track = false;
    try {
        (void)s2t::parse_playlist_id("https://open.spotify.com/track/" + id);
    } catch (const s2t::InvalidSpotifyLinkError&) {
        rejected_track = true;
    }
    CHECK(rejected_track);

    bool rejected_empty = false;
    try {
        (void)s2t::parse_playlist_id("   ");
    } catch (const s2t::InvalidSpotifyLinkError&) {
        rejected_empty = true;
    }
    CHECK(rejected_empty);
}

void test_embed_html_and_formatters() {
    const std::string html =
        "<!doctype html><html><body>"
        "<script id=\"__NEXT_DATA__\" type=\"application/json\">"
        R"({"props":{"pageProps":{"state":{"data":{"entity":{
            "name":"Punk &amp; Jazz",
            "subtitle":"Shor",
            "trackList":[
                {"title":"California \u00dcber Alles","subtitle":"Dead Kennedys","duration":207040,"uri":"spotify:track:12yWLmPDd5CXA73vqo97PH","isExplicit":false},
                {"title":"Get \"Lucky\", Live","subtitle":"Daft Punk,\u00a0Pharrell Williams","duration":248413,"uri":"spotify:track:2Foc5Q5nqNiosCNqttzHof","isExplicit":true}
            ]
        }}}}}})"
        "</script></body></html>";

    auto pl = s2t::parse_embed_html(html, "67aGGBTJ6cCpXWBVPm0kmg");
    CHECK(pl.name == "Punk & Jazz");
    CHECK(pl.owner == "Shor");
    CHECK(pl.tracks.size() == 2);
    CHECK(!pl.truncated);
    CHECK(pl.tracks[0].title == "California Über Alles");
    CHECK(pl.tracks[0].duration_str() == "3:27");
    CHECK(pl.tracks[1].artists.size() == 2);
    CHECK(pl.tracks[1].artists[0] == "Daft Punk");
    CHECK(pl.tracks[1].artists[1] == "Pharrell Williams");
    CHECK(pl.tracks[1].url == "https://open.spotify.com/track/2Foc5Q5nqNiosCNqttzHof");

    // Plain text formatting
    std::string txt = s2t::format_text(pl);
    CHECK(txt.find("# Punk & Jazz (by Shor, 2 tracks)\n") == 0);
    CHECK(txt.find("1. Dead Kennedys - California Über Alles\n") != std::string::npos);

    s2t::TextFormatOptions plain_opts;
    plain_opts.plain = true;
    std::string plain = s2t::format_text(pl, plain_opts);
    CHECK(plain.find("Dead Kennedys - California Über Alles\n") == 0);

    s2t::TextFormatOptions tpl_opts;
    tpl_opts.include_header = false;
    tpl_opts.custom_template = "{position}: {title} [{duration}]";
    std::string custom = s2t::format_text(pl, tpl_opts);
    CHECK(custom.find("1: California Über Alles [3:27]\n") == 0);

    // CSV formatting with quotes & commas
    std::string csv = s2t::format_csv(pl);
    CHECK(csv.find("position,title,artists,album,") == 0);
    CHECK(csv.find("\"Get \"\"Lucky\"\", Live\",\"Daft Punk, Pharrell Williams\"") != std::string::npos);

    // JSON formatting & offline round-trip
    std::string json_pretty = s2t::format_json(pl);
    auto reparsed = s2t::parse_offline_json(json_pretty);
    CHECK(reparsed.name == "Punk & Jazz");
    CHECK(reparsed.tracks.size() == 2);
    CHECK(reparsed.tracks[0].title == "California Über Alles");
    CHECK(reparsed.tracks[1].artists_str() == "Daft Punk, Pharrell Williams");

    // Offline file loading (.html and .json)
    fs::path tmp_dir = fs::temp_directory_path() / "s2t_cpp_tests";
    fs::create_directories(tmp_dir);
    fs::path html_file = tmp_dir / "embed.html";
    fs::path json_file = tmp_dir / "export.json";
    {
        std::ofstream f1(html_file, std::ios::binary);
        f1 << html;
        std::ofstream f2(json_file, std::ios::binary);
        f2 << json_pretty;
    }

    auto from_html = s2t::load_offline_file(html_file.string());
    CHECK(from_html.source == "offline-html");
    CHECK(from_html.tracks.size() == 2);

    auto from_json = s2t::load_offline_file(json_file.string());
    CHECK(from_json.source == "offline-json");
    CHECK(from_json.tracks.size() == 2);

    // Oversized offline file (> 16 MB) is rejected cleanly
    fs::path huge_file = tmp_dir / "huge.html";
    {
        std::ofstream f3(huge_file, std::ios::binary);
        f3.seekp((16 * 1024 * 1024) + 16);
        f3.put('x');
    }
    bool rejected_huge = false;
    try {
        (void)s2t::load_offline_file(huge_file.string());
    } catch (const s2t::EmbedParseError&) {
        rejected_huge = true;
    }
    CHECK(rejected_huge);

    fs::remove_all(tmp_dir);
}

void test_helpers() {
    CHECK(s2t::slugify_filename("Breakcore mix to dissociate!!") == "breakcore-mix-to-dissociate");
    CHECK(s2t::slugify_filename("!!!", "fallback") == "fallback");
    CHECK(s2t::format_duration(3665000) == "1:01:05");
    CHECK(s2t::format_duration(83586) == "1:23");
}

}  // namespace

int main(int argc, char** argv) {
    // Optional: pass a real saved .html or .json file path to smoke-test offline parsing
    if (argc == 2) {
        auto pl = s2t::load_offline_file(argv[1]);
        std::cout << "Loaded '" << pl.name << "' (" << pl.tracks.size() << " tracks, source=" << pl.source << ")\n";
        std::cout << s2t::format_text(pl);
        return 0;
    }

    test_json_parser();
    test_url_parser();
    test_embed_html_and_formatters();
    test_helpers();

    std::cout << "All C++ core checks passed (" << g_passed << " assertions).\n";
    return 0;
}
