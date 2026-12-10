# Backend FastAPI STucil untuk Railway (builder: Dockerfile).
# Railway menyuntikkan PORT; nilai di ENV hanya fallback untuk lokal.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

WORKDIR /app

# Layer dependensi dipisah agar cache build tidak batal saat kode berubah.
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend backend

EXPOSE 8000

# Dijalankan dari /app agar import `backend.*` tetap valid.
CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
