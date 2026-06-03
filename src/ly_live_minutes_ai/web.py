"""Single-page browser UI served at ``/``.

Kept as a module-level string so the FastAPI app stays small and the markup is
easy to edit. The page talks to three endpoints: ``POST /jobs`` to start a run,
``GET /jobs/{id}/events`` (Server-Sent Events) to stream the transcript live,
and ``GET /jobs/{id}/download/{kind}`` for the finished files.
"""

from __future__ import annotations

INDEX_HTML = r"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>立院直播會議紀錄 AI</title>
<style>
  :root {
    --bg: #0f172a; --panel: #ffffff; --ink: #0f172a; --muted: #64748b;
    --line: #e2e8f0; --accent: #2563eb; --accent-dark: #1d4ed8; --ok: #16a34a;
    --warn: #d97706; --err: #dc2626; --chip: #eff6ff;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: "Microsoft JhengHei", "Noto Sans TC", system-ui, sans-serif;
    background: linear-gradient(160deg, #0f172a 0%, #1e293b 60%, #334155 100%);
    color: var(--ink); min-height: 100vh;
  }
  header { color: #f8fafc; text-align: center; padding: 28px 16px 8px; }
  header h1 { margin: 0; font-size: 1.6rem; letter-spacing: .5px; }
  header p { margin: 6px 0 0; color: #cbd5e1; font-size: .9rem; }
  .wrap { max-width: 1080px; margin: 0 auto; padding: 16px; }
  .grid { display: grid; grid-template-columns: 360px 1fr; gap: 16px; align-items: start; }
  @media (max-width: 860px) { .grid { grid-template-columns: 1fr; } }
  .card {
    background: var(--panel); border-radius: 14px; padding: 18px;
    box-shadow: 0 10px 30px rgba(2,6,23,.25);
  }
  label { display: block; margin-top: 14px; font-weight: 700; font-size: .9rem; }
  input, select {
    width: 100%; padding: 10px; margin-top: 6px; border: 1px solid var(--line);
    border-radius: 8px; font-size: .95rem; background: #fff;
  }
  .hint { color: var(--muted); font-size: .78rem; margin-top: 4px; }
  button {
    width: 100%; margin-top: 18px; padding: 12px 16px; border: 0; border-radius: 8px;
    background: var(--accent); color: #fff; font-size: 1rem; font-weight: 700; cursor: pointer;
  }
  button:hover { background: var(--accent-dark); }
  button:disabled { background: #94a3b8; cursor: not-allowed; }
  .status {
    display: flex; align-items: center; gap: 10px; margin-bottom: 12px;
    font-weight: 700; color: var(--muted);
  }
  .dot { width: 12px; height: 12px; border-radius: 50%; background: #cbd5e1; flex: none; }
  .dot.run { background: var(--accent); animation: pulse 1s infinite; }
  .dot.ok { background: var(--ok); }
  .dot.err { background: var(--err); }
  @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: .3; } }
  .stop-btn { width: auto; margin: 0 0 0 auto; padding: 6px 14px; background: var(--err); font-size: .85rem; }
  .stop-btn:hover { background: #b91c1c; }
  .stop-btn:disabled { background: #94a3b8; }
  .meta { color: var(--muted); font-size: .82rem; margin-bottom: 10px; }
  .transcript {
    height: 460px; overflow-y: auto; border: 1px solid var(--line); border-radius: 10px;
    padding: 8px; background: #f8fafc;
  }
  .seg { display: flex; gap: 10px; padding: 7px 8px; border-bottom: 1px dashed var(--line); }
  .seg:last-child { border-bottom: 0; }
  .ts { color: var(--muted); font-variant-numeric: tabular-nums; font-size: .8rem; flex: none; padding-top: 2px; }
  .spk { font-weight: 700; flex: none; font-size: .85rem; padding: 1px 7px; border-radius: 999px; color: #fff; height: fit-content; }
  .seg .txt { line-height: 1.55; }
  .placeholder { color: var(--muted); text-align: center; padding: 40px 0; }
  .tabs { display: flex; gap: 8px; margin: 16px 0 10px; }
  .tab { padding: 8px 14px; border-radius: 8px; background: #e2e8f0; cursor: pointer; font-weight: 700; font-size: .9rem; }
  .tab.active { background: var(--accent); color: #fff; }
  .summary { border: 1px solid var(--line); border-radius: 10px; padding: 16px; background: #fff; min-height: 120px; }
  .summary h1,.summary h2,.summary h3 { margin: 14px 0 6px; }
  .summary p { margin: 6px 0; line-height: 1.7; }
  .summary li { line-height: 1.7; }
  .summary table { border-collapse: collapse; width: 100%; margin: 10px 0; font-size: .9rem; }
  .summary th, .summary td { border: 1px solid var(--line); padding: 6px 8px; text-align: left; }
  .chips { margin: 10px 0; }
  .chip { display: inline-block; background: var(--chip); color: var(--accent-dark); border: 1px solid #bfdbfe;
          padding: 3px 10px; border-radius: 999px; font-size: .8rem; margin: 0 6px 6px 0; }
  .downloads { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
  .downloads a { text-decoration: none; background: #0f172a; color: #fff; padding: 9px 14px; border-radius: 8px; font-size: .9rem; }
  .hidden { display: none; }
  .err-box { color: var(--err); white-space: pre-wrap; font-size: .85rem; }
  /* 進度條 */
  .progress { height: 8px; background: #e2e8f0; border-radius: 999px; overflow: hidden; margin: 0 0 12px; }
  .progress > i { display: block; height: 100%; width: 0; background: var(--accent); transition: width .4s ease; }
  .progress-text { font-size: .78rem; color: var(--muted); margin: -8px 0 12px; }
  /* IVOD 搜尋 */
  .ivod { border: 1px dashed var(--accent); border-radius: 10px; padding: 12px; margin-bottom: 6px; background: var(--chip); }
  .ivod-row { display: flex; gap: 8px; }
  .ivod-row input { margin-top: 0; }
  .ivod-row button { width: auto; margin-top: 0; padding: 0 16px; }
  .ivod-results { margin-top: 10px; max-height: 220px; overflow-y: auto; }
  .ivod-item { padding: 8px; border-radius: 8px; cursor: pointer; border: 1px solid transparent; }
  .ivod-item:hover { background: #dbeafe; border-color: #bfdbfe; }
  .ivod-item b { display: block; font-size: .85rem; }
  .ivod-item span { color: var(--muted); font-size: .76rem; }
  /* 逐字稿校對 */
  .editbar { display: flex; align-items: center; gap: 10px; margin: 12px 0 6px; }
  .editbar button { width: auto; margin: 0; padding: 8px 14px; font-size: .9rem; }
  .save-msg { font-size: .82rem; color: var(--ok); }
  .seg .txt[contenteditable] { outline: none; border-radius: 4px; padding: 0 2px; }
  .seg .txt[contenteditable]:focus { background: #fef9c3; box-shadow: 0 0 0 2px #fde68a; }
  .seg .spk[contenteditable]:focus { outline: 2px solid #fff; }
</style>
</head>
<body>
<header>
  <h1>立院直播會議紀錄 AI</h1>
  <p>貼上立法院直播、國會頻道或一般 YouTube 影片連結，即時轉錄逐字稿並彙整會議紀錄</p>
</header>
<div class="wrap">
  <div class="grid">
    <!-- 左側：設定表單 -->
    <form id="job-form" class="card">
      <div class="ivod">
        <div class="ivod-row">
          <input id="ivod-q" placeholder="🔎 搜尋立法院 IVOD 會議（關鍵字 / 委員 / 議題）">
          <button type="button" id="ivod-btn">搜尋</button>
        </div>
        <div class="ivod-results" id="ivod-results"></div>
      </div>

      <label>影片 / 直播連結
        <input name="url" placeholder="https://www.youtube.com/watch?v=… 或 IVOD 連結" required>
      </label>
      <div class="hint">支援直播 HLS、國會頻道、IVOD，以及一般 YouTube 影片；或用上方搜尋直接帶入。</div>

      <label>會議標題
        <input name="title" value="立法院數發部相關會議" required>
      </label>

      <label>直播最長秒數
        <input name="duration" type="number" value="600" min="10">
      </label>
      <div class="hint">直播會「邊收邊轉」逐段顯示，可隨時按停止提前結束；一般影片整段下載，此欄會被忽略。</div>

      <label>直播分段秒數
        <input name="segment_seconds" type="number" value="20" min="5" max="120">
      </label>
      <div class="hint">越小越即時（第一段字越快出現），但太小會略增負擔。建議 15–30。</div>

      <label>Whisper 模型
        <select name="whisper_model">
          <option value="small" selected>small（快）</option>
          <option value="medium">medium</option>
          <option value="large-v3">large-v3（最準、最慢）</option>
        </select>
      </label>

      <label>發言者標記
        <select name="diarize">
          <option value="estimate" selected>停頓估計（免額外安裝）</option>
          <option value="pyannote">pyannote 真辨識（需 HF Token）</option>
          <option value="off">不標記</option>
        </select>
      </label>

      <label>會議摘要
        <select name="summarizer">
          <option value="ollama" selected>Ollama（本機）</option>
          <option value="openai">OpenAI</option>
          <option value="none">只要逐字稿，不摘要</option>
        </select>
      </label>

      <label>摘要模型（選填）
        <input name="summary_model" placeholder="Ollama 例：llama3.1 / gemma2；OpenAI 例：gpt-4.1-mini">
      </label>
      <div class="hint">留空用預設。Ollama 需先 <code>ollama pull</code> 該模型；摘要失敗不影響逐字稿。</div>

      <button type="submit" id="start-btn">▶ 開始轉錄</button>
    </form>

    <!-- 右側：即時結果 -->
    <div class="card">
      <div class="status">
        <span class="dot" id="dot"></span>
        <span id="status-text">尚未開始</span>
        <button type="button" id="stop-btn" class="stop-btn hidden">⏹ 停止</button>
      </div>
      <div class="meta" id="meta"></div>

      <div class="progress hidden" id="progress-bar"><i id="progress-fill"></i></div>
      <div class="progress-text hidden" id="progress-text"></div>

      <div class="editbar hidden" id="editbar">
        <button type="button" id="save-btn">💾 儲存校對</button>
        <span class="hint" style="margin:0">點逐字稿文字即可直接修改</span>
        <span class="save-msg" id="save-msg"></span>
      </div>

      <div class="transcript" id="transcript">
        <div class="placeholder">逐字稿會在這裡逐段即時浮現…</div>
      </div>

      <div class="tabs hidden" id="tabs">
        <div class="tab active" data-tab="summary">會議紀錄摘要</div>
        <div class="tab" data-tab="files">下載</div>
      </div>

      <div id="panel-summary" class="hidden">
        <div class="chips" id="chips"></div>
        <div class="summary" id="summary"></div>
      </div>

      <div id="panel-files" class="hidden">
        <div class="downloads" id="downloads"></div>
      </div>

      <div class="err-box hidden" id="error"></div>
    </div>
  </div>
</div>

<script>
const SPEAKER_COLORS = ["#2563eb","#16a34a","#d97706","#9333ea","#dc2626","#0891b2","#db2777","#65a30d"];
const speakerColor = (name) => {
  if (!name) return "#64748b";
  let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return SPEAKER_COLORS[h % SPEAKER_COLORS.length];
};
const fmt = (s) => {
  s = Math.max(0, Math.floor(s));
  const h = String(Math.floor(s/3600)).padStart(2,"0");
  const m = String(Math.floor((s%3600)/60)).padStart(2,"0");
  const ss = String(s%60).padStart(2,"0");
  return `${h}:${m}:${ss}`;
};

const el = (id) => document.getElementById(id);
const segNodes = {};

function setStatus(text, kind) {
  el("status-text").textContent = text;
  const dot = el("dot");
  dot.className = "dot" + (kind ? " " + kind : "");
}

function addSegment(ev) {
  const t = el("transcript");
  const ph = t.querySelector(".placeholder");
  if (ph) ph.remove();
  const row = document.createElement("div");
  row.className = "seg";
  const spkHtml = ev.speaker
    ? `<span class="spk" contenteditable="true" style="background:${speakerColor(ev.speaker)}">${escapeHtml(ev.speaker)}</span>`
    : "";
  row.innerHTML = `<span class="ts">${fmt(ev.start)}</span>${spkHtml}`
    + `<span class="txt" contenteditable="true">${escapeHtml(ev.text)}</span>`;
  t.appendChild(row);
  segNodes[ev.index] = row;
  t.scrollTop = t.scrollHeight;
  updateProgress(ev.end);
}

let progressTotal = 0;
function updateProgress(end) {
  if (!progressTotal || !end) return;
  const pct = Math.max(0, Math.min(100, (end / progressTotal) * 100));
  el("progress-fill").style.width = pct.toFixed(1) + "%";
  el("progress-text").textContent = `進度約 ${pct.toFixed(0)}%（${fmt(end)} / ${fmt(progressTotal)}）`;
}

function respeaker(segments) {
  for (const s of segments) {
    const row = segNodes[s.index];
    if (!row) continue;
    let spk = row.querySelector(".spk");
    if (!spk) {
      spk = document.createElement("span");
      spk.className = "spk";
      row.insertBefore(spk, row.querySelector(".txt"));
    }
    spk.textContent = s.speaker || "";
    spk.style.background = speakerColor(s.speaker);
  }
}

function escapeHtml(s) {
  return s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}

// 極簡 Markdown 轉 HTML（標題、清單、表格、粗體）
function renderMarkdown(md) {
  const lines = md.split("\n");
  let html = "", inList = false, table = [];
  const flushList = () => { if (inList) { html += "</ul>"; inList = false; } };
  const flushTable = () => {
    if (!table.length) return;
    const rows = table.filter(r => !/^\s*\|?\s*-{2,}/.test(r));
    html += "<table>";
    rows.forEach((r, i) => {
      const cells = r.replace(/^\||\|$/g, "").split("|").map(c => c.trim());
      const tag = i === 0 ? "th" : "td";
      html += "<tr>" + cells.map(c => `<${tag}>${inline(c)}</${tag}>`).join("") + "</tr>";
    });
    html += "</table>"; table = [];
  };
  const inline = (s) => escapeHtml(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  for (const raw of lines) {
    const line = raw.replace(/\s+$/,"");
    if (line.includes("|") && line.trim().startsWith("|")) { flushList(); table.push(line); continue; }
    flushTable();
    if (/^#{1,3}\s/.test(line)) {
      flushList();
      const level = line.match(/^#+/)[0].length;
      html += `<h${level}>${inline(line.replace(/^#+\s/,""))}</h${level}>`;
    } else if (/^\s*[-*]\s/.test(line)) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${inline(line.replace(/^\s*[-*]\s/,""))}</li>`;
    } else if (line.trim() === "") {
      flushList();
    } else {
      flushList();
      html += `<p>${inline(line)}</p>`;
    }
  }
  flushList(); flushTable();
  return html;
}

// 分頁切換
document.querySelectorAll(".tab").forEach(tab => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
    tab.classList.add("active");
    const name = tab.dataset.tab;
    el("panel-summary").classList.toggle("hidden", name !== "summary");
    el("panel-files").classList.toggle("hidden", name !== "files");
  });
});

let evtSource = null;
let currentJobId = null;

el("stop-btn").addEventListener("click", async () => {
  if (!currentJobId) return;
  el("stop-btn").disabled = true;
  el("stop-btn").textContent = "停止中…";
  try { await fetch(`/jobs/${currentJobId}/stop`, { method: "POST" }); } catch (e) {}
});

// IVOD 會議搜尋
async function doIvodSearch() {
  const q = el("ivod-q").value.trim();
  if (!q) return;
  const box = el("ivod-results");
  box.innerHTML = '<div class="ivod-item">搜尋中…</div>';
  try {
    const res = await fetch(`/ivod/search?q=${encodeURIComponent(q)}&limit=20`);
    if (!res.ok) throw new Error("HTTP " + res.status);
    renderIvod((await res.json()).results || []);
  } catch (e) {
    box.innerHTML = `<div class="ivod-item">查詢失敗：${escapeHtml(e.message)}</div>`;
  }
}
function renderIvod(results) {
  const box = el("ivod-results");
  if (!results.length) { box.innerHTML = '<div class="ivod-item">查無結果</div>'; return; }
  box.innerHTML = "";
  results.forEach((r) => {
    const item = document.createElement("div");
    item.className = "ivod-item";
    const mins = r.duration ? `・約 ${Math.round(r.duration / 60)} 分` : "";
    item.innerHTML = `<b>${escapeHtml(r.meeting || "（會議）")}</b>`
      + `<span>${escapeHtml(r.date || "")}　${escapeHtml(r.speaker || "")}${mins}</span>`;
    item.addEventListener("click", () => {
      document.querySelector('input[name=url]').value = r.video_url;
      const title = `${r.meeting || "立法院會議"}${r.speaker ? "－" + r.speaker : ""}`;
      document.querySelector('input[name=title]').value = title.slice(0, 80);
      box.querySelectorAll(".ivod-item").forEach((n) => (n.style.background = ""));
      item.style.background = "#bfdbfe";
    });
    box.appendChild(item);
  });
}
el("ivod-btn").addEventListener("click", doIvodSearch);
el("ivod-q").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); doIvodSearch(); }
});

// 逐字稿校對儲存
el("save-btn").addEventListener("click", async () => {
  if (!currentJobId) return;
  const segments = [];
  for (const k in segNodes) {
    const row = segNodes[k];
    const txt = row.querySelector(".txt");
    const spk = row.querySelector(".spk");
    segments.push({
      index: Number(k),
      text: txt ? txt.textContent : "",
      speaker: spk ? spk.textContent.trim() : null,
    });
  }
  el("save-btn").disabled = true;
  el("save-msg").textContent = "儲存中…";
  el("save-msg").style.color = "var(--muted)";
  try {
    const res = await fetch(`/jobs/${currentJobId}/transcript`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ segments }),
    });
    if (res.status === 409) {
      el("save-msg").style.color = "var(--warn)";
      el("save-msg").textContent = "逐字稿尚未開始，請待文字出現後再儲存";
      return;
    }
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    el("save-msg").style.color = "var(--ok)";
    el("save-msg").textContent = `✓ 已儲存（${data.count} 段），下載檔已更新`;
  } catch (e) {
    el("save-msg").style.color = "var(--err)";
    el("save-msg").textContent = "儲存失敗：" + e.message;
  } finally {
    el("save-btn").disabled = false;
  }
});

el("job-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  // 重置畫面
  el("transcript").innerHTML = '<div class="placeholder">準備中…</div>';
  el("error").classList.add("hidden");
  el("tabs").classList.add("hidden");
  el("panel-summary").classList.add("hidden");
  el("panel-files").classList.add("hidden");
  el("meta").textContent = "";
  for (const k in segNodes) delete segNodes[k];
  el("start-btn").disabled = true;
  el("stop-btn").classList.add("hidden");
  el("stop-btn").disabled = false;
  el("stop-btn").textContent = "⏹ 停止";
  el("editbar").classList.add("hidden");
  el("save-msg").textContent = "";
  el("progress-bar").classList.add("hidden");
  el("progress-text").classList.add("hidden");
  el("progress-fill").style.width = "0";
  progressTotal = 0;
  if (evtSource) evtSource.close();

  const form = new FormData(event.currentTarget);
  const payload = Object.fromEntries(form.entries());
  payload.duration = payload.duration ? Number(payload.duration) : null;
  payload.segment_seconds = payload.segment_seconds ? Number(payload.segment_seconds) : 20;
  payload.summary_model = payload.summary_model && payload.summary_model.trim() ? payload.summary_model.trim() : null;

  setStatus("建立任務中…", "run");
  let jobId;
  try {
    const res = await fetch("/jobs", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error("HTTP " + res.status);
    jobId = (await res.json()).job_id;
    currentJobId = jobId;
  } catch (err) {
    showError("無法建立任務：" + err.message);
    el("start-btn").disabled = false;
    return;
  }

  evtSource = new EventSource(`/jobs/${jobId}/events`);
  evtSource.onmessage = (e) => handleEvent(jobId, JSON.parse(e.data));
  evtSource.onerror = () => { /* 由 done/error 事件收尾，此處忽略心跳重連 */ };
});

function showError(msg) {
  setStatus("發生錯誤", "err");
  const box = el("error");
  box.textContent = msg;
  box.classList.remove("hidden");
}

function handleEvent(jobId, ev) {
  switch (ev.type) {
    case "status":
      setStatus(ev.message, "run");
      break;
    case "source": {
      const kind = ev.is_live ? "🔴 直播來源" : "🎬 影片來源";
      const dur = ev.duration ? `，長度約 ${fmt(ev.duration)}` : "";
      el("meta").textContent = `${kind}${ev.media_title ? "：" + ev.media_title : ""}${dur}`;
      if (ev.is_live) el("stop-btn").classList.remove("hidden");  // 直播才需要手動停止
      if (ev.max_seconds) {
        progressTotal = ev.max_seconds;
        el("progress-bar").classList.remove("hidden");
        el("progress-text").classList.remove("hidden");
      }
      break;
    }
    case "segment":
      addSegment(ev);
      el("editbar").classList.remove("hidden");  // 串流中即可邊看邊改、隨時儲存
      break;
    case "respeaker":
      respeaker(ev.segments);
      break;
    case "transcript_done":
      setStatus(`逐字稿完成，共 ${ev.count} 段`, "run");
      el("editbar").classList.remove("hidden");  // 可開始校對
      break;
    case "summary": {
      el("tabs").classList.remove("hidden");
      el("panel-summary").classList.remove("hidden");
      el("summary").innerHTML = renderMarkdown(ev.markdown || "");
      const chips = el("chips");
      chips.innerHTML = (ev.moda_mentions || [])
        .map(k => `<span class="chip">${escapeHtml(k)}</span>`).join("");
      break;
    }
    case "summary_error": {
      // 摘要失敗不中斷流程：以黃色提示顯示，逐字稿與 Word 仍會完成
      el("tabs").classList.remove("hidden");
      el("panel-summary").classList.remove("hidden");
      el("summary").innerHTML = `<div style="background:#fef3c7;border:1px solid #fde68a;`
        + `padding:12px;border-radius:8px;color:#92400e">⚠️ ${escapeHtml(ev.message || "摘要失敗")}</div>`;
      break;
    }
    case "done":
      setStatus("✓ 全部完成", "ok");
      if (progressTotal) { el("progress-fill").style.width = "100%"; }
      buildDownloads(jobId, ev);
      el("editbar").classList.remove("hidden");
      el("start-btn").disabled = false;
      el("stop-btn").classList.add("hidden");
      if (evtSource) evtSource.close();
      break;
    case "error":
      showError((ev.message || "未知錯誤") + (ev.detail ? "\n\n" + ev.detail : ""));
      el("start-btn").disabled = false;
      el("stop-btn").classList.add("hidden");
      if (evtSource) evtSource.close();
      break;
  }
}

function buildDownloads(jobId, ev) {
  el("tabs").classList.remove("hidden");
  const box = el("downloads");
  const links = [["report", "📄 Word 報告"], ["transcript", "🧾 逐字稿 JSON"]];
  if (ev.summary) links.push(["summary", "📝 摘要 Markdown"]);
  box.innerHTML = links
    .map(([k, label]) => `<a href="/jobs/${jobId}/download/${k}">${label}</a>`).join("");
}
</script>
</body>
</html>
"""
