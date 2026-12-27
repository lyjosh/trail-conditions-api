FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m pip install --no-cache-dir --upgrade "pip>=26.2,<27" \
    && python -m pip install --no-cache-dir .

COPY alembic.ini ./
COPY migrations ./migrations

FROM base AS test
RUN python -m pip install --no-cache-dir '.[dev,geo]'
COPY tests ./tests
USER 10001:10001
CMD ["python", "-m", "pytest", "-q"]

FROM base AS runtime
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "trail_conditions.main:app", "--host", "0.0.0.0", "--no-access-log"]
