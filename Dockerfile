# Платформа: одно развёртываемое приложение (ТЗ 3.1). Клиент собирается и отдаётся сервером.
FROM node:22-slim AS web
WORKDIR /src
COPY design ./design
COPY descriptions ./descriptions
COPY web ./web
RUN cd web && npm ci && npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY server ./server
RUN pip install --no-cache-dir ./server
COPY descriptions ./descriptions
COPY --from=web /src/web/dist ./web/dist
RUN useradd --system dmd
USER dmd
WORKDIR /app/server
ENV DMD_DESCRIPTIONS_DIR=/app/descriptions
EXPOSE 8000
# При старте: миграции → публикация описаний → приложение. Один процесс на контейнер; масштабирование — числом контейнеров.
CMD ["sh", "-c", "python -m dmd.cli init-db && python -m dmd.cli load-descriptions && uvicorn dmd.main:app --host 0.0.0.0 --port 8000"]
