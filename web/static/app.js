"use strict";

const MOOD_COLORS = {
  peaceful: "#8ee6a8", calm: "#7dd8c7", happy: "#f6d365", warm: "#f0b26b",
  emotional: "#c0a3e8", sad: "#93a7d8", suspense: "#e8927a", tense: "#ef7a63",
  dark: "#a795c2", action: "#ff8a66", energetic: "#ffb35c", epic: "#ef87bd",
  triumphant: "#f2d060", celebration: "#ff9ed1", dreamy: "#a8c8f0",
  mysterious: "#b7a3e3", fantasy: "#7fd6cf",
};

const STAGE_LABELS = {
  queued: "Queued",
  starting: "Starting",
  perception: "Analyzing video frames",
  timeline: "Building the event timeline",
  planning: "Planning the music",
  generation: "Generating music + refinement",
  assembly: "Assembling the soundtrack",
  saving: "Saving the run",
  done: "Done",
  error: "Error",
};

const CRITERIA = [
  ["naturalness", "Naturalness of the music"],
  ["emotion", "Emotional appropriateness"],
  ["sync", "Synchronization with the video"],
];

const $ = (id) => document.getElementById(id);

const elements = {
  form: $("run-form"),
  video: $("video-input"),
  demo: $("demo-input"),
  scenario: $("scenario-input"),
  presets: $("scenario-presets"),
  interval: $("opt-interval"),
  refinements: $("opt-refinements"),
  seed: $("opt-seed"),
  backend: $("opt-backend"),
  runBtn: $("run-btn"),
  status: $("status"),
  results: $("results"),
  scores: $("score-cards"),
  videoPlayer: $("video-player"),
  audio: $("audio-player"),
  waveform: $("waveform"),
  links: $("download-links"),
  shareBtn: $("share-btn"),
  figure: $("figure-img"),
  coverImg: $("cover-img"),
  timeline: $("plan-timeline"),
  table: $("plan-table"),
  pianoRoll: $("piano-roll"),
  variationsBtn: $("variations-btn"),
  variationGrid: $("variation-grid"),
  variationAudio: $("variation-audio"),
  moodGrid: $("mood-grid"),
  moodAudio: $("mood-audio"),
  planEditor: $("plan-editor"),
  regenerateBtn: $("regenerate-btn"),
  regenerateStatus: $("regenerate-status"),
  compareBtn: $("compare-btn"),
  comparison: $("comparison"),
  events: $("event-list"),
  refinementsList: $("refinement-list"),
  historyBody: $("history-body"),
  historyEmpty: $("history-empty"),
  historyCount: $("history-count"),
  historySearch: $("history-search"),
  historySort: $("history-sort"),
  historyChart: $("history-chart"),
  cmpSelectA: $("cmp-select-a"),
  cmpSelectB: $("cmp-select-b"),
  cmpBtn: $("cmp-btn"),
  cmpOutput: $("cmp-output"),
  reseedBtn: $("reseed-btn"),
  saveDefaults: $("save-defaults"),
  defaultsStatus: $("defaults-status"),
  chatLog: $("chat-log"),
  chatForm: $("chat-form"),
  chatInput: $("chat-input"),
  chatSuggestions: $("chat-suggestions"),
  chatSpeak: $("chat-speak"),
  assistantToggle: $("assistant-toggle"),
  assistantPopup: $("assistant-popup"),
  assistantClose: $("assistant-close"),
  accentSelect: $("accent-select"),
  statsCards: $("stats-cards"),
  abSelectA: $("ab-select-a"),
  abSelectB: $("ab-select-b"),
  abAudioA: $("ab-audio-a"),
  abAudioB: $("ab-audio-b"),
  abCriteria: $("ab-criteria"),
  abSubmit: $("ab-submit"),
  abStatus: $("ab-status"),
  batchScenarios: $("batch-scenarios"),
  batchBtn: $("batch-btn"),
  batchStatus: $("batch-status"),
};

let currentJob = null;
let historyRuns = [];
let lastTimeline = [];
let karaokeEventNodes = [];
let karaokePlanRows = [];

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function debounce(fn, wait) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

function showStatus(text, isError) {
  elements.status.textContent = text;
  elements.status.classList.remove("hidden");
  elements.status.classList.toggle("error", Boolean(isError));
}

function hideStatus() {
  elements.status.classList.add("hidden");
}

function setBusy(busy) {
  elements.runBtn.disabled = busy;
  elements.runBtn.textContent = busy ? "Generating..." : "Generate soundtrack";
}

function readAsDataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("Could not read the video file"));
    reader.readAsDataURL(file);
  });
}

async function collectVideo() {
  if (elements.demo.checked) return { demo: true, video: null };
  const file = elements.video.files[0];
  if (!file) throw new Error("Choose a video file, or tick 'Use the synthetic demo clip'.");
  return { demo: false, video: await readAsDataURL(file) };
}

function collectOptions() {
  const number = (input) => {
    const value = input.value.trim();
    return value === "" ? null : Number(value);
  };
  return {
    sample_interval_s: number(elements.interval),
    max_refinements: number(elements.refinements),
    seed: number(elements.seed),
    generator_backend: elements.backend.value || null,
  };
}

/* ---------------------------------------------------------------- results */

function renderScores(scores) {
  const container = elements.scores;
  container.replaceChildren();
  const cards = [
    ["Semantic", scores.semantic, "CLAP / descriptor agreement", "var(--tone-semantic)"],
    ["Emotion", scores.emotion, "Valence-arousal concordance", "var(--tone-emotion)"],
    ["Temporal", scores.temporal, "Scene transitions matched", "var(--tone-temporal)"],
    ["Total fitness", scores.total, "Composite S_total", "var(--tone-total)"],
  ];
  for (const [label, value, hint, tone] of cards) {
    const card = el("div", "score-card");
    card.style.setProperty("--tone", tone);
    card.append(el("div", "value", Number(value).toFixed(3)));
    card.append(el("div", "label", label));
    card.append(el("div", "hint", hint + "  |  artifact " + Number(scores.artifact).toFixed(3)));
    const bar = el("div", "bar");
    const fill = el("div", "fill");
    fill.style.width = Math.max(0, Math.min(100, Number(value) * 100)) + "%";
    bar.append(fill);
    card.append(bar);
    container.append(card);
  }
}

function planDuration(plan) {
  return Math.max(
    0.001,
    plan.metadata && plan.metadata.duration_s
      ? plan.metadata.duration_s
      : plan.segments[plan.segments.length - 1].end_s
  );
}

function startBoundaryDrag(event, index) {
  event.preventDefault();
  const plan = JSON.parse(elements.planEditor.value);
  const duration = planDuration(plan);
  const rect = elements.timeline.getBoundingClientRect();
  const segment = plan.segments[index];
  const next = plan.segments[index + 1];
  const minT = segment.start_s + 0.5;
  const maxT = next.end_s - 0.5;
  const handle = event.currentTarget;
  const bars = elements.timeline.querySelectorAll(".seg");
  handle.setPointerCapture(event.pointerId);

  const move = (moveEvent) => {
    const ratio = Math.min(1, Math.max(0, (moveEvent.clientX - rect.left) / rect.width));
    const t = Math.min(maxT, Math.max(minT, ratio * duration));
    segment.end_s = t;
    next.start_s = t;
    bars[index].style.width = Math.max(4, ((t - segment.start_s) / duration) * 100) + "%";
    bars[index + 1].style.left = (t / duration) * 100 + "%";
    bars[index + 1].style.width = Math.max(4, ((next.end_s - t) / duration) * 100) + "%";
    handle.style.left = (t / duration) * 100 + "%";
  };
  const up = (upEvent) => {
    handle.releasePointerCapture(upEvent.pointerId);
    handle.removeEventListener("pointermove", move);
    handle.removeEventListener("pointerup", up);
    elements.planEditor.value = JSON.stringify(plan, null, 2);
    renderTimeline(plan);
    renderPlanTable(plan);
    drawPianoRoll(plan);
  };
  handle.addEventListener("pointermove", move);
  handle.addEventListener("pointerup", up);
}

function renderTimeline(plan) {
  const duration = planDuration(plan);
  elements.timeline.replaceChildren();
  for (let i = 0; i < plan.segments.length; i++) {
    const segment = plan.segments[i];
    const bar = el("div", "seg");
    const span = segment.end_s - segment.start_s;
    bar.style.left = (segment.start_s / duration) * 100 + "%";
    bar.style.width = Math.max(4, (span / duration) * 100) + "%";
    bar.style.background = MOOD_COLORS[segment.mood] || "#8899aa";
    bar.textContent = segment.mood + " - " + Math.round(segment.tempo_bpm) + " bpm";
    bar.title =
      "mood: " + segment.mood +
      "\nintensity: " + Number(segment.intensity).toFixed(2) +
      "\ntempo: " + Number(segment.tempo_bpm).toFixed(1) + " bpm" +
      "\ninstruments: " + segment.instruments.join(", ") +
      "\n(click to listen from here)";
    bar.addEventListener("click", () => seekTo(segment.start_s));
    elements.timeline.append(bar);

    if (i < plan.segments.length - 1) {
      const handle = el("div", "seg-handle");
      handle.title = "Drag to move this boundary";
      handle.style.left = (segment.end_s / duration) * 100 + "%";
      handle.addEventListener("pointerdown", (event) => startBoundaryDrag(event, i));
      elements.timeline.append(handle);
    }
  }
  const tickStep = duration > 90 ? 30 : duration > 45 ? 15 : duration > 24 ? 6 : 3;
  for (let t = 0; t <= duration; t += tickStep) {
    const tick = el("span", "tick", t + "s");
    tick.style.left = (t / duration) * 100 + "%";
    elements.timeline.append(tick);
  }
}

function renderPlanTable(plan) {
  const table = elements.table;
  table.replaceChildren();
  const head = el("thead");
  const headRow = el("tr");
  for (const title of ["#", "Time", "Mood", "Intensity", "Tempo", "Instruments"]) {
    headRow.append(el("th", null, title));
  }
  head.append(headRow);
  table.append(head);

  const body = el("tbody");
  karaokePlanRows = [];
  for (const segment of plan.segments) {
    const row = el("tr");
    row.style.cursor = "pointer";
    row.title = "Click to listen from this segment";
    row.addEventListener("click", () => seekTo(segment.start_s));
    karaokePlanRows.push({ node: row, start: segment.start_s, end: segment.end_s });
    row.append(el("td", null, segment.index));
    row.append(el("td", null, segment.start_s.toFixed(1) + " - " + segment.end_s.toFixed(1) + " s"));
    const moodCell = el("td", null, segment.mood);
    moodCell.style.color = MOOD_COLORS[segment.mood] || "inherit";
    row.append(moodCell);
    row.append(el("td", null, Number(segment.intensity).toFixed(2)));
    row.append(el("td", null, Math.round(segment.tempo_bpm) + " bpm"));
    row.append(el("td", null, segment.instruments.join(", ")));
    body.append(row);
  }
  table.append(body);
}

function renderEvents(timeline) {
  elements.events.replaceChildren();
  karaokeEventNodes = [];
  for (const event of timeline) {
    const item = el("li");
    item.append(el("span", "time", event.start_s.toFixed(1) + "-" + event.end_s.toFixed(1) + "s"));
    item.append(document.createTextNode(event.caption));
    elements.events.append(item);
    karaokeEventNodes.push(item);
  }
}

function renderRefinements(history) {
  elements.refinementsList.replaceChildren();
  for (const record of history) {
    const block = el("div", "iter");
    const head = el("div", "head");
    head.append(el("strong", null, "Iteration " + record.iteration));
    head.append(el("span", "badge", record.target === "-" ? "initial" : record.target));
    head.append(el("span", "badge", "total " + Number(record.score.total).toFixed(3)));
    block.append(head);
    if (record.tags.length) {
      const list = el("ul");
      for (const tag of record.tags.slice(0, 6)) list.append(el("li", null, tag));
      if (record.tags.length > 6) list.append(el("li", null, "+ " + (record.tags.length - 6) + " more"));
      block.append(list);
    } else {
      block.append(el("div", "hint", "no repairs needed"));
    }
    elements.refinementsList.append(block);
  }
}

function renderLinks(media) {
  elements.links.replaceChildren();
  const items = [
    ["Download soundtrack (WAV)", media.audio],
    ["Download music plan (JSON)", media.plan],
    ["Open report figure", media.figure],
  ];
  if (currentJob) {
    items.push(["Captions (SRT)", "/api/runs/" + currentJob + "/captions.srt"]);
    items.push(["MIDI export", "/api/runs/" + currentJob + "/soundtrack.mid"]);
    items.push(["Stems (ZIP)", "/api/runs/" + currentJob + "/stems.zip"]);
    items.push(["Album cover (PNG)", "/api/runs/" + currentJob + "/cover.png"]);
    items.push(["PDF report", "/api/runs/" + currentJob + "/report.pdf"]);
  }
  for (const [label, href] of items) {
    if (!href) continue;
    const anchor = el("a", null, label);
    anchor.href = href;
    anchor.target = "_blank";
    elements.links.append(anchor);
  }
}

/* ------------------------------------------------------------- theming */

const THEME_KEY = "music-streamer-theme";
const ACCENT_KEY = "music-streamer-accent";

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function applyAccent(accent) {
  document.documentElement.dataset.accent = accent;
  try {
    localStorage.setItem(ACCENT_KEY, accent);
  } catch (error) {
    /* storage may be unavailable */
  }
  if (elements.accentSelect) elements.accentSelect.value = accent;
  paintWaveform();
  if (historyRuns.length) drawTrendChart(historyRuns);
}

function initAccent() {
  let stored = null;
  try {
    stored = localStorage.getItem(ACCENT_KEY);
  } catch (error) {
    stored = null;
  }
  applyAccent(stored || "blue");
  elements.accentSelect.addEventListener("change", () => applyAccent(elements.accentSelect.value));
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch (error) {
    /* storage may be unavailable - theme still applies for this session */
  }
  const button = $("theme-toggle");
  if (button) button.textContent = theme === "dark" ? "Light mode" : "Dark mode";
}

function initTheme() {
  let stored = null;
  try {
    stored = localStorage.getItem(THEME_KEY);
  } catch (error) {
    stored = null;
  }
  applyTheme(stored === "light" ? "light" : "dark");
  $("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(next);
    paintWaveform();
  });
}

/* ------------------------------------------------------------- waveform */

let waveformCache = null;

function paintWaveform() {
  if (!waveformCache) return;
  const canvas = elements.waveform;
  const context = canvas.getContext("2d");
  const ratio = window.devicePixelRatio || 1;
  const { width, height, peaks } = waveformCache;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);
  context.fillStyle = cssVar("--accent") || "#5eead4";
  for (let x = 0; x < peaks.length; x++) {
    const [min, max] = peaks[x];
    const top = (1 + min) * (height / 2);
    const bottom = (1 + max) * (height / 2);
    context.fillRect(x, top, 1, Math.max(1, bottom - top));
  }
}

async function drawWaveform(url) {
  const canvas = elements.waveform;
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth || 600;
  const height = 72;
  try {
    const response = await fetch(url);
    const buffer = await response.arrayBuffer();
    const audioContext = new (window.AudioContext || window.webkitAudioContext)();
    const decoded = await audioContext.decodeAudioData(buffer);
    audioContext.close();
    const channel = decoded.getChannelData(0);
    const step = Math.max(1, Math.floor(channel.length / width));
    const peaks = [];
    for (let x = 0; x < width; x++) {
      let min = 1;
      let max = -1;
      const start = x * step;
      for (let i = start; i < start + step && i < channel.length; i++) {
        const value = channel[i];
        if (value < min) min = value;
        if (value > max) max = value;
      }
      peaks.push([min, max]);
    }
    waveformCache = { width, height, peaks };
    paintWaveform();
  } catch (error) {
    waveformCache = null;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    const context = canvas.getContext("2d");
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.fillStyle = cssVar("--muted") || "#94a3b8";
    context.font = "12px sans-serif";
    context.fillText("waveform unavailable", 10, height / 2);
  }
}

function renderResponse(data) {
  const result = data.result;
  currentJob = data.job;
  renderScores(result.scores);
  if (data.media.video) {
    elements.videoPlayer.src = data.media.video;
    elements.videoPlayer.classList.remove("hidden");
  } else {
    elements.videoPlayer.classList.add("hidden");
    elements.videoPlayer.removeAttribute("src");
  }
  elements.audio.src = data.media.audio;
  drawWaveform(data.media.audio);
  elements.figure.src = data.media.figure;
  renderLinks(data.media);
  renderTimeline(result.plan);
  renderPlanTable(result.plan);
  drawPianoRoll(result.plan);
  elements.planEditor.value = JSON.stringify(result.plan, null, 2);
  lastTimeline = result.timeline || [];
  renderEvents(result.timeline || []);
  renderRefinements(result.refinement_history || []);
  elements.coverImg.src = "/api/runs/" + data.job + "/cover.png";
  elements.comparison.replaceChildren();
  elements.variationGrid.replaceChildren();
  elements.variationAudio.classList.add("hidden");
  elements.variationAudio.removeAttribute("src");
  elements.regenerateStatus.textContent = "";
  elements.results.classList.remove("hidden");
  elements.results.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ------------------------------------------------------------ async runs */

async function startRun(payload) {
  const response = await fetch("/api/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Could not start the run");
  return data.job;
}

async function pollRun(jobId) {
  for (;;) {
    const response = await fetch("/api/jobs/" + jobId);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Job not found");
    showStatus("Stage: " + (STAGE_LABELS[data.stage] || data.stage), false);
    if (data.status === "done") return data.result;
    if (data.status === "error") throw new Error(data.error || "Run failed");
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
}

/* ------------------------------------------------------------- comparison */

function renderComparison(rows) {
  const best = Math.max(...rows.map((row) => row.scores.total));
  const table = document.createElement("table");
  const head = document.createElement("thead");
  const headRow = document.createElement("tr");
  for (const title of ["Method", "Semantic", "Emotion", "Temporal", "Total", "Runtime"]) {
    headRow.append(el("th", null, title));
  }
  head.append(headRow);
  table.append(head);
  const body = document.createElement("tbody");
  for (const row of rows) {
    const tr = document.createElement("tr");
    const method = el("td", "method", row.method);
    if (row.scores.total === best) method.classList.add("best");
    tr.append(method);
    tr.append(el("td", null, row.scores.semantic.toFixed(3)));
    tr.append(el("td", null, row.scores.emotion.toFixed(3)));
    tr.append(el("td", null, row.scores.temporal.toFixed(3)));
    const total = el("td", null, row.scores.total.toFixed(3));
    total.style.fontWeight = "700";
    tr.append(total);
    tr.append(el("td", null, row.runtime_s.toFixed(2) + " s"));
    body.append(tr);
  }
  table.append(body);
  elements.comparison.replaceChildren(table);
}

async function compareBaselines() {
  if (!currentJob) return;
  elements.compareBtn.disabled = true;
  elements.compareBtn.textContent = "Comparing...";
  try {
    const response = await fetch("/api/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job: currentJob }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "comparison failed");
    renderComparison(data.rows);
  } catch (error) {
    elements.comparison.textContent = "Error: " + error.message;
  } finally {
    elements.compareBtn.disabled = false;
    elements.compareBtn.textContent = "Compare with baselines";
  }
}

/* ------------------------------------------------------------------ history */

async function loadHistory() {
  try {
    const params = new URLSearchParams();
    const search = elements.historySearch.value.trim();
    if (search) params.set("q", search);
    if (elements.historySort.value) params.set("sort", elements.historySort.value);
    const response = await fetch("/api/runs?" + params.toString());
    const data = await response.json();
    historyRuns = data.runs || [];
    elements.historyBody.replaceChildren();
    elements.historyEmpty.classList.toggle("hidden", historyRuns.length > 0);
    elements.historyCount.textContent = historyRuns.length ? "(" + historyRuns.length + ")" : "";
    for (const run of historyRuns) {
      const row = document.createElement("tr");
      const starCell = document.createElement("td");
      const star = el("button", "star" + (run.favorite ? " filled" : ""), run.favorite ? "\u2605" : "\u2606");
      star.title = run.favorite ? "Remove from favorites" : "Mark as favorite";
      star.addEventListener("click", () => toggleFavorite(run.id, !run.favorite));
      starCell.append(star);
      row.append(starCell);
      row.append(el("td", null, new Date(run.created_at).toLocaleString()));
      row.append(el("td", null, run.scenario));
      row.append(el("td", null, Number(run.total).toFixed(3)));
      const actions = el("td");
      const view = el("button", "mini", "View");
      view.addEventListener("click", () => openRun(run.id));
      const remove = el("button", "mini danger", "Delete");
      remove.addEventListener("click", () => deleteRun(run.id));
      actions.append(view, remove);
      row.append(actions);
      elements.historyBody.append(row);
    }
    populateRunSelects();
    drawTrendChart(historyRuns);
  } catch (error) {
    elements.historyEmpty.textContent = "Could not load history: " + error.message;
  }
}

async function toggleFavorite(runId, favorite) {
  await fetch("/api/runs/" + encodeURIComponent(runId) + "/favorite", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ favorite }),
  });
  loadHistory();
}

function drawTrendChart(runs) {
  const canvas = elements.historyChart;
  if (!canvas) return;
  const context = canvas.getContext("2d");
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth || 800;
  const height = 130;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);
  if (runs.length < 2) {
    context.fillStyle = cssVar("--muted");
    context.font = "12px sans-serif";
    context.fillText("Run at least two clips to see the score trend.", 12, height / 2);
    return;
  }
  const ordered = runs.slice().reverse(); // chronological
  const padLeft = 42;
  const padRight = 14;
  const padTop = 14;
  const padBottom = 20;
  const plotWidth = width - padLeft - padRight;
  const plotHeight = height - padTop - padBottom;
  const x = (index) => padLeft + (index / (ordered.length - 1)) * plotWidth;
  const y = (value) => padTop + (1 - value) * plotHeight;

  context.strokeStyle = cssVar("--border") || "#232e42";
  context.fillStyle = cssVar("--muted") || "#94a3b8";
  context.font = "10px sans-serif";
  for (const level of [0, 0.25, 0.5, 0.75, 1]) {
    context.beginPath();
    context.moveTo(padLeft, y(level));
    context.lineTo(width - padRight, y(level));
    context.stroke();
    context.fillText(level.toFixed(2), 6, y(level) + 3);
  }

  context.strokeStyle = cssVar("--accent") || "#5eead4";
  context.lineWidth = 2;
  context.beginPath();
  ordered.forEach((run, index) => {
    const px = x(index);
    const py = y(Number(run.total) || 0);
    if (index === 0) context.moveTo(px, py);
    else context.lineTo(px, py);
  });
  context.stroke();

  context.fillStyle = cssVar("--accent") || "#5eead4";
  ordered.forEach((run, index) => {
    context.beginPath();
    context.arc(x(index), y(Number(run.total) || 0), 3, 0, Math.PI * 2);
    context.fill();
  });
}

function seekTo(seconds) {
  if (!elements.audio.src) return;
  elements.audio.currentTime = seconds;
  elements.audio.play();
}

async function openRun(runId) {
  const response = await fetch("/api/runs/" + encodeURIComponent(runId));
  const data = await response.json();
  if (!response.ok) {
    showStatus("Error: " + (data.error || "could not load run"), true);
    return;
  }
  renderResponse(data);
}

async function deleteRun(runId) {
  if (!window.confirm("Delete this run from history?")) return;
  await fetch("/api/runs/" + encodeURIComponent(runId), { method: "DELETE" });
  loadHistory();
  loadStats();
}

async function loadStats() {
  try {
    const response = await fetch("/api/stats");
    const data = await response.json();
    elements.statsCards.replaceChildren();
    const averages = data.averages || {};
    const cards = [
      ["Runs", data.total_runs, "stored in the database"],
      ["Avg total", averages.total === null ? "-" : Number(averages.total).toFixed(3), "composite fitness"],
      ["Avg temporal", averages.temporal === null ? "-" : Number(averages.temporal).toFixed(3), "scene alignment"],
      ["Best run", data.best ? Number(data.best.total).toFixed(3) : "-", data.best ? data.best.scenario : "no runs yet"],
    ];
    for (const [label, value, hint] of cards) {
      const card = el("div", "score-card");
      card.append(el("div", "value", value));
      card.append(el("div", "label", label));
      card.append(el("div", "hint", hint));
      elements.statsCards.append(card);
    }
  } catch (error) {
    /* dashboard is best-effort */
  }
}

/* ------------------------------------------------------- plan regeneration */

async function regeneratePlan() {
  elements.regenerateBtn.disabled = true;
  elements.regenerateStatus.textContent = "Regenerating...";
  try {
    const plan = JSON.parse(elements.planEditor.value);
    const response = await fetch("/api/regenerate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "regeneration failed");
    renderResponse(data);
    loadHistory();
    loadStats();
  } catch (error) {
    elements.regenerateStatus.textContent = "Error: " + error.message;
  } finally {
    elements.regenerateBtn.disabled = false;
  }
}

/* ------------------------------------------------------------ listening test */

function populateRunSelects() {
  for (const select of [elements.abSelectA, elements.abSelectB,
                        elements.cmpSelectA, elements.cmpSelectB]) {
    const previous = select.value;
    select.replaceChildren();
    select.append(new Option("- select a run -", ""));
    for (const run of historyRuns) {
      const label = run.scenario.length > 48 ? run.scenario.slice(0, 48) + "..." : run.scenario;
      select.append(new Option(label + " (" + Number(run.total).toFixed(2) + ")", run.id));
    }
    if (previous) select.value = previous;
  }
}

async function loadRunAudio(runId, audioElement) {
  if (!runId) {
    audioElement.removeAttribute("src");
    return;
  }
  const response = await fetch("/api/runs/" + encodeURIComponent(runId));
  const data = await response.json();
  if (response.ok) audioElement.src = data.media.audio;
}

function buildListeningCriteria() {
  elements.abCriteria.replaceChildren();
  for (const [key, label] of CRITERIA) {
    const row = document.createElement("tr");
    row.append(el("td", null, label));
    for (const choice of ["A", "TIE", "B"]) {
      const cell = document.createElement("td");
      const input = document.createElement("input");
      input.type = "radio";
      input.name = "ab-" + key;
      input.value = choice;
      if (choice === "TIE") input.checked = true;
      cell.append(input);
      row.append(cell);
    }
    elements.abCriteria.append(row);
  }
}

async function submitListeningTest() {
  const runA = elements.abSelectA.value;
  const runB = elements.abSelectB.value;
  if (!runA || !runB || runA === runB) {
    elements.abStatus.textContent = "Select two different runs to compare.";
    return;
  }
  const preferences = {};
  for (const [key] of CRITERIA) {
    const chosen = document.querySelector("input[name='ab-" + key + "']:checked");
    preferences[key] = chosen ? chosen.value : "TIE";
  }
  const response = await fetch("/api/ab", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ run_a: runA, run_b: runB, preferences }),
  });
  const data = await response.json();
  elements.abStatus.textContent = response.ok
    ? "Saved. Win/tie/loss summary updated in the database."
    : "Error: " + (data.error || "could not save the test");
}

/* ------------------------------------------------------------------- batch */

let batchTimer = null;

function renderBatch(batch) {
  elements.batchStatus.replaceChildren();
  const table = el("table");
  const head = el("thead");
  const headRow = el("tr");
  for (const title of ["Scenario", "Status", "Run", "Total"]) headRow.append(el("th", null, title));
  head.append(headRow);
  table.append(head);
  const body = el("tbody");
  for (const item of batch.items) {
    const row = el("tr");
    row.append(el("td", null, item.scenario));
    row.append(el("td", null, item.status + (item.error ? " - " + item.error : "")));
    row.append(el("td", null, item.job || "-"));
    row.append(el("td", null, item.total === null || item.total === undefined ? "-" : Number(item.total).toFixed(3)));
    body.append(row);
  }
  table.append(body);
  elements.batchStatus.append(table);
}

async function pollBatch(batchId) {
  const response = await fetch("/api/batch/" + batchId);
  const batch = await response.json();
  if (!response.ok) throw new Error(batch.error || "batch not found");
  renderBatch(batch);
  if (batch.status !== "done") {
    batchTimer = setTimeout(() => pollBatch(batchId).catch(reportBatchError), 600);
  } else {
    loadHistory();
    loadStats();
  }
}

function reportBatchError(error) {
  elements.batchStatus.append(el("div", "hint", "Batch error: " + error.message));
}

async function queueBatch() {
  const scenarios = elements.batchScenarios.value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  if (!scenarios.length) {
    elements.batchStatus.textContent = "Enter at least one scenario.";
    return;
  }
  elements.batchBtn.disabled = true;
  try {
    const source = await collectVideo();
    const response = await fetch("/api/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...source, scenarios, options: collectOptions() }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "could not queue batch");
    if (batchTimer) clearTimeout(batchTimer);
    pollBatch(data.batch).catch(reportBatchError);
  } catch (error) {
    elements.batchStatus.textContent = "Error: " + error.message;
    elements.batchBtn.disabled = false;
  }
}

/* ---------------------------------------------------------------- views */

function switchView(name) {
  for (const item of document.querySelectorAll(".nav-item")) {
    item.classList.toggle("active", item.dataset.view === name);
  }
  for (const view of document.querySelectorAll(".view")) {
    view.classList.toggle("active", view.id === "view-" + name);
  }
  if (name === "history") {
    loadHistory();
    loadStats();
  }
  if (name === "moods") loadMoods();
}

async function checkHealth() {
  const badge = $("health-badge");
  try {
    const response = await fetch("/api/health");
    const data = await response.json();
    badge.className = "health ok";
    badge.replaceChildren(el("span", "dot", "\u25cf"), document.createTextNode(" API v" + data.version));
  } catch (error) {
    badge.className = "health bad";
    badge.replaceChildren(el("span", "dot", "\u25cf"), document.createTextNode(" API offline"));
  }
}

document.querySelectorAll(".nav-item").forEach((item) => {
  item.addEventListener("click", () => switchView(item.dataset.view));
});

/* ------------------------------------------------------- run comparison */

function renderRunDiff(runA, runB) {
  elements.cmpOutput.replaceChildren();
  const table = el("table");
  const head = el("thead");
  const headRow = el("tr");
  for (const title of ["Metric", "Run A", "Run B", "Delta (B - A)"]) headRow.append(el("th", null, title));
  head.append(headRow);
  table.append(head);
  const body = el("tbody");
  for (const key of ["semantic", "emotion", "temporal", "total"]) {
    const valueA = Number(runA.result.scores[key]) || 0;
    const valueB = Number(runB.result.scores[key]) || 0;
    const delta = valueB - valueA;
    const row = el("tr");
    row.append(el("td", null, key));
    row.append(el("td", null, valueA.toFixed(3)));
    row.append(el("td", null, valueB.toFixed(3)));
    const deltaCell = el("td", null, (delta >= 0 ? "+" : "") + delta.toFixed(3));
    deltaCell.style.color = delta >= 0 ? "var(--accent)" : "var(--danger)";
    row.append(deltaCell);
    body.append(row);
  }
  table.append(body);
  elements.cmpOutput.append(table);
  elements.cmpOutput.append(el("p", "hint", "Run A: " + runA.result.scenario + "  |  Run B: " + runB.result.scenario));
}

async function compareRuns() {
  const idA = elements.cmpSelectA.value;
  const idB = elements.cmpSelectB.value;
  if (!idA || !idB || idA === idB) {
    elements.cmpOutput.textContent = "Select two different runs.";
    return;
  }
  try {
    const [runA, runB] = await Promise.all([
      fetch("/api/runs/" + encodeURIComponent(idA)).then((response) => response.json()),
      fetch("/api/runs/" + encodeURIComponent(idB)).then((response) => response.json()),
    ]);
    renderRunDiff(runA, runB);
  } catch (error) {
    elements.cmpOutput.textContent = "Error: " + error.message;
  }
}

/* ------------------------------------------------------------- settings */

async function loadDefaults() {
  try {
    const response = await fetch("/api/settings");
    const saved = await response.json();
    if (saved.default_sample_interval !== undefined) elements.interval.value = saved.default_sample_interval;
    if (saved.default_refinements !== undefined) elements.refinements.value = saved.default_refinements;
    if (saved.default_seed !== undefined) elements.seed.value = saved.default_seed;
    if (saved.default_backend !== undefined) elements.backend.value = saved.default_backend || "";
  } catch (error) {
    /* defaults are optional */
  }
}

async function saveDefaults() {
  const settings = {
    default_sample_interval: Number(elements.interval.value) || 3,
    default_refinements: Number(elements.refinements.value) || 0,
    default_seed: Number(elements.seed.value) || 42,
    default_backend: elements.backend.value || "",
  };
  const response = await fetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ settings }),
  });
  elements.defaultsStatus.textContent = response.ok
    ? "Saved as defaults."
    : "Could not save defaults.";
}

/* -------------------------------------------------------------- reseed */

async function reseed() {
  elements.reseedBtn.disabled = true;
  try {
    const plan = JSON.parse(elements.planEditor.value);
    const seed = Math.floor(Math.random() * 9000) + 1;
    const response = await fetch("/api/regenerate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan, seed }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "regeneration failed");
    renderResponse(data);
    loadHistory();
    loadStats();
    showStatus("Re-synthesized with seed " + seed + ".", false);
  } catch (error) {
    showStatus("Error: " + error.message, true);
  } finally {
    elements.reseedBtn.disabled = false;
  }
}

/* --------------------------------------------------------------- assistant */

const SPEECH_LOCALES = { en: "en-US", mr: "mr-IN", hi: "hi-IN" };
let cachedVoices = [];

function speechAvailable() {
  return "speechSynthesis" in window && typeof window.SpeechSynthesisUtterance === "function";
}

function refreshVoices() {
  if (speechAvailable()) cachedVoices = window.speechSynthesis.getVoices();
}

function voicesFor(language) {
  const locale = SPEECH_LOCALES[language] || language || "en-US";
  const base = locale.split("-")[0];
  const exact = cachedVoices.filter((voice) => voice.lang === locale);
  const sameLanguage = cachedVoices.filter(
    (voice) => voice.lang && voice.lang.split("-")[0] === base && voice.lang !== locale
  );
  return [...exact, ...sameLanguage];
}

function speakCandidates(language) {
  const own = voicesFor(language);
  if (own.length) {
    return { voices: own, locale: SPEECH_LOCALES[language] || language };
  }
  if (language === "mr") {
    // No Marathi voice installed: Hindi shares the Devanagari script and
    // pronounces Marathi far better than an English default voice.
    const hindi = voicesFor("hi");
    if (hindi.length) return { voices: hindi, locale: "hi-IN" };
  }
  return { voices: [], locale: SPEECH_LOCALES[language] || language || "en-US" };
}

function speak(text, language) {
  if (!speechAvailable()) return;
  if (!cachedVoices.length) refreshVoices();
  const { voices, locale } = speakCandidates(language);
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = locale; // always request the reply's language
  utterance.rate = 1.0;
  if (voices.length) utterance.voice = voices[0];
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}

function renderVoiceSupport() {
  const container = $("voice-support");
  if (!container) return;
  if (!speechAvailable()) {
    container.textContent = "Speech is not available in this browser.";
    return;
  }
  const has = (code) => voicesFor(code).length > 0;
  const marathi = has("mr") ? "Marathi \u2713" : (has("hi") ? "Marathi (Hindi voice)" : "Marathi \u2013");
  container.textContent = "Installed voices: English " + (has("en") ? "\u2713" : "\u2013")
    + "  |  " + marathi
    + "  |  Hindi " + (has("hi") ? "\u2713" : "\u2013");
}

function appendChat(role, text, badge, language) {
  const message = el("div", "chat-msg " + role);
  const head = el("div", "chat-head");
  if (badge) head.append(el("span", "chat-badge", badge));
  if (role === "assistant" && speechAvailable()) {
    const speakBtn = el("button", "speak-btn", "Speak");
    speakBtn.type = "button";
    speakBtn.title = "Read this reply aloud";
    speakBtn.addEventListener("click", () => speak(text, language || "en"));
    head.append(speakBtn);
  }
  if (head.childNodes.length) message.append(head);
  message.append(document.createTextNode(text));
  elements.chatLog.append(message);
  elements.chatLog.scrollTop = elements.chatLog.scrollHeight;
  if (role === "assistant" && elements.chatSpeak && elements.chatSpeak.checked) {
    speak(text, language || "en");
  }
}

async function sendChat(text) {
  const message = (text || "").trim();
  if (!message) return;
  appendChat("user", message);
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "assistant unavailable");
    appendChat("assistant", data.reply, data.language.toUpperCase(), data.language);
  } catch (error) {
    appendChat("assistant", "Error: " + error.message, "!");
  }
}

/* ------------------------------------------------------ background animation */

function initBackgroundAnimation() {
  const container = $("bg-animation");
  if (!container) return;
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const glyphs = ["\u266A", "\u266B", "\u2669", "\u266C", "\u266D"];
  for (let i = 0; i < 16; i++) {
    const note = el("span", "bg-note", glyphs[i % glyphs.length]);
    note.style.left = (Math.random() * 100).toFixed(2) + "%";
    note.style.fontSize = (14 + Math.random() * 26).toFixed(1) + "px";
    note.style.animationDuration = (16 + Math.random() * 22).toFixed(1) + "s";
    note.style.animationDelay = (-Math.random() * 34).toFixed(1) + "s";
    note.style.setProperty("--sway", (12 + Math.random() * 32).toFixed(0) + "px");
    note.style.setProperty("--note-opacity", (0.06 + Math.random() * 0.10).toFixed(2));
    container.append(note);
  }
}

/* -------------------------------------------------------- piano-roll view */

const SCALES = {
  major: [0, 2, 4, 5, 7, 9, 11],
  minor: [0, 2, 3, 5, 7, 8, 10],
  dorian: [0, 2, 3, 5, 7, 9, 10],
  phrygian: [0, 1, 3, 5, 7, 8, 10],
  lydian: [0, 2, 4, 6, 7, 9, 11],
  harmonic_minor: [0, 2, 3, 5, 7, 8, 11],
};
const PROGRESSIONS = {
  major: [0, 4, 5, 3], minor: [0, 5, 2, 6], dorian: [0, 3, 0, 6],
  phrygian: [0, 1, 0, 6], lydian: [0, 4, 1, 5], harmonic_minor: [0, 5, 4, 0],
};

function drawPianoRoll(plan) {
  const canvas = elements.pianoRoll;
  if (!canvas) return;
  const context = canvas.getContext("2d");
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth || 800;
  const height = 120;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);

  const duration = Math.max(0.001, plan.metadata && plan.metadata.duration_s
    ? plan.metadata.duration_s
    : plan.segments[plan.segments.length - 1].end_s);
  const low = 36;
  const high = 90;
  const rowHeight = height / (high - low);
  const x = (t) => (t / duration) * width;

  context.strokeStyle = cssVar("--border") || "#2a2440";
  context.fillStyle = cssVar("--muted") || "#a29ac0";
  context.font = "9px sans-serif";
  for (let midi = low; midi <= high; midi += 12) {
    const y = height - (midi - low) * rowHeight;
    context.beginPath();
    context.moveTo(0, y);
    context.lineTo(width, y);
    context.stroke();
    context.fillText("C" + (Math.floor(midi / 12) - 1), 2, y - 2);
  }

  for (const segment of plan.segments) {
    const scaleName = segment.scale || "major";
    const scale = SCALES[scaleName] || SCALES.major;
    const progression = PROGRESSIONS[scaleName] || PROGRESSIONS.major;
    const beat = 60 / segment.tempo_bpm;
    const bar = 4 * beat;
    const bars = Math.max(1, Math.ceil((segment.end_s - segment.start_s) / bar));
    context.fillStyle = MOOD_COLORS[segment.mood] || "#8a96a8";
    for (let b = 0; b < bars; b++) {
      const barStart = segment.start_s + b * bar;
      if (barStart >= segment.end_s) break;
      const barEnd = Math.min(segment.end_s, barStart + bar);
      const degree = progression[b % progression.length];
      const chord = [0, 2, 4].map((k) => {
        const d = degree + k;
        return 60 + 12 * Math.floor(d / 7) + scale[d % 7];
      });
      context.globalAlpha = 0.85;
      for (const midi of chord) {
        const y = height - (midi - low) * rowHeight;
        context.fillRect(x(barStart), y - rowHeight * 0.8, x(barEnd) - x(barStart), rowHeight * 0.8);
      }
      context.globalAlpha = 0.5;
      for (let slot = 0; slot < 8; slot++) {
        const when = barStart + slot * (bar / 8);
        if (when >= segment.end_s) break;
        const midi = chord[slot % 3] + 12;
        if (midi > high) continue;
        const y = height - (midi - low) * rowHeight;
        context.fillRect(x(when), y - rowHeight * 0.7, Math.max(2, x(bar / 8) - x(0)), rowHeight * 0.7);
      }
    }
    context.globalAlpha = 1;
  }
}

/* -------------------------------------------------------- variation grid */

function renderVariations(data) {
  elements.variationGrid.replaceChildren();
  const table = el("table");
  const head = el("thead");
  const headRow = el("tr");
  for (const title of ["#", "Seed", "Semantic", "Emotion", "Temporal", "Total", ""]) {
    headRow.append(el("th", null, title));
  }
  head.append(headRow);
  table.append(head);
  const body = el("tbody");
  for (const row of data.rows) {
    const tr = el("tr");
    const indexCell = el("td", null, row.index === data.best ? row.index + " *" : row.index);
    if (row.index === data.best) indexCell.style.color = "var(--accent)";
    tr.append(indexCell);
    tr.append(el("td", null, row.seed));
    tr.append(el("td", null, row.scores.semantic.toFixed(3)));
    tr.append(el("td", null, row.scores.emotion.toFixed(3)));
    tr.append(el("td", null, row.scores.temporal.toFixed(3)));
    const total = el("td", null, row.scores.total.toFixed(3));
    total.style.fontWeight = "700";
    tr.append(total);
    const play = el("button", "mini", "Play");
    play.addEventListener("click", () => {
      elements.variationAudio.src = row.audio;
      elements.variationAudio.classList.remove("hidden");
      elements.variationAudio.play();
    });
    const use = el("button", "mini", "Use");
    use.title = "Load this variant's plan into the editor";
    use.addEventListener("click", () => {
      elements.planEditor.value = JSON.stringify(row.plan, null, 2);
      elements.planEditor.scrollIntoView({ behavior: "smooth", block: "center" });
    });
    const cell = el("td");
    cell.append(play, use);
    tr.append(cell);
    body.append(tr);
  }
  table.append(body);
  elements.variationGrid.append(table);
  elements.variationGrid.append(el("p", "hint", "Best variant: #" + data.best + " (marked *)"));
}

async function generateVariations() {
  if (!currentJob) return;
  elements.variationsBtn.disabled = true;
  elements.variationsBtn.textContent = "Generating...";
  try {
    const response = await fetch("/api/variations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job: currentJob, count: 4 }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "variation generation failed");
    renderVariations(data);
  } catch (error) {
    elements.variationGrid.textContent = "Error: " + error.message;
  } finally {
    elements.variationsBtn.disabled = false;
    elements.variationsBtn.textContent = "Generate 4 variations";
  }
}

/* --------------------------------------------------------- mood library */

let moodsLoaded = false;

async function loadMoods() {
  if (moodsLoaded) return;
  try {
    const response = await fetch("/api/moods");
    const data = await response.json();
    elements.moodGrid.replaceChildren();
    for (const mood of data.moods) {
      const tile = el("div", "mood-tile");
      const head = el("div", "mood-tile-head");
      const swatch = el("span", "mood-swatch");
      swatch.style.background = MOOD_COLORS[mood.name] || "#8899aa";
      head.append(swatch, el("strong", null, mood.name));
      tile.append(head);
      tile.append(el("div", "mood-meta",
        mood.tempo + " bpm  |  intensity " + Number(mood.intensity).toFixed(2)
        + "  |  valence " + Number(mood.valence).toFixed(2)));
      tile.append(el("div", "mood-meta", mood.instruments.join(", ")));
      const play = el("button", "mini", "Preview");
      play.addEventListener("click", () => {
        elements.moodAudio.src = mood.preview;
        elements.moodAudio.classList.remove("hidden");
        elements.moodAudio.play();
      });
      tile.append(play);
      elements.moodGrid.append(tile);
    }
    moodsLoaded = true;
  } catch (error) {
    elements.moodGrid.textContent = "Could not load the mood library: " + error.message;
  }
}

/* ------------------------------------------------------------- karaoke */

function updateKaraoke() {
  const t = elements.audio.currentTime || 0;
  karaokeEventNodes.forEach((node, index) => {
    const event = lastTimeline[index];
    node.classList.toggle("current", Boolean(event) && t >= event.start_s && t < event.end_s);
  });
  for (const { node, start, end } of karaokePlanRows) {
    node.classList.toggle("current", t >= start && t < end);
  }
}

/* ------------------------------------------------------------------ wiring */

elements.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setBusy(true);
  hideStatus();
  try {
    const source = await collectVideo();
    const jobId = await startRun({ ...source, scenario: elements.scenario.value, options: collectOptions() });
    const result = await pollRun(jobId);
    showStatus("Run finished.", false);
    renderResponse(result);
    loadHistory();
    loadStats();
  } catch (error) {
    showStatus("Error: " + error.message, true);
  } finally {
    setBusy(false);
  }
});

elements.demo.addEventListener("change", () => {
  elements.video.disabled = elements.demo.checked;
});
elements.video.disabled = elements.demo.checked;

elements.presets.addEventListener("click", (event) => {
  const chip = event.target.closest(".chip");
  if (chip) elements.scenario.value = chip.dataset.scenario;
});

elements.compareBtn.addEventListener("click", compareBaselines);
elements.regenerateBtn.addEventListener("click", regeneratePlan);
elements.shareBtn.addEventListener("click", async () => {
  if (!currentJob) return;
  const link = location.origin + "/?run=" + currentJob;
  try {
    await navigator.clipboard.writeText(link);
    elements.shareBtn.textContent = "Link copied";
  } catch (error) {
    window.prompt("Share link:", link);
  }
});
elements.abSelectA.addEventListener("change", () => loadRunAudio(elements.abSelectA.value, elements.abAudioA));
elements.abSelectB.addEventListener("change", () => loadRunAudio(elements.abSelectB.value, elements.abAudioB));
elements.abSubmit.addEventListener("click", submitListeningTest);
elements.batchBtn.addEventListener("click", queueBatch);
elements.historySearch.addEventListener("input", debounce(loadHistory, 250));
elements.historySort.addEventListener("change", loadHistory);
elements.cmpBtn.addEventListener("click", compareRuns);
elements.reseedBtn.addEventListener("click", reseed);
elements.saveDefaults.addEventListener("click", saveDefaults);
elements.variationsBtn.addEventListener("click", generateVariations);
elements.audio.addEventListener("timeupdate", updateKaraoke);

elements.chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendChat(elements.chatInput.value);
  elements.chatInput.value = "";
});
elements.chatSuggestions.addEventListener("click", (event) => {
  const chip = event.target.closest(".chip");
  if (chip) sendChat(chip.dataset.question);
});

elements.assistantToggle.addEventListener("click", () => {
  elements.assistantPopup.classList.toggle("hidden");
  elements.chatLog.scrollTop = elements.chatLog.scrollHeight;
  elements.chatInput.focus();
});
elements.assistantClose.addEventListener("click", () => {
  elements.assistantPopup.classList.add("hidden");
});

buildListeningCriteria();
initTheme();
initAccent();
initBackgroundAnimation();
refreshVoices();
if (speechAvailable()) {
  window.speechSynthesis.onvoiceschanged = () => {
    refreshVoices();
    renderVoiceSupport();
  };
}
renderVoiceSupport();
loadDefaults();
loadHistory();
loadStats();
checkHealth();

const sharedRun = new URLSearchParams(location.search).get("run");
if (sharedRun) openRun(sharedRun);
