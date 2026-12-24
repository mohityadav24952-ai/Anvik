FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOST=0.0.0.0
COPY backend/pyproject.toml backend/
COPY backend/nidanix backend/nidanix
COPY shop shop
RUN pip install --no-cache-dir -e backend
COPY backend backend
RUN useradd --create-home app
USER app
WORKDIR /app/backend
# Migrations run first. If they fail, the old version stays online.
CMD ["sh", "-c", "python -m alembic upgrade head && exec python -m nidanix"]
