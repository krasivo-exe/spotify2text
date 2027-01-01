#pragma once

#include "imgui.h"

namespace s2t::gui {

// Cassette Futurism palette (matches spotify2text Web UI)
inline constexpr ImVec4 kBg          = {0.078f, 0.075f, 0.067f, 1.0f};  // #141311
inline constexpr ImVec4 kChassis     = {0.118f, 0.110f, 0.098f, 1.0f};  // #1e1c19
inline constexpr ImVec4 kChassisHi   = {0.153f, 0.141f, 0.125f, 1.0f};  // #272420
inline constexpr ImVec4 kWell        = {0.063f, 0.059f, 0.051f, 1.0f};  // #100f0d
inline constexpr ImVec4 kCrtBg       = {0.039f, 0.067f, 0.051f, 1.0f};  // #0a110d
inline constexpr ImVec4 kCrtText     = {0.749f, 0.910f, 0.796f, 1.0f};  // #bfe8cb
inline constexpr ImVec4 kBorder      = {0.290f, 0.267f, 0.231f, 1.0f};  // #4a443b
inline constexpr ImVec4 kInk         = {0.925f, 0.902f, 0.847f, 1.0f};  // #ece6d8
inline constexpr ImVec4 kInkMuted    = {0.608f, 0.576f, 0.518f, 1.0f};  // #9b9384
inline constexpr ImVec4 kRust        = {0.722f, 0.227f, 0.141f, 1.0f};  // #b83a24
inline constexpr ImVec4 kOrange      = {0.851f, 0.325f, 0.149f, 1.0f};  // #d95326
inline constexpr ImVec4 kOrangeHi    = {0.918f, 0.384f, 0.204f, 1.0f};  // #ea6234
inline constexpr ImVec4 kAmber       = {0.875f, 0.635f, 0.173f, 1.0f};  // #dfa22c
inline constexpr ImVec4 kTeal        = {0.298f, 0.639f, 0.604f, 1.0f};  // #4ca39a
inline constexpr ImVec4 kPhosphor    = {0.345f, 0.839f, 0.553f, 1.0f};  // #58d68d
inline constexpr ImVec4 kError       = {0.953f, 0.671f, 0.627f, 1.0f};  // #f3aba0

inline void apply_cassette_theme() {
    ImGuiStyle& style = ImGui::GetStyle();
    style.WindowPadding = ImVec2(18, 16);
    style.FramePadding = ImVec2(10, 7);
    style.ItemSpacing = ImVec2(10, 8);
    style.ItemInnerSpacing = ImVec2(8, 6);
    style.WindowRounding = 0.0f;
    style.ChildRounding = 3.0f;
    style.FrameRounding = 3.0f;
    style.PopupRounding = 3.0f;
    style.ScrollbarRounding = 3.0f;
    style.GrabRounding = 2.0f;
    style.TabRounding = 3.0f;
    style.WindowBorderSize = 0.0f;
    style.ChildBorderSize = 1.0f;
    style.FrameBorderSize = 1.0f;

    ImVec4* c = style.Colors;
    c[ImGuiCol_Text] = kInk;
    c[ImGuiCol_TextDisabled] = kInkMuted;
    c[ImGuiCol_WindowBg] = kBg;
    c[ImGuiCol_ChildBg] = kChassis;
    c[ImGuiCol_PopupBg] = kChassisHi;
    c[ImGuiCol_Border] = kBorder;
    c[ImGuiCol_BorderShadow] = ImVec4(0, 0, 0, 0.45f);
    c[ImGuiCol_FrameBg] = kWell;
    c[ImGuiCol_FrameBgHovered] = kChassisHi;
    c[ImGuiCol_FrameBgActive] = kChassisHi;
    c[ImGuiCol_TitleBg] = kChassis;
    c[ImGuiCol_TitleBgActive] = kChassisHi;
    c[ImGuiCol_MenuBarBg] = kChassis;
    c[ImGuiCol_ScrollbarBg] = kWell;
    c[ImGuiCol_ScrollbarGrab] = kBorder;
    c[ImGuiCol_ScrollbarGrabHovered] = kInkMuted;
    c[ImGuiCol_ScrollbarGrabActive] = kOrange;
    c[ImGuiCol_CheckMark] = kOrange;
    c[ImGuiCol_SliderGrab] = kOrange;
    c[ImGuiCol_SliderGrabActive] = kOrangeHi;
    c[ImGuiCol_Button] = kChassisHi;
    c[ImGuiCol_ButtonHovered] = ImVec4(0.20f, 0.185f, 0.165f, 1.0f);
    c[ImGuiCol_ButtonActive] = kOrange;
    c[ImGuiCol_Header] = ImVec4(0.851f, 0.325f, 0.149f, 0.25f);
    c[ImGuiCol_HeaderHovered] = ImVec4(0.851f, 0.325f, 0.149f, 0.40f);
    c[ImGuiCol_HeaderActive] = ImVec4(0.851f, 0.325f, 0.149f, 0.55f);
    c[ImGuiCol_Separator] = kBorder;
    c[ImGuiCol_Tab] = kWell;
    c[ImGuiCol_TabHovered] = kChassisHi;
    c[ImGuiCol_TabActive] = kOrange;
    c[ImGuiCol_TableHeaderBg] = kChassisHi;
    c[ImGuiCol_TableBorderStrong] = kBorder;
    c[ImGuiCol_TableBorderLight] = ImVec4(0.18f, 0.17f, 0.15f, 1.0f);
    c[ImGuiCol_TableRowBg] = kWell;
    c[ImGuiCol_TableRowBgAlt] = ImVec4(0.082f, 0.078f, 0.070f, 1.0f);
    c[ImGuiCol_TextSelectedBg] = ImVec4(0.298f, 0.639f, 0.604f, 0.35f);
}

// Draw the centered SPOTIFY2TEXT header with 4-band TDK/Maxell cassette stripes
inline void draw_cassette_header() {
    ImDrawList* dl = ImGui::GetWindowDrawList();
    float avail_w = ImGui::GetContentRegionAvail().x;
    const char* title = "SPOTIFY2TEXT";

    ImGui::SetWindowFontScale(1.75f);
    ImVec2 text_sz = ImGui::CalcTextSize(title);
    ImVec2 cursor = ImGui::GetCursorScreenPos();
    float cx = cursor.x + (avail_w - text_sz.x) * 0.5f;
    float cy = cursor.y + 4.0f;

    // Subtle Scanimate-style warm cassette-pigment extrusion
    dl->AddText(ImVec2(cx - 4.0f, cy + 4.0f), ImGui::ColorConvertFloat4ToU32(kTeal), title);
    dl->AddText(ImVec2(cx - 3.0f, cy + 3.0f), ImGui::ColorConvertFloat4ToU32(kRust), title);
    dl->AddText(ImVec2(cx - 2.0f, cy + 2.0f), ImGui::ColorConvertFloat4ToU32(kOrange), title);
    dl->AddText(ImVec2(cx - 1.0f, cy + 1.0f), ImGui::ColorConvertFloat4ToU32(kAmber), title);
    dl->AddText(ImVec2(cx, cy), ImGui::ColorConvertFloat4ToU32(kInk), title);

    ImGui::Dummy(ImVec2(avail_w, text_sz.y + 10.0f));
    ImGui::SetWindowFontScale(1.0f);

    // 4-band cassette tape stripe graphic
    ImVec2 bar_pos = ImGui::GetCursorScreenPos();
    float bar_w = avail_w < 560.0f ? avail_w : 560.0f;
    float x0 = bar_pos.x + (avail_w - bar_w) * 0.5f;
    const ImVec4 colors[4] = {kRust, kOrange, kAmber, kTeal};
    for (int i = 0; i < 4; ++i) {
        float inset = static_cast<float>(i) * 28.0f;
        float y = bar_pos.y + static_cast<float>(i) * 4.0f;
        dl->AddLine(ImVec2(x0 + inset, y), ImVec2(x0 + bar_w - inset, y),
                    ImGui::ColorConvertFloat4ToU32(colors[i]), 2.0f);
    }
    ImGui::Dummy(ImVec2(avail_w, 20.0f));
}

}  // namespace s2t::gui
