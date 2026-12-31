FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl git ca-certificates tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-production.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c requirements-production.txt

COPY . .

# Hugging Face Spaces compatibility: non-root uid 1000 & writable DATA_DIR
RUN useradd -m -u 1000 user \
    && mkdir -p /app/bot_data /app/.cache \
    && chown -R user:user /app
USER user

ENV PYTHONUNBUFFERED=1
ENV PORT=7860
ENV START_BOT=1
ENV DATA_DIR=/app/bot_data
EXPOSE 7860

CMD ["python", "-u", "bot.py"]
