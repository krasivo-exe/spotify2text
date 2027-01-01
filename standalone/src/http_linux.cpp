#include "s2t/http.hpp"

#include <curl/curl.h>

#include "s2t/embed.hpp"
#include "s2t/parser.hpp"

namespace s2t {

namespace {

constexpr const char* kUserAgent =
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

constexpr size_t kMaxHttpResponseBytes = 16 * 1024 * 1024;  // 16 MB safety cap

struct WriteContext {
    std::string* out = nullptr;
    bool overflowed = false;
};

size_t write_cb(char* ptr, size_t size, size_t nmemb, void* userdata) {
    auto* ctx = static_cast<WriteContext*>(userdata);
    size_t bytes = size * nmemb;
    if (ctx->out->size() + bytes > kMaxHttpResponseBytes) {
        ctx->overflowed = true;
        return 0;  // Abort libcurl transfer immediately
    }
    ctx->out->append(ptr, bytes);
    return bytes;
}

struct CurlGlobal {
    CurlGlobal() { curl_global_init(CURL_GLOBAL_DEFAULT); }
    ~CurlGlobal() { curl_global_cleanup(); }
};

void ensure_curl_init() {
    static CurlGlobal instance;
    (void)instance;
}

}  // namespace

HttpResponse http_get(const std::string& url, int timeout_seconds) {
    if (url.rfind("https://", 0) != 0 && url.rfind("http://", 0) != 0) {
        throw HttpError("Disallowed URL scheme; only http:// and https:// are permitted.");
    }

    ensure_curl_init();
    CURL* curl = curl_easy_init();
    if (!curl) {
        throw HttpError("Failed to initialize libcurl.");
    }

    HttpResponse resp;
    WriteContext write_ctx{&resp.body, false};
    char errbuf[CURL_ERROR_SIZE] = {0};

    struct curl_slist* headers = nullptr;
    headers = curl_slist_append(headers, "Accept: text/html,application/xhtml+xml,*/*;q=0.8");
    headers = curl_slist_append(headers, "Accept-Language: en-US,en;q=0.9");

    curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
    curl_easy_setopt(curl, CURLOPT_USERAGENT, kUserAgent);
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, headers);
    curl_easy_setopt(curl, CURLOPT_FOLLOWLOCATION, 1L);
    curl_easy_setopt(curl, CURLOPT_MAXREDIRS, 8L);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, static_cast<long>(timeout_seconds));
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, write_cb);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &write_ctx);
    curl_easy_setopt(curl, CURLOPT_ERRORBUFFER, errbuf);
    curl_easy_setopt(curl, CURLOPT_ACCEPT_ENCODING, "");
#ifdef CURLOPT_PROTOCOLS_STR
    curl_easy_setopt(curl, CURLOPT_PROTOCOLS_STR, "https,http");
    curl_easy_setopt(curl, CURLOPT_REDIR_PROTOCOLS_STR, "https,http");
#else
    curl_easy_setopt(curl, CURLOPT_PROTOCOLS, CURLPROTO_HTTPS | CURLPROTO_HTTP);
    curl_easy_setopt(curl, CURLOPT_REDIR_PROTOCOLS, CURLPROTO_HTTPS | CURLPROTO_HTTP);
#endif

    CURLcode rc = curl_easy_perform(curl);
    long code = 0;
    char* eff_url = nullptr;
    if (rc == CURLE_OK) {
        curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &code);
        curl_easy_getinfo(curl, CURLINFO_EFFECTIVE_URL, &eff_url);
        resp.status_code = static_cast<int>(code);
        if (eff_url) resp.final_url = eff_url;
    }

    curl_slist_free_all(headers);
    curl_easy_cleanup(curl);

    if (write_ctx.overflowed) {
        throw HttpError("Spotify response exceeded 16 MB safety limit.");
    }
    if (rc != CURLE_OK) {
        std::string detail = errbuf[0] ? std::string(errbuf) : curl_easy_strerror(rc);
        throw HttpError("Network error contacting Spotify: " + detail);
    }

    return resp;
}

Playlist fetch_playlist_embed(const std::string& raw_url_or_id, int timeout_seconds) {
    auto resolver = [timeout_seconds](const std::string& short_url) -> std::string {
        HttpResponse r = http_get(short_url, timeout_seconds);
        return r.final_url;
    };
    std::string playlist_id = parse_playlist_id(raw_url_or_id, resolver);
    std::string embed_url = "https://open.spotify.com/embed/playlist/" + playlist_id;

    HttpResponse resp = http_get(embed_url, timeout_seconds);
    if (resp.status_code == 404) {
        throw HttpError("Playlist '" + playlist_id + "' not found (HTTP 404).");
    }
    if (resp.status_code != 200) {
        throw HttpError("Spotify embed returned HTTP " + std::to_string(resp.status_code) + ".");
    }
    return parse_embed_html(resp.body, playlist_id);
}

}  // namespace s2t
