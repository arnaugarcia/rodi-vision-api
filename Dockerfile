FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Runtime: Tesseract OCR. Build deps removed after pip install.
RUN apk add --no-cache \
        tesseract-ocr \
        tesseract-ocr-data-eng \
        libstdc++

COPY requirements.txt .
RUN apk add --no-cache --virtual .build-deps \
        gcc \
        musl-dev \
        linux-headers \
    && pip install --no-cache-dir -r requirements.txt \
    && apk del .build-deps

COPY app ./app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
