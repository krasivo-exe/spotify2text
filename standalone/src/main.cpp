#include <SDL.h>
#if defined(__APPLE__)
#include <OpenGL/gl3.h>
#else
#include <SDL_opengl.h>
#endif

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <thread>

#include "imgui.h"
#include "imgui_impl_opengl3.h"
#include "imgui_impl_sdl2.h"

#include "gui_style.hpp"
#include "s2t/embed.hpp"
#include "s2t/formatters.hpp"
#include "s2t/http.hpp"
#include "s2t/models.hpp"
#include "s2t/parser.hpp"

namespace fs = std::filesystem;

namespace {

constexpr const char* kAppVersion = "1.1.1";

std::string to_lower_copy(std::string_view s) {
    std::string out(s);
    std::transform(out.begin(), out.end(), out.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return out;
}

struct AppState {
    char url_buf[512] = {0};
    char file_buf[512] = {0};
    char filter_buf[256] = {0};
    char template_buf[256] = {0};

    bool opt_plain = false;
    bool opt_header = true;
    bool opt_urls = false;
    bool opt_compact = false;
    bool opt_csv_header = true;

    int active_tab = 0;  // 0=Table, 1=Plain Text, 2=JSON, 3=CSV

    std::mutex mu;
    bool busy = false;
    std::optional<s2t::Playlist> playlist;
    std::string error_msg;
    std::string warning_msg;
    std::string status_toast;

    std::string cached_output;
    bool output_dirty = true;
};

void start_url_fetch(const std::shared_ptr<AppState>& st, std::string raw_url) {
    {
        std::lock_guard<std::mutex> lock(st->mu);
        if (st->busy) return;
        st->busy = true;
        st->error_msg.clear();
        st->warning_msg.clear();
        st->status_toast = "Fetching playlist embed...";
    }

    // Capture shared_ptr by value so AppState safely outlives the window if
    // the user closes the app while a network request is still in flight.
    std::thread([st, url = std::move(raw_url)]() {
        try {
            s2t::Playlist pl = s2t::fetch_playlist_embed(url, 15);
            std::lock_guard<std::mutex> lock(st->mu);
            st->warning_msg = pl.truncated
                                  ? "Public embed returns at most 100 tracks (zero-API standalone mode)."
                                  : "";
            st->playlist = std::move(pl);
            st->output_dirty = true;
            st->status_toast = "Loaded playlist.";
            st->busy = false;
        } catch (const std::exception& exc) {
            std::lock_guard<std::mutex> lock(st->mu);
            st->error_msg = exc.what();
            st->status_toast.clear();
            st->busy = false;
        }
    }).detach();
}

void load_local_file_offline(const std::shared_ptr<AppState>& st, const std::string& path) {
    std::lock_guard<std::mutex> lock(st->mu);
    st->error_msg.clear();
    st->warning_msg.clear();
    try {
        s2t::Playlist pl = s2t::load_offline_file(path);
        st->warning_msg = pl.truncated
                              ? "Source file contained the first 100 tracks from Spotify's embed."
                              : "";
        st->playlist = std::move(pl);
        st->output_dirty = true;
        st->status_toast = "Loaded offline file: " + path;
    } catch (const std::exception& exc) {
        st->error_msg = exc.what();
    }
}

std::string render_active_export(const AppState& st, const s2t::Playlist& pl) {
    if (st.active_tab == 2) {
        return s2t::format_json(pl, s2t::JsonFormatOptions{st.opt_compact});
    }
    if (st.active_tab == 3) {
        return s2t::format_csv(pl, s2t::CsvFormatOptions{st.opt_csv_header});
    }
    s2t::TextFormatOptions topts;
    topts.include_header = st.opt_header;
    topts.plain = st.opt_plain;
    topts.include_urls = st.opt_urls;
    topts.custom_template = st.template_buf;
    return s2t::format_text(pl, topts);
}

const char* active_extension(int tab) {
    if (tab == 2) return ".json";
    if (tab == 3) return ".csv";
    return ".txt";
}

const char* active_format_label(int tab) {
    if (tab == 2) return "JSON";
    if (tab == 3) return "CSV";
    return "TEXT";
}

bool save_export_file(const s2t::Playlist& pl, int tab, const std::string& content, std::string& out_path, std::string& err) {
    try {
        fs::path dir = fs::absolute(fs::path("exports")).lexically_normal();
        fs::create_directories(dir);
        std::string stem = s2t::slugify_filename(pl.name, pl.playlist_id.empty() ? "playlist" : pl.playlist_id);
        fs::path dest = (dir / (stem + active_extension(tab))).lexically_normal();
        // Defense-in-depth containment check inside exports/
        if (dest.parent_path() != dir) {
            err = "Blocked export outside exports/ directory.";
            return false;
        }
        std::ofstream out(dest, std::ios::binary | std::ios::trunc);
        if (!out) {
            err = "Could not open file for writing: " + dest.string();
            return false;
        }
        out.write(content.data(), static_cast<std::streamsize>(content.size()));
        out.close();
        out_path = (fs::path("exports") / dest.filename()).string();
        return true;
    } catch (const std::exception& exc) {
        err = exc.what();
        return false;
    }
}

}  // namespace

int main(int argc, char** argv) {
    (void)argc;
    (void)argv;

    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_TIMER) != 0) {
        std::fprintf(stderr, "SDL_Init error: %s\n", SDL_GetError());
        return 1;
    }

    const char* glsl_version = "#version 130";
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_FLAGS, 0);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);
    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);
    SDL_GL_SetAttribute(SDL_GL_STENCIL_SIZE, 8);

    SDL_Window* window = SDL_CreateWindow(
        "spotify2text — Standalone Playlist Converter",
        SDL_WINDOWPOS_CENTERED,
        SDL_WINDOWPOS_CENTERED,
        1040,
        740,
        SDL_WINDOW_OPENGL | SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI);
    if (!window) {
        std::fprintf(stderr, "SDL_CreateWindow error: %s\n", SDL_GetError());
        SDL_Quit();
        return 1;
    }

    SDL_GLContext gl_ctx = SDL_GL_CreateContext(window);
    SDL_GL_MakeCurrent(window, gl_ctx);
    SDL_GL_SetSwapInterval(1);

    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    ImGuiIO& io = ImGui::GetIO();
    io.ConfigFlags |= ImGuiConfigFlags_NavEnableKeyboard;
    io.IniFilename = nullptr;  // Keep standalone execution clean (no stray imgui.ini)

    s2t::gui::apply_cassette_theme();

    ImGui_ImplSDL2_InitForOpenGL(window, gl_ctx);
    ImGui_ImplOpenGL3_Init(glsl_version);

    auto st = std::make_shared<AppState>();
    bool running = true;

    while (running) {
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            ImGui_ImplSDL2_ProcessEvent(&ev);
            if (ev.type == SDL_QUIT) {
                running = false;
            } else if (ev.type == SDL_WINDOWEVENT &&
                       ev.window.event == SDL_WINDOWEVENT_CLOSE &&
                       ev.window.windowID == SDL_GetWindowID(window)) {
                running = false;
            } else if (ev.type == SDL_DROPFILE) {
                // Drag-and-drop a saved .html or .json file directly onto the window!
                if (ev.drop.file) {
                    std::snprintf(st->file_buf, sizeof(st->file_buf), "%s", ev.drop.file);
                    load_local_file_offline(st, ev.drop.file);
                    SDL_free(ev.drop.file);
                }
            }
        }

        ImGui_ImplOpenGL3_NewFrame();
        ImGui_ImplSDL2_NewFrame();
        ImGui::NewFrame();

        const ImGuiViewport* vp = ImGui::GetMainViewport();
        ImGui::SetNextWindowPos(vp->Pos);
        ImGui::SetNextWindowSize(vp->Size);

        ImGuiWindowFlags root_flags = ImGuiWindowFlags_NoDecoration |
                                      ImGuiWindowFlags_NoMove |
                                      ImGuiWindowFlags_NoSavedSettings |
                                      ImGuiWindowFlags_NoBringToFrontOnFocus;

        ImGui::Begin("##root", nullptr, root_flags);

        s2t::gui::draw_cassette_header();

        // Snapshot shared async state safely under mutex (including output_dirty)
        bool busy_now = false;
        bool dirty_now = false;
        std::optional<s2t::Playlist> current_pl;
        std::string err_copy;
        std::string warn_copy;
        std::string toast_copy;
        {
            std::lock_guard<std::mutex> lock(st->mu);
            busy_now = st->busy;
            dirty_now = st->output_dirty;
            st->output_dirty = false;
            current_pl = st->playlist;
            err_copy = st->error_msg;
            warn_copy = st->warning_msg;
            toast_copy = st->status_toast;
        }

        // ---- Input Deck ----
        ImGui::BeginChild("##input_deck", ImVec2(0, 118), true);
        {
            float avail = ImGui::GetContentRegionAvail().x;
            float btn_w = 128.0f;

            ImGui::TextColored(s2t::gui::kInkMuted, "SPOTIFY PLAYLIST LINK / URI / ID (NO API KEYS NEEDED)");
            ImGui::SetNextItemWidth(avail - btn_w - 10.0f);
            bool enter_url = ImGui::InputTextWithHint(
                "##url",
                "https://open.spotify.com/playlist/... or spotify:playlist:...",
                st->url_buf,
                sizeof(st->url_buf),
                ImGuiInputTextFlags_EnterReturnsTrue);

            ImGui::SameLine();
            ImGui::BeginDisabled(busy_now || st->url_buf[0] == '\0');
            ImGui::PushStyleColor(ImGuiCol_Button, s2t::gui::kOrange);
            ImGui::PushStyleColor(ImGuiCol_ButtonHovered, s2t::gui::kOrangeHi);
            ImGui::PushStyleColor(ImGuiCol_Text, ImVec4(0.08f, 0.04f, 0.02f, 1.0f));
            bool click_convert = ImGui::Button(busy_now ? "FETCHING..." : "CONVERT", ImVec2(btn_w, 0));
            ImGui::PopStyleColor(3);
            ImGui::EndDisabled();

            if ((enter_url || click_convert) && !busy_now && st->url_buf[0] != '\0') {
                start_url_fetch(st, st->url_buf);
            }

            ImGui::Spacing();
            ImGui::TextColored(s2t::gui::kInkMuted, "OR LOAD LOCAL FILE OFFLINE (SAVED EMBED .HTML OR .JSON — OR DRAG & DROP)");
            ImGui::SetNextItemWidth(avail - btn_w - 10.0f);
            bool enter_file = ImGui::InputTextWithHint(
                "##offline_file",
                "/path/to/playlist.html or /path/to/export.json",
                st->file_buf,
                sizeof(st->file_buf),
                ImGuiInputTextFlags_EnterReturnsTrue);
            ImGui::SameLine();
            ImGui::BeginDisabled(busy_now || st->file_buf[0] == '\0');
            bool click_load = ImGui::Button("LOAD FILE", ImVec2(btn_w, 0));
            ImGui::EndDisabled();

            if ((enter_file || click_load) && !busy_now && st->file_buf[0] != '\0') {
                load_local_file_offline(st, st->file_buf);
            }
        }
        ImGui::EndChild();

        // ---- Status / Error / Warning Bars ----
        if (!err_copy.empty()) {
            ImGui::TextColored(s2t::gui::kError, "ERROR: %s", err_copy.c_str());
        }
        if (!warn_copy.empty()) {
            ImGui::TextColored(s2t::gui::kAmber, "NOTE: %s", warn_copy.c_str());
        }

        // ---- Playlist Summary & Output Console ----
        if (current_pl.has_value()) {
            const s2t::Playlist& pl = *current_pl;
            std::string runtime = s2t::format_total_runtime(pl.tracks);
            std::string meta = (pl.owner.empty() ? "" : ("by " + pl.owner + "  |  ")) +
                               std::to_string(pl.tracks.size()) + " tracks" +
                               (runtime.empty() ? "" : ("  |  " + runtime)) +
                               "  |  source: " + pl.source;

            ImGui::Spacing();
            ImGui::Text("%s", pl.name.c_str());
            ImGui::SameLine();
            ImGui::TextColored(s2t::gui::kAmber, "  [%s]", meta.c_str());

            // Action buttons row
            if (dirty_now) {
                st->cached_output = render_active_export(*st, pl);
                dirty_now = false;
            }

            std::string copy_label = std::string("COPY ") + active_format_label(st->active_tab);
            std::string save_label = std::string("SAVE TO EXPORTS/") + active_extension(st->active_tab);

            ImGui::PushStyleColor(ImGuiCol_Text, s2t::gui::kTeal);
            if (ImGui::Button(copy_label.c_str())) {
                SDL_SetClipboardText(st->cached_output.c_str());
                std::lock_guard<std::mutex> lock(st->mu);
                st->status_toast = std::string("Copied ") + active_format_label(st->active_tab) + " to clipboard.";
            }
            ImGui::PopStyleColor();

            ImGui::SameLine();
            ImGui::PushStyleColor(ImGuiCol_Button, s2t::gui::kOrange);
            ImGui::PushStyleColor(ImGuiCol_ButtonHovered, s2t::gui::kOrangeHi);
            ImGui::PushStyleColor(ImGuiCol_Text, ImVec4(0.08f, 0.04f, 0.02f, 1.0f));
            if (ImGui::Button(save_label.c_str())) {
                std::string saved_path;
                std::string save_err;
                if (save_export_file(pl, st->active_tab, st->cached_output, saved_path, save_err)) {
                    std::lock_guard<std::mutex> lock(st->mu);
                    st->status_toast = "Saved to " + saved_path;
                    st->error_msg.clear();
                } else {
                    std::lock_guard<std::mutex> lock(st->mu);
                    st->error_msg = save_err;
                }
            }
            ImGui::PopStyleColor(3);

            if (!toast_copy.empty()) {
                ImGui::SameLine();
                ImGui::TextColored(s2t::gui::kPhosphor, "  %s", toast_copy.c_str());
            }

            ImGui::Spacing();

            // Output tabs
            if (ImGui::BeginTabBar("##format_tabs")) {
                int prev_tab = st->active_tab;

                if (ImGui::BeginTabItem("TABLE")) {
                    st->active_tab = 0;
                    ImGui::SetNextItemWidth(320.0f);
                    ImGui::InputTextWithHint("##filter", "Filter by title, artist, or album...",
                                             st->filter_buf, sizeof(st->filter_buf));
                    std::string q = to_lower_copy(st->filter_buf);

                    ImGuiTableFlags tflags = ImGuiTableFlags_RowBg |
                                             ImGuiTableFlags_BordersInnerH |
                                             ImGuiTableFlags_ScrollY |
                                             ImGuiTableFlags_Resizable;
                    float table_h = ImGui::GetContentRegionAvail().y - 28.0f;
                    if (table_h < 160.0f) table_h = 160.0f;

                    if (ImGui::BeginTable("##tracks_tbl", 5, tflags, ImVec2(0, table_h))) {
                        ImGui::TableSetupScrollFreeze(0, 1);
                        ImGui::TableSetupColumn("#", ImGuiTableColumnFlags_WidthFixed, 40.0f);
                        ImGui::TableSetupColumn("TITLE", ImGuiTableColumnFlags_WidthStretch, 1.4f);
                        ImGui::TableSetupColumn("ARTIST", ImGuiTableColumnFlags_WidthStretch, 1.1f);
                        ImGui::TableSetupColumn("ALBUM", ImGuiTableColumnFlags_WidthStretch, 0.9f);
                        ImGui::TableSetupColumn("TIME", ImGuiTableColumnFlags_WidthFixed, 68.0f);
                        ImGui::TableHeadersRow();

                        for (const auto& t : pl.tracks) {
                            std::string artists_s = t.artists_str();
                            if (!q.empty()) {
                                std::string hay = to_lower_copy(t.title + " " + artists_s + " " + t.album);
                                if (hay.find(q) == std::string::npos) continue;
                            }
                            ImGui::TableNextRow();
                            ImGui::TableSetColumnIndex(0);
                            ImGui::TextColored(s2t::gui::kOrange, "%d", t.position);
                            ImGui::TableSetColumnIndex(1);
                            ImGui::TextUnformatted(t.title.c_str());
                            ImGui::TableSetColumnIndex(2);
                            ImGui::TextUnformatted(artists_s.c_str());
                            ImGui::TableSetColumnIndex(3);
                            ImGui::TextColored(s2t::gui::kInkMuted, "%s", t.album.empty() ? "-" : t.album.c_str());
                            ImGui::TableSetColumnIndex(4);
                            std::string dur = t.duration_str();
                            ImGui::TextColored(s2t::gui::kAmber, "%s", dur.empty() ? "-" : dur.c_str());
                        }
                        ImGui::EndTable();
                    }
                    ImGui::EndTabItem();
                }

                if (ImGui::BeginTabItem("PLAIN TEXT")) {
                    st->active_tab = 1;
                    bool changed = false;
                    changed |= ImGui::Checkbox("Plain (Artist - Title)", &st->opt_plain);
                    ImGui::SameLine();
                    changed |= ImGui::Checkbox("Header", &st->opt_header);
                    ImGui::SameLine();
                    changed |= ImGui::Checkbox("Track URLs", &st->opt_urls);
                    ImGui::SameLine();
                    ImGui::SetNextItemWidth(300.0f);
                    changed |= ImGui::InputTextWithHint("##tpl", "Custom template: {position}. {title} - {artists}",
                                                        st->template_buf, sizeof(st->template_buf));
                    if (changed || prev_tab != st->active_tab) {
                        st->cached_output = render_active_export(*st, pl);
                    }

                    ImGui::PushStyleColor(ImGuiCol_FrameBg, s2t::gui::kCrtBg);
                    ImGui::PushStyleColor(ImGuiCol_Text, s2t::gui::kCrtText);
                    ImGui::InputTextMultiline("##txt_out",
                                              st->cached_output.data(),
                                              st->cached_output.size() + 1,
                                              ImVec2(-1.0f, ImGui::GetContentRegionAvail().y - 28.0f),
                                              ImGuiInputTextFlags_ReadOnly);
                    ImGui::PopStyleColor(2);
                    ImGui::EndTabItem();
                }

                if (ImGui::BeginTabItem("JSON")) {
                    st->active_tab = 2;
                    bool changed = ImGui::Checkbox("Compact JSON", &st->opt_compact);
                    if (changed || prev_tab != st->active_tab) {
                        st->cached_output = render_active_export(*st, pl);
                    }
                    ImGui::PushStyleColor(ImGuiCol_FrameBg, s2t::gui::kCrtBg);
                    ImGui::PushStyleColor(ImGuiCol_Text, s2t::gui::kCrtText);
                    ImGui::InputTextMultiline("##json_out",
                                              st->cached_output.data(),
                                              st->cached_output.size() + 1,
                                              ImVec2(-1.0f, ImGui::GetContentRegionAvail().y - 28.0f),
                                              ImGuiInputTextFlags_ReadOnly);
                    ImGui::PopStyleColor(2);
                    ImGui::EndTabItem();
                }

                if (ImGui::BeginTabItem("CSV")) {
                    st->active_tab = 3;
                    bool changed = ImGui::Checkbox("Include column header", &st->opt_csv_header);
                    if (changed || prev_tab != st->active_tab) {
                        st->cached_output = render_active_export(*st, pl);
                    }
                    ImGui::PushStyleColor(ImGuiCol_FrameBg, s2t::gui::kCrtBg);
                    ImGui::PushStyleColor(ImGuiCol_Text, s2t::gui::kCrtText);
                    ImGui::InputTextMultiline("##csv_out",
                                              st->cached_output.data(),
                                              st->cached_output.size() + 1,
                                              ImVec2(-1.0f, ImGui::GetContentRegionAvail().y - 28.0f),
                                              ImGuiInputTextFlags_ReadOnly);
                    ImGui::PopStyleColor(2);
                    ImGui::EndTabItem();
                }

                if (prev_tab != st->active_tab && st->active_tab == 0) {
                    st->cached_output = render_active_export(*st, pl);
                }
                ImGui::EndTabBar();
            }
        } else {
            ImGui::Spacing();
            ImGui::TextColored(
                s2t::gui::kInkMuted,
                "Paste a public Spotify playlist URL above, or drop a saved .html / .json file anywhere on this window.");
            if (!toast_copy.empty()) {
                ImGui::TextColored(s2t::gui::kAmber, "%s", toast_copy.c_str());
            }
        }

        // Footer
        ImGui::SetCursorPosY(ImGui::GetWindowHeight() - 24.0f);
        ImGui::TextColored(s2t::gui::kInkMuted,
                           "spotify2text %s  |  Zero-API Standalone C++  |  GPL-3.0",
                           kAppVersion);

        ImGui::End();

        ImGui::Render();
        glViewport(0, 0, static_cast<int>(io.DisplaySize.x), static_cast<int>(io.DisplaySize.y));
        glClearColor(s2t::gui::kBg.x, s2t::gui::kBg.y, s2t::gui::kBg.z, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT);
        ImGui_ImplOpenGL3_RenderDrawData(ImGui::GetDrawData());
        SDL_GL_SwapWindow(window);
    }

    ImGui_ImplOpenGL3_Shutdown();
    ImGui_ImplSDL2_Shutdown();
    ImGui::DestroyContext();
    SDL_GL_DeleteContext(gl_ctx);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
