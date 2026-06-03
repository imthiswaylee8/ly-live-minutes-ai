# ly-live-minutes-ai

針對中華民國立法院 IVOD / 國會頻道直播設計的開源版直播會議記錄摘要 AI 助理。

這個專案重製自「直播轉錄 + 會議摘要」的開源工作流概念，功能取向接近 OpenTransLive 的直播轉錄能力，但加入台灣立法院會議、數位發展部相關議題追蹤，以及 Word 報告輸出的需求。

## 功能

- 從立法院直播頁、國會頻道頁、HLS/m3u8 或一般影音 URL 擷取音訊。
- 使用 faster-whisper 產生繁體中文逐字稿。
- 使用 Ollama 或 OpenAI API 綜整摘要、會議紀錄、決議與後續追蹤事項。
- 針對數位發展部、資安、AI、個資、數位服務、通訊傳播等關鍵議題標記重點。
- 匯出 `.docx` Word 檔，方便人工修改後提報。
- 提供 CLI 與 FastAPI API，便於之後加 Web UI 或排程。

## 快速開始

### 1. 安裝系統工具

請先安裝 `ffmpeg`。Windows 可用 winget：

```powershell
winget install Gyan.FFmpeg
```

### 2. 建立 Python 環境

```powershell
cd C:\Users\lee8\Documents\Codex\ly-live-minutes-ai
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]
```

### 3. 一次完成直播錄音、轉錄、摘要與 Word 報告

```powershell
ly-minutes run `
  --url "https://ivod.ly.gov.tw/" `
  --title "立法院數發部相關會議" `
  --duration 600 `
  --model small `
  --summarizer ollama `
  --output outputs/demo
```

`--duration` 單位為秒。正式使用時可拉長，例如 7200 代表錄 2 小時。

### 4. 使用 OpenAI 摘要

```powershell
$env:OPENAI_API_KEY="你的 API key"
ly-minutes summarize `
  --transcript outputs/demo/transcript.json `
  --summarizer openai `
  --output outputs/demo
```

### 5. 啟動 API

```powershell
uvicorn ly_live_minutes_ai.api:app --reload
```

API 文件：

```text
http://127.0.0.1:8000/docs
```

## 輸出

每次任務會產生：

- `audio.wav`：直播音訊
- `transcript.json`：逐字稿片段與時間碼
- `summary.md`：中文會議摘要
- `report.docx`：可修改的 Word 報告

## 建議開源基礎

若要往完整 Web UI 發展，可參考：

- OpenTransLive：直播轉錄與即時字幕方向。
- Meetily / OpenWhispr：桌面會議助理與本機轉錄方向。
- Millet：系統音訊擷取與會議摘要方向。

本專案沒有複製上述專案程式碼，而是用相同需求類型重製一個更貼近立法院直播與政策追蹤報告的版本。

## 法務與使用提醒

請確認直播內容使用符合立法院網站、國會頻道或其他來源的使用條款。AI 逐字稿與摘要可能有錯字或漏聽，正式報告送出前仍應人工校對。
