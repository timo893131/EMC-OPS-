# ---- build stage: resolve pinned dependencies into a virtualenv ----------------------
ARG PYTHON_IMAGE=python:3.12-slim
FROM ${PYTHON_IMAGE} AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY requirements.lock ./
RUN pip install -r requirements.lock
COPY pyproject.toml README.md ./
COPY emc_labops ./emc_labops
RUN pip install --no-deps . && python -m compileall -q /opt/venv

# ---- runtime stage: no compilers, non-root user ------------------------------------
FROM ${PYTHON_IMAGE} AS runtime
# Pango/HarfBuzz for WeasyPrint PDF; a CJK font for the Chinese notes in reports
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core fonts-wqy-zenhei \
 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 labops && mkdir -p /data && chown labops:labops /data
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY limits ./limits
COPY config.yaml ./
COPY knowledge ./knowledge
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    EMC_LABOPS_DATABASE_URL=sqlite:////data/emc_labops.db \
    EMC_LABOPS_LIMITS_DIR=/app/limits \
    EMC_LABOPS_KNOWLEDGE_DIR=/app/knowledge \
    EMC_LABOPS_EMBEDDING_MODEL_DIR=/app/models/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q \
    EMC_LABOPS_SEED_DEMO=true
USER labops
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"
CMD ["emc-labops", "serve", "--host", "0.0.0.0", "--port", "8000", "--demo-dir", "/data/demo"]
