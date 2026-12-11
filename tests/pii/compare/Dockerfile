# Build context: repo root (run.sh). One stage, because no step needs a compiler or curl and a second stage copies GBs.
FROM python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f
RUN python -m venv /opt/venv && useradd --uid 10001 --user-group --no-create-home app
ENV PATH=/opt/venv/bin:$PATH PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY tests/pii/compare/requirements.lock /tmp/requirements.lock
RUN pip install --require-hashes -r /tmp/requirements.lock && rm /tmp/requirements.lock
COPY tests/pii/compare/requirements-helsinki.lock /tmp/requirements-helsinki.lock
RUN python -m venv /opt/helsinki \
    && /opt/helsinki/bin/pip install --require-hashes -r /tmp/requirements-helsinki.lock \
    && rm /tmp/requirements-helsinki.lock
COPY tests/pii/compare/fetch.py tests/pii/compare/models.json /tmp/fetch/
RUN python -I /tmp/fetch/fetch.py /tmp/fetch/models.json /models \
    && pip install --no-deps --no-build-isolation /models/opf/opf.tar.gz \
    && /opt/helsinki/bin/pip install --no-deps /models/spacy-models/*.whl \
    && mkdir /opt/helsinki-src && tar -xzf /models/helsinki/helsinki.tar.gz -C /opt/helsinki-src --strip-components=1 \
    && /opt/helsinki/bin/pip install --no-deps --no-build-isolation /opt/helsinki-src/custom_spacy_model \
    && echo /opt/helsinki-src > /opt/helsinki/lib/python3.12/site-packages/helsinki-src.pth \
    && rm -rf /tmp/fetch /models/opf /models/helsinki /models/spacy-models
WORKDIR /opt/helsinki-src/train_custom_spacy_model
RUN mkdir logs && start=$(date +%s) \
    && DISABLE_GPU=1 /opt/helsinki/bin/python main_train.py --seed 78608831 \
    && echo "training seconds: $(($(date +%s) - start))" \
    && cp template_meta_spacy_fi_lg.json ../custom_spacy_model/fi_datahel_spacy-0.0.3/meta.json \
    && cp template_config_spacy_fi_lg.cfg ../custom_spacy_model/fi_datahel_spacy-0.0.3/config.cfg \
    && cd ../custom_spacy_model && find fi_datahel_spacy-0.0.3 -type f | sort | xargs sha256sum
COPY tests/pii/harness.py tests/pii/redact.py /srv/pii/
COPY tests/pii/compare/detect.py /srv/pii/compare/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TIKTOKEN_CACHE_DIR=/models/tiktoken
WORKDIR /srv/pii/compare
USER app
CMD ["python", "-I", "detect.py", "--self-test"]
