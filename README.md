# ly-live-minutes-ai

針對中華民國立法院 IVOD / 國會頻道直播設計的開源版直播會議記錄摘要 AI 助理。

這個專案重製自「直播轉錄 + 會議摘要」的開源工作流概念，功能取向接近 OpenTransLive 的直播轉錄能力，但加入台灣立法院會議、數位發展部相關議題追蹤，以及 Word 報告輸出的需求。

## 功能

- 從立法院直播頁、國會頻道頁、HLS/m3u8 或**一般 YouTube 影片** URL 擷取音訊（自動分辨直播與一般影片）。
- **IVOD 會議搜尋**：在 WebUI 輸入關鍵字/委員/議題，直接從立法院 IVOD 找到會議並一鍵帶入。
- 使用 faster-whisper 產生繁體中文逐字稿。
- **即時 WebUI**：貼上連結就開始，逐字稿逐段即時浮現，含時間碼、發言者標記與**進度條**。
- **逐字稿即時校對**：直接在畫面上修改文字/發言者，一鍵儲存並更新逐字稿與 Word。
- 發言者標記支援「停頓估計」（免額外安裝）或 pyannote 真辨識（選用）。
- 使用 Ollama 或 OpenAI API 綜整摘要、會議紀錄、決議與後續追蹤事項。
- 針對數位發展部、資安、AI、個資、數位服務、通訊傳播等關鍵議題標記重點。
- 匯出 `.docx` Word 檔，方便人工修改後提報。
- 提供 CLI 與 FastAPI API，方便排程或整合。

## 📦 系統需求與必裝項目（本機安裝重點）

本工具在**本機端**執行，除了 Python 套件外，還需要以下外部軟體與模型，缺一不可：

| 項目 | 是否必裝 | 用途 | 安裝方式 |
|------|:--:|------|----------|
| **Python 3.10+** | ✅ 必裝 | 執行環境 | <https://www.python.org/> |
| **ffmpeg** | ✅ 必裝 | 擷取直播 / 下載並轉換音訊 | Windows：`winget install Gyan.FFmpeg`；macOS：`brew install ffmpeg`；Linux：`apt install ffmpeg` |
| **Python 套件**（含 **faster-whisper**） | ✅ 必裝 | 逐字稿引擎（CTranslate2，**不需 PyTorch**） | `pip install -e .` |
| **Whisper 模型權重** | ✅ 必裝（**首次自動下載**） | 語音轉文字模型 | 第一次轉錄時自動下載並快取，見下表 |
| **摘要服務**（Ollama 或 OpenAI） | ⬜ 選用 | 產生 AI 會議紀錄摘要 | Ollama：<https://ollama.com>；OpenAI：設定 `OPENAI_API_KEY` |
| **pyannote.audio** | ⬜ 選用 | 真實發言者辨識 | `pip install -e .[diarize]` + 設定 `HUGGINGFACE_TOKEN`（會額外安裝 PyTorch，檔案較大） |

> ⚠️ **ffmpeg 裝完要重開終端機**：winget 安裝後 PATH 變更需重新啟動命令視窗（或重開機）才生效，否則會出現 `ffmpeg was not found`。

### Whisper 模型大小（首次自動下載，之後離線可用）

| 模型 | 下載大小（約） | 速度 | 準確度 | 建議 |
|------|:--:|:--:|:--:|------|
| `small` | ~460 MB | 快 | 中 | **預設，一般 CPU 機器建議** |
| `medium` | ~1.5 GB | 中 | 高 | 重視準確度、機器較好時 |
| `large-v3` | ~3 GB | 慢 | 最高 | 有 GPU 或可接受較長等待 |

- 模型會快取在使用者目錄（`~/.cache/huggingface`，Windows 為 `%USERPROFILE%\.cache\huggingface`）。
- **第一次轉錄**會卡在「開始逐字稿轉錄」一段時間（正在下載模型，不是當機）；下載完成後即逐段顯示，**之後同一模型完全離線可用**。

## 🌐 即時 WebUI（推薦）

```powershell
ly-minutes serve
# 或開發時自動重載：
# ly-minutes serve --reload
```

開啟瀏覽器到 <http://127.0.0.1:8000>，貼上直播或 YouTube 連結，畫面就會：

1. 解析連結並擷取音訊（直播錄製指定秒數；一般影片整段下載）。
2. **逐字稿逐段即時顯示**，每段帶時間碼與發言者標籤（不同發言者不同顏色）。
3. 轉錄完成後自動彙整會議紀錄摘要，並標出數發部相關關鍵字。
4. 提供 Word 報告、逐字稿 JSON、摘要 Markdown 下載。

> 發言者「停頓估計」是依停頓自動分段的**估計值**，非真實身分辨識；需要精準辨識請改用 pyannote
> （`pip install -e .[diarize]`，並設定 `HUGGINGFACE_TOKEN`，UI 發言者選「pyannote 真辨識」）。

## 🐳 用 Docker 一鍵部署（最省事）

已內含 ffmpeg，並附本機 Ollama 摘要服務：

```bash
docker compose up -d
# 首次拉摘要模型（選用）：
docker compose exec ollama ollama pull llama3.1
```

開啟 <http://localhost:8000> 即可。模型權重與產出檔以 volume 留存，重啟不必重新下載。

> 只要 WebUI、不要 Ollama：`docker build -t ly-minutes . && docker run -p 8000:8000 ly-minutes`，摘要選「只要逐字稿」。

## 快速開始（原生安裝）

### 1. 安裝系統工具（ffmpeg）

```powershell
winget install Gyan.FFmpeg   # 裝完請「重開終端機」讓 PATH 生效
```

詳見上方 [系統需求與必裝項目](#-系統需求與必裝項目本機安裝重點)。

### 2. 建立 Python 環境

```powershell
cd C:\Users\lee8\Documents\Codex\ly-live-minutes-ai
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]   # 只要執行不開發可用 pip install -e .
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

### 5. 啟動 API / WebUI

```powershell
ly-minutes serve
# 等同 uvicorn ly_live_minutes_ai.api:app
```

- WebUI：<http://127.0.0.1:8000/>
- API 文件：<http://127.0.0.1:8000/docs>

主要端點：

| 方法 | 路徑 | 說明 |
|------|------|------|
| POST | `/jobs` | 建立轉錄任務，回傳 `job_id` |
| GET | `/jobs/{id}/events` | Server-Sent Events 即時串流（狀態、逐字稿片段、摘要、完成） |
| POST | `/jobs/{id}/stop` | 停止進行中的直播轉錄 |
| POST | `/jobs/{id}/transcript` | 儲存逐字稿校對，重寫逐字稿與 Word |
| GET | `/jobs/{id}/download/{report\|transcript\|summary}` | 下載產出檔 |
| GET | `/ivod/search?q=關鍵字` | 搜尋立法院 IVOD 會議 |

## ⚙️ 本機端最佳化與離線運作

針對本機（尤其是無 GPU 的一般筆電 / 桌機）應用，已做以下優化：

- **模型快取常駐**：Whisper 模型載入後常駐記憶體，同一伺服器多次轉錄**不再重複載入**，第二次起立即開始。
- **自動挑選最省資源的運算精度**：偵測不到 GPU 時自動使用 CPU + `int8`（速度快、記憶體低）；有 GPU 則用 `float16`。
- **轉錄序列化**：同時只跑一個轉錄任務，其餘自動排隊，避免多任務同時載入模型把本機記憶體吃爆。
- **預設只綁 `127.0.0.1`**：不對外開放，會議內容留在本機，符合隱私需求。

### 完全離線運作

完成首次設定後，可在**無網路**環境使用（適合敏感會議）：

1. 先在有網路時跑一次，讓 Whisper 模型權重下載並快取。
2. 音訊來源改用**本機檔案 / 區網串流**（一般 YouTube 連結仍需網路）。
3. 摘要服務選 **Ollama（本機）** 或 **「只要逐字稿，不摘要」**；避免用需連外的 OpenAI。

如此逐字稿與摘要全程不出本機。

## 輸出

每次任務會產生（WebUI 任務位於 `outputs/web/<job_id>/`）：

- `audio.wav`：擷取的音訊（檔案較大，會由保留政策自動清理）
- `transcript.json`：逐字稿片段、時間碼與發言者
- `summary.md`：中文會議摘要（未啟用摘要時不產生）
- `report.docx`：可修改的 Word 報告

### 自動清理（保留政策）

WebUI 每次建立新任務時，會自動刪除 `outputs/web/` 下**超過 72 小時**的舊任務目錄，
但一律保留**最近 20 筆**與進行中的任務。可用環境變數調整：

```bash
LY_MINUTES_RETENTION_HOURS=168   # 保留 7 天；設 0 完全停用自動清理
LY_MINUTES_KEEP_LAST=50          # 無論多舊，一律保留最近 50 筆
```

也可以手動清理（`--dry-run` 先預覽會刪哪些）：

```bash
ly-minutes cleanup --dir outputs/web --max-age-hours 72 --keep-last 20 --dry-run
ly-minutes cleanup --dir outputs/web --max-age-hours 72 --keep-last 20
```

## 建議開源基礎

若要往完整 Web UI 發展，可參考：

- OpenTransLive：直播轉錄與即時字幕方向。
- Meetily / OpenWhispr：桌面會議助理與本機轉錄方向。
- Millet：系統音訊擷取與會議摘要方向。

本專案沒有複製上述專案程式碼，而是用相同需求類型重製一個更貼近立法院直播與政策追蹤報告的版本。

## 法務與使用提醒

請確認直播內容使用符合立法院網站、國會頻道或其他來源的使用條款。AI 逐字稿與摘要可能有錯字或漏聽，正式報告送出前仍應人工校對。
