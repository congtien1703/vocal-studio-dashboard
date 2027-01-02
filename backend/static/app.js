const KEYS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const DRIFT_THRESHOLD_SEC = 0.22;
const RESYNC_COOLDOWN_MS = 600;

let studioState = null;
let modesMeta = [];
let telemetry = {
  vocal_vu: 0, music_vu: 0, master_vu: 0,
  pitch: { detected_hz: 0, input_note: "--", target_note: "--", cents_error: 0, bypassed: true },
  is_playing: false, clock_sec: 0, duration_sec: 0,
  is_recording: false, record_sec: 0, talk_mode: false,
};
let ws = null;
let lastVideoId = null;
let lastIsPlaying = null;
let lastResyncMs = 0;
let sepPollTimer = null;
let recordBusy = false;
let isRecordingLocal = false;
const domCache = {};

function setTextIfChanged(el, key, text) {
  if (domCache[key] !== text) {
    domCache[key] = text;
    el.textContent = text;
  }
}

function setClassIfChanged(el, key, cls) {
  if (domCache[key] !== cls) {
    domCache[key] = cls;
    el.className = cls;
  }
}

function showBannerError(msg) {
  const warn = $("routing-warning");
  warn.textContent = msg;
  warn.classList.remove("hidden");
}

const $ = (id) => document.getElementById(id);

function isSafeHttpUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:";
  } catch {
    return false;
  }
}

function fmtSec(sec) {
  const m = Math.floor((sec || 0) / 60);
  const s = Math.floor((sec || 0) % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

function calcDelayMs(bpm, div) {
  if (div === "off") return "Tắt";
  const mult = div === "1/4" ? 1 : div === "1/8" ? 0.5 : 0.75;
  return `${Math.round((60000 / Math.max(40, bpm || 120)) * mult)} ms`;
}

let patchTimer = null;
let pendingPatch = {};

function mergePatchObj(target, src) {
  for (const [k, v] of Object.entries(src)) {
    if (v && typeof v === "object" && !Array.isArray(v) && target[k] && typeof target[k] === "object") {
      mergePatchObj(target[k], v);
    } else {
      target[k] = v;
    }
  }
}

function flushPatch() {
  patchTimer = null;
  const payload = pendingPatch;
  pendingPatch = {};
  if (Object.keys(payload).length === 0) return;
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "patch", payload }));
  } else {
    fetch("/api/params", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).catch(() => {});
  }
}

function sendPatch(patch) {
  mergePatchObj(pendingPatch, patch);
  if (!patchTimer) {
    patchTimer = setTimeout(flushPatch, 35);
  }
}

async function refreshState() {
  const res = await fetch("/api/state");
  if (!res.ok) return;
  studioState = await res.json();
  renderState();
}

async function loadModes() {
  const res = await fetch("/api/modes");
  if (res.ok) {
    const data = await res.json();
    modesMeta = data.modes || [];
  }
  renderModeBar();
}

async function loadPlugins() {
  const res = await fetch("/api/plugins");
  if (!res.ok) return;
  const { plugins } = await res.json();
  const sel = $("plugin-select");
  const cur = studioState?.config?.auto_tune?.plugin_path || "";
  sel.innerHTML = `<option value="">Built-in Signalsmith Stretch (Mặc định)</option>`;
  for (const p of plugins || []) {
    const opt = document.createElement("option");
    opt.value = p.path;
    opt.textContent = `[${p.format}] ${p.name}`;
    sel.appendChild(opt);
  }
  sel.value = cur;
}

function renderModeBar() {
  const bar = $("mode-bar");
  if (bar.childElementCount === modesMeta.length + 1) {
    bar.querySelectorAll(".mode-btn[data-mode]").forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === studioState?.active_mode);
    });
    return;
  }
  bar.textContent = "";
  for (const m of modesMeta) {
    const btn = document.createElement("button");
    btn.dataset.mode = m.id;
    btn.className = `mode-btn ${studioState?.active_mode === m.id ? "active" : ""}`;
    btn.textContent = m.label;
    btn.title = m.desc;
    btn.onclick = async () => {
      const r = await fetch(`/api/mode/${m.id}`, { method: "POST" });
      if (r.ok) {
        studioState = await r.json();
        renderState();
      }
    };
    bar.appendChild(btn);
  }
  const reset = document.createElement("button");
  reset.className = "mode-btn";
  reset.textContent = "↺";
  reset.title = "Đưa chế độ hiện tại về mặc định";
  reset.onclick = async () => {
    if (!studioState) return;
    const r = await fetch(`/api/mode/${studioState.active_mode}/reset`, { method: "POST" });
    if (r.ok) {
      studioState = await r.json();
      renderState();
    }
  };
  bar.appendChild(reset);
}

function renderState() {
  if (!studioState) return;
  const { config, routing, track, talk_mode } = studioState;
  const { auto_tune: at, space, tone, mixer } = config;
  const bpm = studioState.bpm_override ?? track?.bpm ?? 120;

  renderModeBar();
  $("obs-badge").classList.toggle("hidden", !routing.stream_active);

  const warn = $("routing-warning");
  if (routing.warning) {
    warn.textContent = routing.warning;
    warn.classList.remove("hidden");
  } else {
    warn.classList.add("hidden");
  }

  // Topbar toggles
  const btnTalk = $("btn-talk");
  btnTalk.textContent = talk_mode ? "Đang nói (Clean)" : "Đang hát (FX)";
  btnTalk.className = `btn ${talk_mode ? "cyan-soft" : ""}`;

  const btnMon = $("btn-mon-mic");
  btnMon.textContent = mixer.mute_mic_in_monitor ? "Tắt Mic tai nghe" : "Nghe Mic";
  btnMon.className = `btn ${mixer.mute_mic_in_monitor ? "amber-soft" : ""}`;

  const btnRecSrc = $("btn-rec-src");
  const isVoiceOnlyRec = (mixer.record_source || "vocal_only") === "vocal_only";
  btnRecSrc.textContent = isVoiceOnlyRec ? "Chỉ thu giọng" : "Giọng + Nhạc";
  btnRecSrc.className = `btn ${isVoiceOnlyRec ? "green-soft" : ""}`;

  // Mixer
  $("fader-vocal").value = mixer.vocal_volume;
  $("val-vocal").textContent = `${Math.round(mixer.vocal_volume * 100)}%`;
  $("fader-music").value = mixer.music_volume;
  $("val-music").textContent = `${Math.round(mixer.music_volume * 100)}%`;
  $("fader-master").value = mixer.master_volume;
  $("val-master").textContent = `${Math.round(mixer.master_volume * 100)}%`;

  $("mute-vocal").className = `btn sm ${mixer.vocal_muted ? "muted" : ""}`;
  $("mute-music").className = `btn sm ${mixer.music_muted ? "muted" : ""}`;
  $("mute-master").className = `btn sm ${mixer.master_muted ? "muted" : ""}`;
  $("solo-vocal").className = `btn sm ${mixer.solo_channel === "vocal" ? "amber" : ""}`;
  $("solo-music").className = `btn sm ${mixer.solo_channel === "music" ? "amber" : ""}`;

  // Voice isolation & Studio Voice
  const vOnly = tone.voice_only_filter !== false;
  const hasGtcrn = Boolean(studioState.neural_gtcrn_available);
  $("btn-voice-only").textContent = hasGtcrn
    ? (vOnly ? "AI GTCRN: ON" : "AI GTCRN: OFF")
    : (vOnly ? "Chỉ giọng nói: ON" : "Chỉ giọng nói: OFF");
  $("btn-voice-only").className = `pill ${vOnly ? "green" : "off"}`;

  const deHumOn = tone.de_hum !== false;
  $("btn-dehum").className = `pill ${deHumOn ? "green" : "off"}`;

  const curVStyle = tone.voice_style || "neutral";
  document.querySelectorAll("#voice-styles .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.vstyle === curVStyle);
  });

  $("sl-gain").value = tone.input_gain_db;
  $("val-gain").textContent = `${tone.input_gain_db > 0 ? "+" : ""}${tone.input_gain_db.toFixed(1)} dB`;
  $("sl-denoise").value = tone.noise_reduction ?? 0.45;
  $("val-denoise").textContent = `${Math.round((tone.noise_reduction ?? 0.45) * 100)}%`;
  $("sl-gate").value = tone.gate_threshold_db;
  $("val-gate").textContent = `${Math.round(tone.gate_threshold_db)} dB`;
  $("sl-leveler").value = tone.auto_leveler ?? 0.35;
  $("val-leveler").textContent = `${Math.round((tone.auto_leveler ?? 0.35) * 100)}%`;
  $("sl-deplosive").value = tone.de_plosive ?? 0.35;
  $("val-deplosive").textContent = `${Math.round((tone.de_plosive ?? 0.35) * 100)}%`;
  $("sl-dereverb").value = tone.de_reverb ?? 0.0;
  $("val-dereverb").textContent = `${Math.round((tone.de_reverb ?? 0.0) * 100)}%`;
  $("sl-comp").value = tone.compressor_amount;
  $("val-comp").textContent = `${Math.round(tone.compressor_amount * 100)}%`;
  $("sl-sat").value = tone.saturation ?? 0.08;
  $("val-sat").textContent = `${Math.round((tone.saturation ?? 0.08) * 100)}%`;
  $("sl-deharsh").value = tone.de_harsh ?? 0.20;
  $("val-deharsh").textContent = `${Math.round((tone.de_harsh ?? 0.20) * 100)}%`;
  $("sl-air").value = tone.air_amount ?? 0.15;
  $("val-air").textContent = `${Math.round((tone.air_amount ?? 0.15) * 100)}%`;

  $("sl-eq-low").value = tone.eq_low_db;
  $("val-eq-low").textContent = `${tone.eq_low_db > 0 ? "+" : ""}${tone.eq_low_db.toFixed(1)}`;
  $("sl-eq-lowmid").value = tone.eq_low_mid_db ?? -1.5;
  $("val-eq-lowmid").textContent = `${(tone.eq_low_mid_db ?? -1.5) > 0 ? "+" : ""}${(tone.eq_low_mid_db ?? -1.5).toFixed(1)}`;
  $("sl-eq-mid").value = tone.eq_mid_db;
  $("val-eq-mid").textContent = `${tone.eq_mid_db > 0 ? "+" : ""}${tone.eq_mid_db.toFixed(1)}`;
  $("sl-eq-pres").value = tone.eq_presence_db ?? 1.5;
  $("val-eq-pres").textContent = `${(tone.eq_presence_db ?? 1.5) > 0 ? "+" : ""}${(tone.eq_presence_db ?? 1.5).toFixed(1)}`;
  $("sl-eq-high").value = tone.eq_high_db;
  $("val-eq-high").textContent = `${tone.eq_high_db > 0 ? "+" : ""}${tone.eq_high_db.toFixed(1)}`;

  // Auto-Tune
  const btnAt = $("btn-autotune");
  btnAt.textContent = talk_mode ? "BYPASS (TALK)" : at.enabled ? "ON" : "OFF";
  btnAt.className = `pill ${at.enabled && !talk_mode ? "green" : "off"}`;
  $("plugin-select").value = at.plugin_path || "";
  $("sl-retune").value = at.retune_speed;
  $("val-retune").textContent = `${Math.round(at.retune_speed * 100)}%`;
  $("sl-humanize").value = at.humanize;
  $("val-humanize").textContent = `${Math.round(at.humanize * 100)}%`;

  // Space
  $("delay-ms-lbl").textContent = calcDelayMs(bpm, space.delay_division);
  document.querySelectorAll("#reverb-styles .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.style === space.reverb_style);
  });
  document.querySelectorAll("#delay-divs .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.div === space.delay_division);
  });
  $("sl-rev-wet").value = space.reverb_wet;
  $("val-rev-wet").textContent = `${Math.round(space.reverb_wet * 100)}%`;
  $("sl-rev-dec").value = space.reverb_decay;
  $("val-rev-dec").textContent = `${Math.round(space.reverb_decay * 100)}%`;
  $("sl-del-wet").value = space.delay_wet;
  $("val-del-wet").textContent = `${Math.round(space.delay_wet * 100)}%`;
  $("sl-del-fb").value = space.delay_feedback;
  $("val-del-fb").textContent = `${Math.round(space.delay_feedback * 100)}%`;

  // Track
  if (track) {
    $("yt-placeholder").classList.add("hidden");
    $("track-controls").classList.remove("hidden");
    $("track-title").textContent = track.title;
    $("track-channel").textContent = track.channel;
    $("tone-badge").textContent = `Auto-Tune khóa ${at.key} ${at.scale === "major" ? "Trưởng" : "Thứ"}`;
    $("tone-badge").classList.remove("hidden");
    if (document.activeElement !== $("bpm-input")) {
      $("bpm-input").value = bpm;
    }
    $("key-select").value = at.key;
    $("scale-select").value = at.scale;
    renderSourceBox(track);
    const videoKey = `${track.video_id}:${Boolean(track.video_ready)}`;
    if (lastVideoId !== videoKey) {
      lastVideoId = videoKey;
      loadLocalVideo(track.video_id, track.video_ready);
    }
  }
}

function renderSourceBox(track) {
  const box = $("source-box");
  if (track.beat_ready) {
    box.innerHTML = `
      <div class="row-inline">
        <button id="src-orig" class="btn sm ${track.source_mode === "original" ? "amber" : ""}" style="flex:1">Gốc</button>
        <button id="src-beat" class="btn sm ${track.source_mode === "beat" ? "green-soft" : ""}" style="flex:1">Beat</button>
      </div>`;
    $("src-orig").onclick = () => switchSource("original");
    $("src-beat").onclick = () => switchSource("beat");
  } else {
    box.innerHTML = `<button id="btn-separate" class="btn sm full">✨ Tách giọng</button>`;
    $("btn-separate").onclick = startSeparation;
  }
}

function loadLocalVideo(videoId, videoReady) {
  const video = $("karaoke-video");
  const fsBtn = $("btn-fullscreen");
  lastIsPlaying = null;
  lastResyncMs = 0;
  if (!videoReady) {
    video.classList.add("hidden");
    fsBtn.classList.add("hidden");
    video.removeAttribute("src");
    return;
  }
  video.muted = true;
  video.src = `/api/youtube/video/${encodeURIComponent(videoId)}`;
  video.load();
  video.classList.remove("hidden");
  fsBtn.classList.remove("hidden");
}

function setVu(elId, val, muted) {
  const pct = muted ? 0 : Math.min(100, Math.round((val || 0) * 100));
  if (domCache[elId] === pct) return;
  domCache[elId] = pct;
  const el = $(elId);
  el.style.height = `${pct}%`;
  el.style.background = pct > 85 ? "#e11d48" : pct > 65 ? "#f59e0b" : "#10b981";
}

function renderTelemetry() {
  const mixer = studioState?.config?.mixer;
  setVu("vu-vocal", telemetry.vocal_vu, mixer?.vocal_muted);
  setVu("vu-music", telemetry.music_vu, mixer?.music_muted);
  setVu("vu-master", telemetry.master_vu, mixer?.master_muted);

  const p = telemetry.pitch || {};
  setTextIfChanged($("pitch-in"), "pitchIn", p.bypassed ? "--" : (p.input_note || "--"));
  setTextIfChanged($("pitch-out"), "pitchOut", p.bypassed ? "--" : (p.target_note || "--"));
  setTextIfChanged(
    $("pitch-cents"),
    "pitchCents",
    p.bypassed || !p.detected_hz ? "0 c" : `${p.cents_error > 0 ? "+" : ""}${p.cents_error} c`
  );

  // Only mutate button DOM when state actually changes (prevents WKWebView/Safari click swallowing!)
  setTextIfChanged($("btn-play"), "playTxt", telemetry.is_playing ? "❚❚" : "▶");
  setTextIfChanged($("clock-cur"), "clockCur", fmtSec(telemetry.clock_sec));
  const dur = telemetry.duration_sec || studioState?.track?.duration_sec || 0;
  setTextIfChanged($("clock-dur"), "clockDur", fmtSec(dur));
  const seek = $("seek-slider");
  const maxDur = Math.max(1, dur);
  if (domCache.seekMax !== maxDur) {
    domCache.seekMax = maxDur;
    seek.max = maxDur;
  }
  if (document.activeElement !== seek) seek.value = telemetry.clock_sec;

  if (!recordBusy) {
    const recBtn = $("btn-record");
    isRecordingLocal = Boolean(telemetry.is_recording);
    if (isRecordingLocal) {
      setTextIfChanged(recBtn, "recTxt", `■ Dừng (${fmtSec(telemetry.record_sec)})`);
      setClassIfChanged(recBtn, "recCls", "btn recording");
    } else {
      setTextIfChanged(recBtn, "recTxt", "● Thu âm");
      setClassIfChanged(recBtn, "recCls", "btn");
    }
  }

  // Sync local clean HTML5 <video> to Python CoreAudio clock (zero spinner, zero overlays)
  const video = $("karaoke-video");
  if (video && video.src && studioState?.track?.video_ready) {
    try {
      video.muted = true;
      if (lastIsPlaying !== telemetry.is_playing) {
        lastIsPlaying = telemetry.is_playing;
        if (telemetry.is_playing) {
          if (Math.abs(video.currentTime - telemetry.clock_sec) > DRIFT_THRESHOLD_SEC) {
            video.currentTime = telemetry.clock_sec;
          }
          video.play().catch(() => {});
        } else {
          video.pause();
        }
      } else if (telemetry.is_playing && video.readyState >= 2) {
        if (video.paused) {
          video.play().catch(() => {});
        }
        const now = performance.now();
        if (
          now - lastResyncMs >= RESYNC_COOLDOWN_MS &&
          Math.abs(telemetry.clock_sec - video.currentTime) > DRIFT_THRESHOLD_SEC
        ) {
          video.currentTime = telemetry.clock_sec;
          lastResyncMs = now;
        }
      }
    } catch {}
  }
}

function connectSocket() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/studio`);
  ws.onopen = () => {
    $("conn-dot").className = "dot on";
    $("conn-label").textContent = "CoreAudio Online";
    refreshState();
  };
  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === "telemetry") {
        telemetry = msg.payload;
        renderTelemetry();
      }
    } catch {}
  };
  ws.onclose = () => {
    $("conn-dot").className = "dot off";
    $("conn-label").textContent = "Đang kết nối lại...";
    setTimeout(connectSocket, 1500);
  };
}

async function loadTrack(urlOrId) {
  $("yt-loading").classList.remove("hidden");
  $("yt-error").classList.add("hidden");
  $("sep-msg").classList.add("hidden");
  if (sepPollTimer) { clearInterval(sepPollTimer); sepPollTimer = null; }
  try {
    const res = await fetch("/api/youtube/load", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url_or_id: urlOrId }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Không tải được bài nhạc");
    studioState = data;
    $("yt-results").classList.add("hidden");
    renderState();
  } catch (e) {
    $("yt-error").textContent = e.message;
    $("yt-error").classList.remove("hidden");
  } finally {
    $("yt-loading").classList.add("hidden");
  }
}

async function switchSource(mode) {
  const res = await fetch("/api/youtube/source", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source_mode: mode }),
  });
  if (res.ok) {
    studioState = await res.json();
    renderState();
  }
}

async function startSeparation() {
  if (!studioState?.track) return;
  const vid = studioState.track.video_id;
  const msgEl = $("sep-msg");
  msgEl.textContent = "Đang khởi tạo tách giọng...";
  msgEl.classList.remove("hidden");
  const res = await fetch("/api/youtube/separate", { method: "POST" });
  const data = await res.json();
  msgEl.textContent = data.message || data.status;
  if (data.status === "processing") {
    sepPollTimer = setInterval(async () => {
      try {
        const st = await fetch(`/api/youtube/separate/status?video_id=${encodeURIComponent(vid)}`).then((r) => r.json());
        msgEl.textContent = st.message || st.status;
        if (st.status !== "processing") {
          clearInterval(sepPollTimer);
          sepPollTimer = null;
          if (st.status === "ready") refreshState();
        }
      } catch {
        clearInterval(sepPollTimer);
        sepPollTimer = null;
      }
    }, 2500);
  }
}

async function openDevicesModal() {
  const modal = $("modal-devices");
  modal.classList.remove("hidden");
  const d = await fetch("/api/devices").then((r) => r.json());
  const fill = (sel, list, cur, noneLabel) => {
    sel.innerHTML = `<option value="">${noneLabel}</option>`;
    for (const item of list || []) {
      const opt = document.createElement("option");
      opt.value = item.name;
      opt.textContent = item.name;
      sel.appendChild(opt);
    }
    sel.value = cur || "";
  };
  fill($("dev-input"), d.inputs, studioState?.routing?.input_device, "Mặc định hệ thống");
  fill($("dev-monitor"), d.outputs, studioState?.routing?.monitor_device, "Mặc định hệ thống");
  fill($("dev-stream"), d.outputs, studioState?.routing?.stream_device, "Tắt đầu ra riêng");
  $("dev-blocksize").value = String(studioState?.routing?.blocksize || 512);
  $("blackhole-hint").classList.toggle("hidden", !!d.blackhole_detected);
}

async function openRecordingsDrawer() {
  $("drawer-files").classList.remove("hidden");
  const list = $("recordings-list");
  const res = await fetch("/api/recordings");
  if (!res.ok) {
    list.textContent = "Không thể tải danh sách file thu.";
    return;
  }
  const { recordings } = await res.json();
  list.textContent = "";
  if (!recordings || recordings.length === 0) {
    const empty = document.createElement("p");
    empty.style.cssText = "color:#71717a;text-align:center;padding:30px 0;";
    empty.textContent = "Chưa có bản thu âm nào. Nhấn Thu âm (R) để bắt đầu.";
    list.appendChild(empty);
    return;
  }
  for (const r of recordings) {
    const div = document.createElement("div");
    div.className = "rec-item";

    const head = document.createElement("div");
    head.className = "rec-head";

    const fname = document.createElement("div");
    fname.className = "rec-name";
    fname.textContent = r.filename;
    if (r.filename.includes("_studio")) {
      const tag = document.createElement("span");
      tag.className = "badge green";
      tag.style.marginLeft = "6px";
      tag.textContent = "STUDIO 48kHz";
      fname.appendChild(tag);
    }
    const sub = document.createElement("div");
    sub.className = "rec-meta";
    sub.textContent = `${r.duration_sec}s · ${(r.size_bytes / 1024 / 1024).toFixed(2)} MB`;
    head.append(fname, sub);

    const audio = document.createElement("audio");
    audio.controls = true;
    const fileUrl = `/api/recordings/${encodeURIComponent(r.filename)}`;
    audio.src = fileUrl;

    const btns = document.createElement("div");
    btns.className = "rec-actions";
    if (r.filename.toLowerCase().endsWith(".wav")) {
      const masterBtn = document.createElement("button");
      masterBtn.className = "btn sm green-soft";
      masterBtn.textContent = "✨ Studio Master 48kHz";
      masterBtn.title = "DPDFNet2 48kHz HR + cắt hơi thở + Match EQ + chuẩn -16 LUFS";
      masterBtn.onclick = async () => {
        masterBtn.disabled = true;
        masterBtn.textContent = "Đang xử lý 48kHz...";
        try {
          const mr = await fetch(`${fileUrl}/enhance`, { method: "POST" });
          const md = await mr.json();
          if (!mr.ok) throw new Error(md.detail || "Không thể xử lý Studio Master");
          await openRecordingsDrawer();
          const toast = $("master-toast");
          toast.textContent =
            `✨ ${md.filename} (${md.neural_engine}) · ${md.before_lufs} → ${md.after_lufs} LUFS · cắt ${md.breaths_found} tiếng thở · Trước: ${md.before.summary} → Sau: ${md.after.summary}`;
          toast.classList.remove("hidden");
        } catch (e) {
          showBannerError(`Lỗi Studio Master: ${e.message}`);
          masterBtn.disabled = false;
          masterBtn.textContent = "✨ Studio Master 48kHz";
        }
      };
      btns.append(masterBtn);
    }
    const finderBtn = document.createElement("button");
    finderBtn.className = "btn sm amber-soft";
    finderBtn.textContent = "Mở Finder";
    finderBtn.onclick = () => fetch(`${fileUrl}/reveal`, { method: "POST" });
    const dl = document.createElement("a");
    dl.className = "btn sm";
    dl.href = fileUrl;
    dl.setAttribute("download", r.filename);
    dl.textContent = "Tải xuống";
    const del = document.createElement("button");
    del.className = "btn sm";
    del.textContent = "Xóa";
    del.onclick = async () => {
      const dr = await fetch(fileUrl, { method: "DELETE" });
      if (dr.ok) openRecordingsDrawer();
    };
    btns.append(finderBtn, dl, del);

    div.append(head, audio, btns);
    list.appendChild(div);
  }
}

function wireUI() {
  for (const k of KEYS) {
    const opt = document.createElement("option");
    opt.value = k;
    opt.textContent = k;
    $("key-select").appendChild(opt);
  }

  $("yt-form").onsubmit = async (e) => {
    e.preventDefault();
    const q = $("yt-input").value.trim();
    if (!q) return;
    if (/youtube\.com|youtu\.be/i.test(q)) {
      loadTrack(q);
      return;
    }
    $("yt-error").classList.add("hidden");
    $("yt-submit").disabled = true;
    try {
      const res = await fetch("/api/youtube/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q, limit: 8 }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Không tìm được bài hát");
      const box = $("yt-results");
      box.textContent = "";
      for (const item of data.results || []) {
        const b = document.createElement("button");
        b.className = "res-item";
        if (isSafeHttpUrl(item.thumbnail)) {
          const img = document.createElement("img");
          img.src = item.thumbnail;
          img.alt = "";
          b.appendChild(img);
        }
        const info = document.createElement("div");
        const titleEl = document.createElement("div");
        titleEl.className = "res-title";
        titleEl.textContent = item.title || "Untitled";
        const subEl = document.createElement("div");
        subEl.className = "res-sub";
        subEl.textContent = `${item.channel || ""} · ${fmtSec(item.duration_sec)}`;
        info.append(titleEl, subEl);
        b.appendChild(info);
        b.onclick = () => loadTrack(item.url);
        box.appendChild(b);
      }
      box.classList.remove("hidden");
    } catch (err) {
      $("yt-error").textContent = err.message;
      $("yt-error").classList.remove("hidden");
    } finally {
      $("yt-submit").disabled = false;
    }
  };

  $("btn-play").onclick = () => fetch(`/api/transport/${telemetry.is_playing ? "pause" : "play"}`, { method: "POST" });
  $("btn-fullscreen").onclick = () => {
    const v = $("karaoke-video");
    if (document.fullscreenElement) {
      document.exitFullscreen?.();
    } else if (v.requestFullscreen) {
      v.requestFullscreen();
    } else if (v.webkitEnterFullscreen) {
      v.webkitEnterFullscreen();
    }
  };
  $("seek-slider").onchange = (e) => {
    const sec = Number(e.target.value);
    lastResyncMs = performance.now();
    fetch("/api/transport/seek", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ seconds: sec }),
    });
    const v = $("karaoke-video");
    if (v && v.src) v.currentTime = sec;
  };

  $("bpm-input").oninput = (e) => {
    if (!studioState) return;
    const v = Number(e.target.value);
    if (e.target.value.trim() !== "" && Number.isFinite(v) && v >= 40 && v <= 240) {
      studioState.bpm_override = v;
      $("delay-ms-lbl").textContent = calcDelayMs(v, studioState.config.space.delay_division);
      sendPatch({ bpm: v });
    }
  };
  $("key-select").onchange = (e) => {
    if (!studioState) return;
    studioState.config.auto_tune.key = e.target.value;
    sendPatch({ auto_tune: { key: e.target.value } });
    renderState();
  };
  $("scale-select").onchange = (e) => {
    if (!studioState) return;
    studioState.config.auto_tune.scale = e.target.value;
    sendPatch({ auto_tune: { scale: e.target.value } });
    renderState();
  };

  // FX Rack Tabs
  document.querySelectorAll("#fx-tabs .fx-tab").forEach((tab) => {
    tab.onclick = () => {
      const target = tab.dataset.tab;
      document.querySelectorAll("#fx-tabs .fx-tab").forEach((t) => t.classList.toggle("active", t === tab));
      document.querySelectorAll(".fx-pane").forEach((p) => p.classList.toggle("hidden", p.dataset.pane !== target));
    };
  });

  // Topbar actions
  function setAbBypass(active) {
    if (!studioState) return;
    if (studioState.bypass_ab === active) return;
    studioState.bypass_ab = active;
    const btn = $("btn-ab-hold");
    btn.className = `btn ${active ? "ab-active" : ""}`;
    btn.textContent = active ? "B: ĐANG NGHE GỐC" : "B: Gốc";
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "patch", payload: { bypass_ab: active } }));
    } else {
      sendPatch({ bypass_ab: active });
    }
  }

  const abBtn = $("btn-ab-hold");
  abBtn.addEventListener("pointerdown", () => setAbBypass(true));
  abBtn.addEventListener("pointerup", () => setAbBypass(false));
  abBtn.addEventListener("pointerleave", () => setAbBypass(false));
  abBtn.addEventListener("pointercancel", () => setAbBypass(false));

  function renderVoiceHealth(analysis) {
    const box = $("voice-health-box");
    if (!analysis) { box.classList.add("hidden"); return; }
    box.classList.remove("hidden");
    $("voice-diag-text").textContent = `Chẩn đoán AI: ${analysis.summary}`;
    const pills = $("voice-health-pills");
    pills.textContent = "";
    const labels = [
      ["noise", "Ồn"],
      ["room", "Phòng"],
      ["evenness", "Đều"],
      ["loudness", "Âm lượng"],
      ["peaks", "Peak"],
    ];
    for (const [k, name] of labels) {
      const item = analysis.health?.[k];
      if (!item) continue;
      const span = document.createElement("span");
      const cls = item.score >= 80 ? "good" : item.score >= 55 ? "warn" : "bad";
      span.className = `h-pill ${cls}`;
      span.textContent = `${name}: ${item.label}`;
      pills.appendChild(span);
    }
  }

  $("btn-auto-enhance").onclick = async () => {
    const btn = $("btn-auto-enhance");
    btn.disabled = true;
    btn.textContent = "Đang quét giọng...";
    try {
      const res = await fetch("/api/voice/auto-enhance", { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Không thể phân tích giọng");
      renderVoiceHealth(data.analysis);
      if (data.state) {
        studioState = data.state;
        renderState();
      }
      if (!data.applied) {
        showBannerError("Hãy nói bình thường vào micro 3–4 giây rồi bấm ✨ Auto-Enhance lại.");
      }
    } catch (e) {
      showBannerError(`Lỗi Auto-Enhance: ${e.message}`);
    } finally {
      btn.disabled = false;
      btn.textContent = "✨ Auto-Enhance";
    }
  };

  $("btn-talk").onclick = () => {
    if (!studioState) return;
    studioState.talk_mode = !studioState.talk_mode;
    sendPatch({ talk_mode: studioState.talk_mode });
    renderState();
  };
  $("btn-mon-mic").onclick = () => {
    if (!studioState) return;
    const next = !studioState.config.mixer.mute_mic_in_monitor;
    studioState.config.mixer.mute_mic_in_monitor = next;
    sendPatch({ mixer: { mute_mic_in_monitor: next } });
    renderState();
  };
  $("btn-rec-src").onclick = () => {
    if (!studioState) return;
    const next = studioState.config.mixer.record_source === "vocal_only" ? "master_mix" : "vocal_only";
    studioState.config.mixer.record_source = next;
    sendPatch({ mixer: { record_source: next } });
    renderState();
  };
  $("btn-record").onclick = async () => {
    if (recordBusy) return;
    recordBusy = true;
    const recBtn = $("btn-record");
    try {
      if (isRecordingLocal || telemetry.is_recording) {
        setTextIfChanged(recBtn, "recTxt", "Đang lưu...");
        const res = await fetch("/api/record/stop", { method: "POST" });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Không thể dừng thu âm");
        }
        isRecordingLocal = false;
        telemetry.is_recording = false;
        setTextIfChanged(recBtn, "recTxt", "● Thu âm");
        setClassIfChanged(recBtn, "recCls", "btn");
        await openRecordingsDrawer();
      } else {
        const res = await fetch("/api/record/start", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ export_mp3: false }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || "Không thể bắt đầu thu âm");
        }
        isRecordingLocal = true;
        telemetry.is_recording = true;
        setTextIfChanged(recBtn, "recTxt", "■ Dừng (0:00)");
        setClassIfChanged(recBtn, "recCls", "btn recording");
      }
    } catch (e) {
      showBannerError(`Lỗi thu âm: ${e.message}`);
    } finally {
      recordBusy = false;
    }
  };
  $("btn-files").onclick = openRecordingsDrawer;
  $("close-files").onclick = () => $("drawer-files").classList.add("hidden");
  $("drawer-files").onclick = (e) => { if (e.target === $("drawer-files")) $("drawer-files").classList.add("hidden"); };
  $("btn-devices").onclick = openDevicesModal;
  $("close-devices").onclick = () => $("modal-devices").classList.add("hidden");
  $("modal-devices").onclick = (e) => { if (e.target === $("modal-devices")) $("modal-devices").classList.add("hidden"); };
  $("rescan-plugins").onclick = loadPlugins;
  $("save-devices").onclick = async () => {
    const res = await fetch("/api/routing", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        input_device: $("dev-input").value || null,
        monitor_device: $("dev-monitor").value || null,
        stream_device: $("dev-stream").value || null,
        blocksize: Number($("dev-blocksize").value) || 512,
      }),
    });
    if (!res.ok) {
      showBannerError("Không thể áp dụng thiết bị âm thanh.");
      return;
    }
    $("modal-devices").classList.add("hidden");
    refreshState();
  };

  // Mixer faders & buttons
  const bindSlider = (id, cb) => {
    $(id).oninput = (e) => {
      if (!studioState) return;
      cb(Number(e.target.value));
    };
  };
  bindSlider("fader-vocal", (v) => { studioState.config.mixer.vocal_volume = v; $("val-vocal").textContent = `${Math.round(v * 100)}%`; sendPatch({ mixer: { vocal_volume: v } }); });
  bindSlider("fader-music", (v) => { studioState.config.mixer.music_volume = v; $("val-music").textContent = `${Math.round(v * 100)}%`; sendPatch({ mixer: { music_volume: v } }); });
  bindSlider("fader-master", (v) => { studioState.config.mixer.master_volume = v; $("val-master").textContent = `${Math.round(v * 100)}%`; sendPatch({ mixer: { master_volume: v } }); });

  $("mute-vocal").onclick = () => { if (!studioState) return; const m = !studioState.config.mixer.vocal_muted; studioState.config.mixer.vocal_muted = m; sendPatch({ mixer: { vocal_muted: m } }); renderState(); };
  $("mute-music").onclick = () => { if (!studioState) return; const m = !studioState.config.mixer.music_muted; studioState.config.mixer.music_muted = m; sendPatch({ mixer: { music_muted: m } }); renderState(); };
  $("mute-master").onclick = () => { if (!studioState) return; const m = !studioState.config.mixer.master_muted; studioState.config.mixer.master_muted = m; sendPatch({ mixer: { master_muted: m } }); renderState(); };
  $("solo-vocal").onclick = () => { if (!studioState) return; const s = studioState.config.mixer.solo_channel === "vocal" ? "none" : "vocal"; studioState.config.mixer.solo_channel = s; sendPatch({ mixer: { solo_channel: s } }); renderState(); };
  $("solo-music").onclick = () => { if (!studioState) return; const s = studioState.config.mixer.solo_channel === "music" ? "none" : "music"; studioState.config.mixer.solo_channel = s; sendPatch({ mixer: { solo_channel: s } }); renderState(); };

  // Voice isolation & Studio Voice sliders
  $("btn-voice-only").onclick = () => {
    if (!studioState) return;
    const next = !(studioState.config.tone.voice_only_filter !== false);
    studioState.config.tone.voice_only_filter = next;
    sendPatch({ tone: { voice_only_filter: next } });
    renderState();
  };
  $("btn-dehum").onclick = () => {
    if (!studioState) return;
    const next = !(studioState.config.tone.de_hum !== false);
    studioState.config.tone.de_hum = next;
    sendPatch({ tone: { de_hum: next } });
    renderState();
  };
  document.querySelectorAll("#voice-styles .seg-btn").forEach((b) => {
    b.onclick = () => {
      if (!studioState) return;
      studioState.config.tone.voice_style = b.dataset.vstyle;
      sendPatch({ tone: { voice_style: b.dataset.vstyle } });
      renderState();
    };
  });
  bindSlider("sl-gain", (v) => { studioState.config.tone.input_gain_db = v; $("val-gain").textContent = `${v > 0 ? "+" : ""}${v.toFixed(1)} dB`; sendPatch({ tone: { input_gain_db: v } }); });
  bindSlider("sl-denoise", (v) => { studioState.config.tone.noise_reduction = v; $("val-denoise").textContent = `${Math.round(v * 100)}%`; sendPatch({ tone: { noise_reduction: v } }); });
  bindSlider("sl-gate", (v) => { studioState.config.tone.gate_threshold_db = v; $("val-gate").textContent = `${Math.round(v)} dB`; sendPatch({ tone: { gate_threshold_db: v } }); });
  bindSlider("sl-leveler", (v) => { studioState.config.tone.auto_leveler = v; $("val-leveler").textContent = `${Math.round(v * 100)}%`; sendPatch({ tone: { auto_leveler: v } }); });
  bindSlider("sl-deplosive", (v) => { studioState.config.tone.de_plosive = v; $("val-deplosive").textContent = `${Math.round(v * 100)}%`; sendPatch({ tone: { de_plosive: v } }); });
  bindSlider("sl-dereverb", (v) => { studioState.config.tone.de_reverb = v; $("val-dereverb").textContent = `${Math.round(v * 100)}%`; sendPatch({ tone: { de_reverb: v } }); });
  bindSlider("sl-comp", (v) => { studioState.config.tone.compressor_amount = v; $("val-comp").textContent = `${Math.round(v * 100)}%`; sendPatch({ tone: { compressor_amount: v } }); });
  bindSlider("sl-sat", (v) => { studioState.config.tone.saturation = v; $("val-sat").textContent = `${Math.round(v * 100)}%`; sendPatch({ tone: { saturation: v } }); });
  bindSlider("sl-deharsh", (v) => { studioState.config.tone.de_harsh = v; $("val-deharsh").textContent = `${Math.round(v * 100)}%`; sendPatch({ tone: { de_harsh: v } }); });
  bindSlider("sl-air", (v) => { studioState.config.tone.air_amount = v; $("val-air").textContent = `${Math.round(v * 100)}%`; sendPatch({ tone: { air_amount: v } }); });
  bindSlider("sl-eq-low", (v) => { studioState.config.tone.eq_low_db = v; $("val-eq-low").textContent = `${v > 0 ? "+" : ""}${v.toFixed(1)}`; sendPatch({ tone: { eq_low_db: v } }); });
  bindSlider("sl-eq-lowmid", (v) => { studioState.config.tone.eq_low_mid_db = v; $("val-eq-lowmid").textContent = `${v > 0 ? "+" : ""}${v.toFixed(1)}`; sendPatch({ tone: { eq_low_mid_db: v } }); });
  bindSlider("sl-eq-mid", (v) => { studioState.config.tone.eq_mid_db = v; $("val-eq-mid").textContent = `${v > 0 ? "+" : ""}${v.toFixed(1)}`; sendPatch({ tone: { eq_mid_db: v } }); });
  bindSlider("sl-eq-pres", (v) => { studioState.config.tone.eq_presence_db = v; $("val-eq-pres").textContent = `${v > 0 ? "+" : ""}${v.toFixed(1)}`; sendPatch({ tone: { eq_presence_db: v } }); });
  bindSlider("sl-eq-high", (v) => { studioState.config.tone.eq_high_db = v; $("val-eq-high").textContent = `${v > 0 ? "+" : ""}${v.toFixed(1)}`; sendPatch({ tone: { eq_high_db: v } }); });

  // Auto-Tune
  $("btn-autotune").onclick = () => {
    if (!studioState) return;
    const next = !studioState.config.auto_tune.enabled;
    studioState.config.auto_tune.enabled = next;
    sendPatch({ auto_tune: { enabled: next } });
    renderState();
  };
  $("plugin-select").onchange = async (e) => {
    if (!studioState) return;
    const r = await fetch("/api/plugin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plugin_path: e.target.value || null }),
    });
    if (r.ok) {
      studioState = await r.json();
      renderState();
    } else {
      renderState();
    }
  };
  bindSlider("sl-retune", (v) => { studioState.config.auto_tune.retune_speed = v; $("val-retune").textContent = `${Math.round(v * 100)}%`; sendPatch({ auto_tune: { retune_speed: v } }); });
  bindSlider("sl-humanize", (v) => { studioState.config.auto_tune.humanize = v; $("val-humanize").textContent = `${Math.round(v * 100)}%`; sendPatch({ auto_tune: { humanize: v } }); });

  // Space
  document.querySelectorAll("#reverb-styles .seg-btn").forEach((b) => {
    b.onclick = () => { if (!studioState) return; studioState.config.space.reverb_style = b.dataset.style; sendPatch({ space: { reverb_style: b.dataset.style } }); renderState(); };
  });
  document.querySelectorAll("#delay-divs .seg-btn").forEach((b) => {
    b.onclick = () => { if (!studioState) return; studioState.config.space.delay_division = b.dataset.div; sendPatch({ space: { delay_division: b.dataset.div } }); renderState(); };
  });
  bindSlider("sl-rev-wet", (v) => { studioState.config.space.reverb_wet = v; $("val-rev-wet").textContent = `${Math.round(v * 100)}%`; sendPatch({ space: { reverb_wet: v } }); });
  bindSlider("sl-rev-dec", (v) => { studioState.config.space.reverb_decay = v; $("val-rev-dec").textContent = `${Math.round(v * 100)}%`; sendPatch({ space: { reverb_decay: v } }); });
  bindSlider("sl-del-wet", (v) => { studioState.config.space.delay_wet = v; $("val-del-wet").textContent = `${Math.round(v * 100)}%`; sendPatch({ space: { delay_wet: v } }); });
  bindSlider("sl-del-fb", (v) => { studioState.config.space.delay_feedback = v; $("val-del-fb").textContent = `${Math.round(v * 100)}%`; sendPatch({ space: { delay_feedback: v } }); });

  // Keyboard shortcuts
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      $("modal-devices").classList.add("hidden");
      $("drawer-files").classList.add("hidden");
      return;
    }
    if (e.repeat) return;
    if (!$("modal-devices").classList.contains("hidden") || !$("drawer-files").classList.contains("hidden")) return;
    const tag = e.target?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (e.code === "Space") { e.preventDefault(); $("btn-play").click(); }
    else if (e.key.toLowerCase() === "t") { e.preventDefault(); $("btn-talk").click(); }
    else if (e.key.toLowerCase() === "r") { e.preventDefault(); $("btn-record").click(); }
    else if (e.key.toLowerCase() === "b") { e.preventDefault(); setAbBypass(true); }
  });
  window.addEventListener("keyup", (e) => {
    if (e.key.toLowerCase() === "b") { setAbBypass(false); }
  });
}

wireUI();
loadModes().then(refreshState).then(loadPlugins);
connectSocket();
