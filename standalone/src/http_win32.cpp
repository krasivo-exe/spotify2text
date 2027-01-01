#include "s2t/http.hpp"

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winhttp.h>

#include <vector>

#include "s2t/embed.hpp"
#include "s2t/parser.hpp"

namespace s2t {

namespace {

std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return {};
    int len = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    std::wstring out(static_cast<size_t>(len), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), out.data(), len);
    return out;
}

std::string wide_to_utf8(const std::wstring& w) {
    if (w.empty()) return {};
    int len = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    std::string out(static_cast<size_t>(len), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), out.data(), len, nullptr, nullptr);
    return out;
}

struct ScopedHInternet {
    HINTERNET h = nullptr;
    explicit ScopedHInternet(HINTERNET handle = nullptr) : h(handle) {}
    ~ScopedHInternet() {
        if (h) WinHttpCloseHandle(h);
    }
    ScopedHInternet(const ScopedHInternet&) = delete;
    ScopedHInternet& operator=(const ScopedHInternet&) = delete;
};

}  // namespace

HttpResponse http_get(const std::string& url, int timeout_seconds) {
    std::wstring wurl = utf8_to_wide(url);

    URL_COMPONENTS comps{};
    comps.dwStructSize = sizeof(comps);
    wchar_t host_buf[256] = {0};
    wchar_t path_buf[2048] = {0};
    comps.lpszHostName = host_buf;
    comps.dwHostNameLength = static_cast<DWORD>(std::size(host_buf));
    comps.lpszUrlPath = path_buf;
    comps.dwUrlPathLength = static_cast<DWORD>(std::size(path_buf));

    if (!WinHttpCrackUrl(wurl.c_str(), static_cast<DWORD>(wurl.size()), 0, &comps)) {
        throw HttpError("Invalid URL: " + url);
    }
    if (comps.nScheme != INTERNET_SCHEME_HTTPS && comps.nScheme != INTERNET_SCHEME_HTTP) {
        throw HttpError("Disallowed URL scheme; only http:// and https:// are permitted.");
    }

    ScopedHInternet session(WinHttpOpen(
        L"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        L"(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
        WINHTTP_NO_PROXY_NAME,
        WINHTTP_NO_PROXY_BYPASS,
        0));
    if (!session.h) {
        throw HttpError("WinHttpOpen failed.");
    }

    int timeout_ms = timeout_seconds * 1000;
    WinHttpSetTimeouts(session.h, timeout_ms, timeout_ms, timeout_ms, timeout_ms);

    ScopedHInternet connect(WinHttpConnect(session.h, host_buf, comps.nPort, 0));
    if (!connect.h) {
        throw HttpError("WinHttpConnect failed for host.");
    }

    DWORD flags = (comps.nScheme == INTERNET_SCHEME_HTTPS) ? WINHTTP_FLAG_SECURE : 0;
    ScopedHInternet request(WinHttpOpenRequest(
        connect.h,
        L"GET",
        path_buf[0] ? path_buf : L"/",
        nullptr,
        WINHTTP_NO_REFERER,
        WINHTTP_DEFAULT_ACCEPT_TYPES,
        flags));
    if (!request.h) {
        throw HttpError("WinHttpOpenRequest failed.");
    }

    // Disallow HTTPS -> HTTP downgrade redirects
    DWORD redirect_policy = WINHTTP_OPTION_REDIRECT_POLICY_DISALLOW_HTTPS_TO_HTTP;
    WinHttpSetOption(request.h, WINHTTP_OPTION_REDIRECT_POLICY, &redirect_policy, sizeof(redirect_policy));

    const wchar_t* extra_headers =
        L"Accept: text/html,application/xhtml+xml,*/*;q=0.8\r\n"
        L"Accept-Language: en-US,en;q=0.9\r\n";

    if (!WinHttpSendRequest(request.h, extra_headers, static_cast<DWORD>(-1),
                            WINHTTP_NO_REQUEST_DATA, 0, 0, 0) ||
        !WinHttpReceiveResponse(request.h, nullptr)) {
        throw HttpError("Network error contacting Spotify via WinHTTP (error " +
                        std::to_string(GetLastError()) + ").");
    }

    HttpResponse resp;
    DWORD status_code = 0;
    DWORD status_size = sizeof(status_code);
    if (WinHttpQueryHeaders(request.h,
                            WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                            WINHTTP_HEADER_NAME_BY_INDEX,
                            &status_code,
                            &status_size,
                            WINHTTP_NO_HEADER_INDEX)) {
        resp.status_code = static_cast<int>(status_code);
    }

    wchar_t final_buf[2048] = {0};
    DWORD final_len = sizeof(final_buf);
    if (WinHttpQueryOption(request.h, WINHTTP_OPTION_URL, final_buf, &final_len)) {
        resp.final_url = wide_to_utf8(final_buf);
    } else {
        resp.final_url = url;
    }

    constexpr size_t kMaxHttpResponseBytes = 16 * 1024 * 1024;  // 16 MB safety cap
    DWORD avail = 0;
    while (WinHttpQueryDataAvailable(request.h, &avail) && avail > 0) {
        if (resp.body.size() + static_cast<size_t>(avail) > kMaxHttpResponseBytes) {
            throw HttpError("Spotify response exceeded 16 MB safety limit.");
        }
        std::vector<char> chunk(avail);
        DWORD read_bytes = 0;
        if (!WinHttpReadData(request.h, chunk.data(), avail, &read_bytes) || read_bytes == 0) {
            break;
        }
        resp.body.append(chunk.data(), read_bytes);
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
