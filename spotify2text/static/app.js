(() => {
  "use strict";

  const state = {
    playlist: null,
    suggestedFilename: "playlist",
    activeTab: "table",
    toastTimer: null,
  };

  const els = {
    versionBadge: document.getElementById("versionBadge"),
    settingsToggleBtn: document.getElementById("settingsToggleBtn"),
    closeSettingsBtn: document.getElementById("closeSettingsBtn"),
    settingsPanel: document.getElementById("settingsPanel"),
    settingsLed: document.getElementById("settingsLed"),
    settingsStatusLine: document.getElementById("settingsStatusLine"),
    settingsForm: document.getElementById("settingsForm"),
    cfgClientId: document.getElementById("cfgClientId"),
    cfgClientSecret: document.getElementById("cfgClientSecret"),
    cfgAccessToken: document.getElementById("cfgAccessToken"),
    saveSettingsBtn: document.getElementById("saveSettingsBtn"),
    clearSettingsBtn: document.getElementById("clearSettingsBtn"),
    form: document.getElementById("convertForm"),
    urlInput: document.getElementById("playlistUrl"),
    sourceSelect: document.getElementById("sourceSelect"),
    convertBtn: document.getElementById("convertBtn"),
    errorBanner: document.getElementById("errorBanner"),
    warningBanner: document.getElementById("warningBanner"),
    resultSection: document.getElementById("resultSection"),
    playlistTitle: document.getElementById("playlistTitle"),
    playlistMeta: document.getElementById("playlistMeta"),
    playlistExternalLink: document.getElementById("playlistExternalLink"),
    tabs: Array.from(document.querySelectorAll(".tab")),
    copyBtn: document.getElementById("copyBtn"),
    downloadBtn: document.getElementById("downloadBtn"),
    saveBtn: document.getElementById("saveBtn"),
    tableControls: document.getElementById("tableControls"),
    textControls: document.getElementById("textControls"),
    jsonControls: document.getElementById("jsonControls"),
    csvControls: document.getElementById("csvControls"),
    tableFilter: document.getElementById("tableFilter"),
    filterCount: document.getElementById("filterCount"),
    optPlain: document.getElementById("optPlain"),
    optHeader: document.getElementById("optHeader"),
    optUrls: document.getElementById("optUrls"),
    optTemplate: document.getElementById("optTemplate"),
    optCompact: document.getElementById("optCompact"),
    optCsvHeader: document.getElementById("optCsvHeader"),
    tableView: document.getElementById("tableView"),
    trackTableBody: document.getElementById("trackTableBody"),
    codeView: document.getElementById("codeView"),
    codeOutput: document.getElementById("codeOutput"),
    toast: document.getElementById("toast"),
  };

  const CSV_COLUMNS = [
    "position",
    "title",
    "artists",
    "album",
    "duration_ms",
    "duration",
    "release_date",
    "explicit",
    "track_id",
    "url",
    "uri",
  ];

  function isSafeHttpsUrl(value) {
    return typeof value === "string" && value.startsWith("https://");
  }

  function showToast(message) {
    els.toast.textContent = message;
    els.toast.classList.remove("hidden");
    if (state.toastTimer) {
      clearTimeout(state.toastTimer);
    }
    state.toastTimer = setTimeout(() => {
      els.toast.classList.add("hidden");
    }, 2800);
  }

  function showError(message) {
    if (!message) {
      els.errorBanner.classList.add("hidden");
      els.errorBanner.textContent = "";
      return;
    }
    els.errorBanner.textContent = message;
    els.errorBanner.classList.remove("hidden");
  }

  function showWarnings(warnings) {
    if (!warnings || warnings.length === 0) {
      els.warningBanner.classList.add("hidden");
      els.warningBanner.textContent = "";
      return;
    }
    els.warningBanner.textContent = warnings.join(" ");
    els.warningBanner.classList.remove("hidden");
  }

  function toggleSettings(forceOpen) {
    const isCurrentlyOpen = !els.settingsPanel.classList.contains("hidden");
    const nextOpen = typeof forceOpen === "boolean" ? forceOpen : !isCurrentlyOpen;
    els.settingsPanel.classList.toggle("hidden", !nextOpen);
    els.settingsToggleBtn.setAttribute("aria-expanded", String(nextOpen));
  }

  function applyStatus(data) {
    if (data.version) {
      els.versionBadge.textContent = `v${data.version}`;
    }

    const sourcesText =
      Array.isArray(data.sources) && data.sources.length > 0
        ? ` (loaded from ${data.sources.join(", ")})`
        : "";

    if (data.has_api_credentials) {
      els.settingsLed.className = "led led-mint";
      els.settingsStatusLine.className = "settings-status";
      els.settingsStatusLine.textContent = `Spotify API Ready · >100 tracks enabled${sourcesText}`;
    } else {
      els.settingsLed.className = "led led-amber";
      els.settingsStatusLine.className = "settings-status is-embed";
      els.settingsStatusLine.textContent = "Zero-Setup Embed Mode · up to 100 tracks (no API keys saved)";
    }

    els.cfgClientId.placeholder = data.has_client_id
      ? `Saved (${data.client_id_masked}) — leave blank to keep`
      : "Paste Spotify Client ID";
    els.cfgClientSecret.placeholder = data.has_client_secret
      ? "Saved — leave blank to keep"
      : "Paste Spotify Client Secret";
    els.cfgAccessToken.placeholder = data.has_access_token
      ? "Saved — leave blank to keep"
      : "Optional Bearer token with playlist-read-private";
  }

  async function loadStatus() {
    try {
      const res = await fetch("/api/status");
      if (!res.ok) return;
      const data = await res.json();
      applyStatus(data);
    } catch {
      // ignore initial status fetch error
    }
  }

  async function handleSaveSettings(event) {
    event.preventDefault();
    showError("");

    const payload = {};
    if (els.cfgClientId.value.trim()) payload.client_id = els.cfgClientId.value.trim();
    if (els.cfgClientSecret.value.trim()) payload.client_secret = els.cfgClientSecret.value.trim();
    if (els.cfgAccessToken.value.trim()) payload.access_token = els.cfgAccessToken.value.trim();

    if (Object.keys(payload).length === 0) {
      showToast("Enter at least one key to update, or click Clear Saved Keys.");
      return;
    }

    els.saveSettingsBtn.disabled = true;
    try {
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        showError(data.error || "Could not save settings.");
        return;
      }

      els.cfgClientId.value = "";
      els.cfgClientSecret.value = "";
      els.cfgAccessToken.value = "";
      applyStatus(data);
      showToast(data.message || "Saved Spotify API credentials.");
    } catch (err) {
      showError(`Could not save settings: ${err.message}`);
    } finally {
      els.saveSettingsBtn.disabled = false;
    }
  }

  async function handleClearSettings() {
    showError("");
    els.clearSettingsBtn.disabled = true;
    try {
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clear: true }),
      });
      const data = await res.json();
      if (!res.ok) {
        showError(data.error || "Could not clear settings.");
        return;
      }
      els.cfgClientId.value = "";
      els.cfgClientSecret.value = "";
      els.cfgAccessToken.value = "";
      applyStatus(data);
      showToast(data.message || "Cleared saved credentials.");
    } catch (err) {
      showError(`Could not clear settings: ${err.message}`);
    } finally {
      els.clearSettingsBtn.disabled = false;
    }
  }

  function formatTotalRuntime(tracks) {
    let totalMs = 0;
    for (const t of tracks) {
      if (typeof t.duration_ms === "number" && t.duration_ms > 0) {
        totalMs += t.duration_ms;
      }
    }
    if (totalMs <= 0) return "";
    const totalMin = Math.floor(totalMs / 60000);
    const hours = Math.floor(totalMin / 60);
    const mins = totalMin % 60;
    return hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
  }

  function renderText(playlist) {
    const plain = els.optPlain.checked;
    const includeHeader = els.optHeader.checked && !plain;
    const includeUrls = els.optUrls.checked;
    const customTemplate = els.optTemplate.value.trim();

    const lines = [];
    if (includeHeader) {
      const parts = [];
      if (playlist.owner) parts.push(`by ${playlist.owner}`);
      parts.push(`${playlist.tracks.length} tracks`);
      lines.push(`# ${playlist.name} (${parts.join(", ")})`);
      lines.push(playlist.url);
      lines.push("");
    }

    let tpl = customTemplate || (plain ? "{artists} - {title}" : "{position}. {artists} - {title}");
    if (!customTemplate && includeUrls) {
      tpl += " ({url})";
    }

    for (const t of playlist.tracks) {
      const vars = {
        position: String(t.position),
        index: String(t.position),
        title: t.title || "",
        name: t.title || "",
        artists: t.artists_str || "Unknown Artist",
        artist: (t.artists && t.artists[0]) || "Unknown Artist",
        album: t.album || "",
        duration: t.duration || "",
        duration_ms: t.duration_ms == null ? "" : String(t.duration_ms),
        release_date: t.release_date || "",
        explicit: t.explicit ? "explicit" : "",
        track_id: t.track_id || "",
        id: t.track_id || "",
        url: t.url || "",
        uri: t.uri || "",
        added_at: t.added_at || "",
      };
      const rendered = tpl
        .replace(/\{([a-zA-Z0-9_]+)\}/g, (match, key) => (key in vars ? vars[key] : match))
        .replace(/ \(\)/g, "")
        .trimEnd();
      lines.push(rendered);
    }

    return lines.length ? lines.join("\n") + "\n" : "";
  }

  function renderJson(playlist) {
    return els.optCompact.checked
      ? JSON.stringify(playlist) + "\n"
      : JSON.stringify(playlist, null, 2) + "\n";
  }

  function csvEscape(value) {
    const str = value == null ? "" : String(value);
    if (/[",\r\n]/.test(str)) {
      return `"${str.replace(/"/g, '""')}"`;
    }
    return str;
  }

  function renderCsv(playlist) {
    const rows = [];
    if (els.optCsvHeader.checked) {
      rows.push(CSV_COLUMNS.join(","));
    }
    for (const t of playlist.tracks) {
      const cols = [
        t.position,
        t.title || "",
        t.artists_str || "",
        t.album || "",
        t.duration_ms == null ? "" : t.duration_ms,
        t.duration || "",
        t.release_date || "",
        t.explicit == null ? "" : String(t.explicit),
        t.track_id || "",
        t.url || "",
        t.uri || "",
      ];
      rows.push(cols.map(csvEscape).join(","));
    }
    return rows.join("\n") + "\n";
  }

  function getActiveExportFormat() {
    if (state.activeTab === "json") return "json";
    if (state.activeTab === "csv") return "csv";
    return "text";
  }

  function getActiveExportContent() {
    if (!state.playlist) return "";
    const fmt = getActiveExportFormat();
    if (fmt === "json") return renderJson(state.playlist);
    if (fmt === "csv") return renderCsv(state.playlist);
    return renderText(state.playlist);
  }

  function renderTable() {
    if (!state.playlist) return;
    const query = els.tableFilter.value.trim().toLowerCase();
    const tracks = state.playlist.tracks;
    const filtered = query
      ? tracks.filter((t) => {
          const hay = `${t.title} ${t.artists_str} ${t.album}`.toLowerCase();
          return hay.includes(query);
        })
      : tracks;

    els.filterCount.textContent = query
      ? `Showing ${filtered.length} of ${tracks.length} tracks`
      : `${tracks.length} tracks`;

    const frag = document.createDocumentFragment();
    for (const t of filtered) {
      const tr = document.createElement("tr");

      const tdNum = document.createElement("td");
      tdNum.className = "col-num";
      tdNum.textContent = String(t.position);

      const tdTitle = document.createElement("td");
      tdTitle.textContent = t.title || "";
      if (t.explicit) {
        const tag = document.createElement("span");
        tag.className = "explicit-tag";
        tag.textContent = "E";
        tag.title = "Explicit";
        tdTitle.appendChild(tag);
      }

      const tdArtist = document.createElement("td");
      tdArtist.textContent = t.artists_str || "";

      const tdAlbum = document.createElement("td");
      tdAlbum.className = "col-album";
      tdAlbum.textContent = t.album || "—";

      const tdDur = document.createElement("td");
      tdDur.className = "col-dur";
      tdDur.textContent = t.duration || "—";

      const tdLink = document.createElement("td");
      tdLink.className = "col-link";
      if (isSafeHttpsUrl(t.url)) {
        const a = document.createElement("a");
        a.className = "track-link";
        a.href = t.url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = "Open";
        tdLink.appendChild(a);
      } else {
        tdLink.textContent = "—";
      }

      tr.append(tdNum, tdTitle, tdArtist, tdAlbum, tdDur, tdLink);
      frag.appendChild(tr);
    }

    els.trackTableBody.innerHTML = "";
    els.trackTableBody.appendChild(frag);
  }

  function renderActiveView() {
    if (!state.playlist) return;

    els.tableControls.classList.toggle("hidden", state.activeTab !== "table");
    els.textControls.classList.toggle("hidden", state.activeTab !== "text");
    els.jsonControls.classList.toggle("hidden", state.activeTab !== "json");
    els.csvControls.classList.toggle("hidden", state.activeTab !== "csv");

    if (state.activeTab === "table") {
      els.tableView.classList.remove("hidden");
      els.codeView.classList.add("hidden");
      renderTable();
    } else {
      els.tableView.classList.add("hidden");
      els.codeView.classList.remove("hidden");
      els.codeOutput.textContent = getActiveExportContent();
    }

    const fmtLabel = getActiveExportFormat().toUpperCase();
    els.copyBtn.textContent = `Copy ${fmtLabel}`;
    els.downloadBtn.textContent = `Download .${fmtLabel === "TEXT" ? "txt" : fmtLabel.toLowerCase()}`;
  }

  function setActiveTab(tabName) {
    state.activeTab = tabName;
    for (const tab of els.tabs) {
      const isActive = tab.dataset.tab === tabName;
      tab.classList.toggle("active", isActive);
      tab.setAttribute("aria-selected", String(isActive));
    }
    renderActiveView();
  }

  async function handleConvert(event) {
    event.preventDefault();
    const url = els.urlInput.value.trim();
    if (!url) return;

    showError("");
    showWarnings([]);
    els.convertBtn.disabled = true;
    els.convertBtn.querySelector(".btn-label").textContent = "Fetching…";

    try {
      const res = await fetch("/api/convert", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url,
          source: els.sourceSelect.value,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        showError(data.error || `Request failed (HTTP ${res.status}).`);
        return;
      }

      state.playlist = data.playlist;
      state.suggestedFilename = data.suggested_filename || "playlist";
      els.tableFilter.value = "";

      const pl = state.playlist;
      els.playlistTitle.textContent = pl.name;
      const metaParts = [];
      if (pl.owner) metaParts.push(`by ${pl.owner}`);
      metaParts.push(`${pl.tracks.length} tracks`);
      const runtime = formatTotalRuntime(pl.tracks);
      if (runtime) metaParts.push(runtime);
      metaParts.push(pl.source === "api" ? "via Spotify Web API" : "via Public Embed");
      els.playlistMeta.textContent = metaParts.join(" · ");
      els.playlistExternalLink.href = isSafeHttpsUrl(pl.url) ? pl.url : "#";

      showWarnings(data.warnings || []);
      els.resultSection.classList.remove("hidden");
      renderActiveView();
    } catch (err) {
      showError(`Could not reach local server: ${err.message}`);
    } finally {
      els.convertBtn.disabled = false;
      els.convertBtn.querySelector(".btn-label").textContent = "Convert";
    }
  }

  async function handleCopy() {
    const content = getActiveExportContent();
    if (!content) return;
    try {
      await navigator.clipboard.writeText(content);
      showToast(`Copied ${getActiveExportFormat().toUpperCase()} to clipboard!`);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = content;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      showToast(`Copied ${getActiveExportFormat().toUpperCase()} to clipboard!`);
    }
  }

  function handleDownload() {
    const content = getActiveExportContent();
    if (!content) return;
    const fmt = getActiveExportFormat();
    const ext = fmt === "text" ? "txt" : fmt;
    const mime =
      fmt === "json"
        ? "application/json;charset=utf-8"
        : fmt === "csv"
          ? "text/csv;charset=utf-8"
          : "text/plain;charset=utf-8";

    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${state.suggestedFilename}.${ext}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast(`Downloaded ${state.suggestedFilename}.${ext}`);
  }

  async function handleSave() {
    const content = getActiveExportContent();
    if (!content) return;
    const fmt = getActiveExportFormat();
    els.saveBtn.disabled = true;

    try {
      const res = await fetch("/api/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          filename: state.suggestedFilename,
          format: fmt,
          content,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        showError(data.error || "Could not save export.");
        return;
      }
      showToast(`Saved to ${data.saved_path}`);
    } catch (err) {
      showError(`Save failed: ${err.message}`);
    } finally {
      els.saveBtn.disabled = false;
    }
  }

  els.settingsToggleBtn.addEventListener("click", () => toggleSettings());
  els.closeSettingsBtn.addEventListener("click", () => toggleSettings(false));
  els.settingsForm.addEventListener("submit", handleSaveSettings);
  els.clearSettingsBtn.addEventListener("click", handleClearSettings);

  els.form.addEventListener("submit", handleConvert);
  els.copyBtn.addEventListener("click", handleCopy);
  els.downloadBtn.addEventListener("click", handleDownload);
  els.saveBtn.addEventListener("click", handleSave);

  for (const tab of els.tabs) {
    tab.addEventListener("click", () => setActiveTab(tab.dataset.tab));
  }

  els.tableFilter.addEventListener("input", renderTable);
  for (const control of [
    els.optPlain,
    els.optHeader,
    els.optUrls,
    els.optTemplate,
    els.optCompact,
    els.optCsvHeader,
  ]) {
    control.addEventListener("input", renderActiveView);
    control.addEventListener("change", renderActiveView);
  }

  loadStatus();
})();
