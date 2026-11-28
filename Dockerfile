FROM python:3.10-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Hugging Face Spaces compatibility: user 1000 permissions
RUN useradd -m -u 1000 user && chown -R user:user /app
USER user

ENV PORT=7860
ENV START_BOT=1
EXPOSE 7860

CMD ["python", "bot.py"]
