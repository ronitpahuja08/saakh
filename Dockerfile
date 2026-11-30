FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    DATA_DIR=/data

WORKDIR /srv

COPY requirements.txt pytest.ini ./
RUN pip install --timeout 60 --retries 5 -r requirements.txt

COPY app/ app/
COPY demo/ demo/
COPY tests/ tests/
COPY docs/ docs/

# /data holds sessions and audio; world-writable so any --user works.
RUN mkdir -p /data && chmod 777 /data

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/status' % os.environ.get('PORT','8000'), timeout=3)" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
