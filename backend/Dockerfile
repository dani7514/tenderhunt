FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml ./
COPY tenderhunt ./tenderhunt
RUN pip install --no-cache-dir . && useradd --create-home app
COPY scripts ./scripts

# No disk is written: everything lives in Postgres, so the app can run as a normal user.
USER app
EXPOSE 8000
# Hosts such as Render set PORT; locally it is 8000.
CMD ["sh", "-c", "uvicorn tenderhunt.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
