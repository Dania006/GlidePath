FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml ./
COPY glidepath glidepath
COPY migrations migrations
COPY alembic.ini ./
RUN pip install --no-cache-dir '.[analysis]' && useradd --system app
USER app
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn glidepath.api:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
