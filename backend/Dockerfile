FROM python:3.12-slim
WORKDIR /app
COPY backend/pyproject.toml .
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini .
COPY config/catalogue ./config/catalogue
COPY config/ai ./config/ai
RUN pip install --no-cache-dir .
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
