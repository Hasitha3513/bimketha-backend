FROM node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS policy
FROM python:3.14-slim-bookworm@sha256:4d84f2ac464feeb211ba2fdc3e8766446938404b01ab71b16171404119d20b85 AS python
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/srv/.venv/bin:$PATH"

FROM python AS build
RUN pip install --no-cache-dir uv==0.14.0
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache

FROM python
COPY --from=policy /usr/local/bin/node /usr/local/bin/node
COPY --from=build /srv/.venv .venv
COPY app app
COPY migrations migrations
COPY alembic.ini deploy/entrypoint.sh ./
USER 10001:10001
RUN node --version && python -c 'from app.features.health.service import rules_ready; assert rules_ready()'
ENTRYPOINT ["sh","/srv/entrypoint.sh"]
CMD ["uvicorn","app.main:create_app","--factory","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
