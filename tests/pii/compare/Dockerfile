# Build context: repo root (run.sh). One stage, because no step needs a compiler or curl and a second stage copies GBs.
FROM python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f
RUN python -m venv /opt/venv && useradd --uid 10001 --user-group --no-create-home app
ENV PATH=/opt/venv/bin:$PATH PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY tests/pii/compare/requirements.lock /tmp/requirements.lock
RUN pip install --require-hashes -r /tmp/requirements.lock && rm /tmp/requirements.lock
COPY tests/pii/compare/fetch.py tests/pii/compare/models.json /tmp/fetch/
RUN python -I /tmp/fetch/fetch.py /tmp/fetch/models.json /models \
    && pip install --no-deps --no-build-isolation /models/opf/opf.tar.gz \
    && rm -rf /tmp/fetch /models/opf
COPY tests/pii/harness.py tests/pii/redact.py /srv/pii/
COPY tests/pii/compare/detect.py /srv/pii/compare/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TIKTOKEN_CACHE_DIR=/models/tiktoken
WORKDIR /srv/pii/compare
USER app
CMD ["python", "-I", "detect.py", "--self-test"]
