FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    wget \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install --no-cache-dir . && \
    playwright install --with-deps chromium

COPY src/ src/
COPY prompts/ prompts/

RUN mkdir -p data

ENV PYTHONUNBUFFERED=1
# 기본 모드: used_goods (중고거래)
# 변경: docker run -e BOT_MODE=job_posting ...
ENV BOT_MODE=used_goods

CMD ["python", "-m", "src.main"]
