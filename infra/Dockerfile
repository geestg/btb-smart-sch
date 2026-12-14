FROM python:3.14.10-slim-bookworm@sha256:3fe1a0b6c2d6b2ebb572906cdabeca75aeb558c0c17db5ffefbcf8094871c32b
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.lock /tmp/requirements.lock
RUN python -m pip install --no-cache-dir --require-hashes -r /tmp/requirements.lock \
    && python -m pip check \
    && groupadd --gid 10001 school \
    && useradd --uid 10001 --gid school --no-create-home school \
    && mkdir -p /var/lib/btb/private \
    && chown -R school:school /var/lib/btb
COPY --chown=school:school app/ /app/
USER school
EXPOSE 8000
# Local development only; --insecure serves framework static assets with DEBUG=false.
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000", "--noreload", "--insecure"]
