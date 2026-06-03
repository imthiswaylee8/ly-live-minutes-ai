# 本機端部署用 image：已內含 ffmpeg，啟動即為即時 WebUI
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# ffmpeg 為擷取 / 轉換音訊的必要系統相依
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install .

# Whisper 模型快取與輸出檔掛載點（避免每次重新下載模型）
VOLUME ["/root/.cache/huggingface", "/app/outputs"]

EXPOSE 8000

CMD ["uvicorn", "ly_live_minutes_ai.api:app", "--host", "0.0.0.0", "--port", "8000"]
