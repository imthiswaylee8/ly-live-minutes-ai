from __future__ import annotations

import os
from dataclasses import dataclass

import requests

from .models import Transcript


MODA_KEYWORDS = [
    "數位發展部",
    "數發部",
    "MODA",
    "資通安全",
    "資安",
    "個資",
    "個人資料",
    "AI",
    "人工智慧",
    "詐騙",
    "打詐",
    "通訊傳播",
    "電信",
    "5G",
    "雲端",
    "資料治理",
    "開放資料",
    "數位服務",
    "數位身分",
    "電子簽章",
    "網路治理",
]


@dataclass
class SummaryResult:
    markdown: str
    moda_mentions: list[str]


def find_moda_mentions(text: str) -> list[str]:
    return [keyword for keyword in MODA_KEYWORDS if keyword.lower() in text.lower()]


def build_summary_prompt(transcript: Transcript) -> str:
    mentions = ", ".join(find_moda_mentions(transcript.text())) or "未偵測到明確關鍵字"
    return f"""
你是熟悉中華民國立法院議事、政策幕僚作業與數位發展部業務的會議紀錄助理。
請根據以下逐字稿，使用繁體中文整理可供提交的會議紀錄。

會議標題：{transcript.title}
來源：{transcript.source_url or "未提供"}
已偵測到的數發部相關關鍵字：{mentions}

請輸出 Markdown，包含以下段落：
1. 會議基本資料
2. 會議摘要，限 5 到 8 點
3. 數發部相關重點，包含被質詢、承諾、預算、法案、政策或風險
4. 重要發言與時間碼
5. 決議、共識或待確認事項
6. 後續追蹤事項，請用表格欄位：項次、事項、負責單位、期限、風險等級、備註
7. 需要人工校對的疑點

逐字稿：
{transcript.text()}
""".strip()


def summarize_with_ollama(
    transcript: Transcript,
    model: str = "llama3.1",
    base_url: str | None = None,
) -> SummaryResult:
    prompt = build_summary_prompt(transcript)
    endpoint = base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    response = requests.post(
        f"{endpoint.rstrip('/')}/api/generate",
        json={"model": model, "prompt": prompt, "stream": False},
        timeout=600,
    )
    response.raise_for_status()
    markdown = response.json().get("response", "").strip()
    return SummaryResult(markdown=markdown, moda_mentions=find_moda_mentions(transcript.text()))


def summarize_with_openai(transcript: Transcript, model: str = "gpt-4.1-mini") -> SummaryResult:
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("Install openai to use the OpenAI summarizer.") from exc

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set.")

    client = OpenAI()
    response = client.responses.create(
        model=model,
        input=build_summary_prompt(transcript),
    )
    return SummaryResult(markdown=response.output_text.strip(), moda_mentions=find_moda_mentions(transcript.text()))


def summarize(
    transcript: Transcript,
    provider: str = "ollama",
    model: str | None = None,
) -> SummaryResult:
    if provider == "ollama":
        return summarize_with_ollama(transcript, model=model or "llama3.1")
    if provider == "openai":
        return summarize_with_openai(transcript, model=model or "gpt-4.1-mini")
    raise ValueError(f"Unsupported summarizer provider: {provider}")
