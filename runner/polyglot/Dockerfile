# Imagen base reproducible (fijar @sha256:... vía --build-arg PYTHON_BASE_IMAGE en despliegues Cloud Build · E5)
ARG PYTHON_BASE_IMAGE=python:3.13-slim-bookworm
FROM ${PYTHON_BASE_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        ffmpeg \
        nodejs \
        npm \
        sqlite3 \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/or27-tools \
    && /opt/or27-tools/bin/pip install --no-cache-dir \
        pytest==8.3.5 \
        openpyxl==3.1.5 \
        pypdf==5.4.0 \
        pillow==11.1.0 \
        reportlab==4.3.1 \
        python-docx==1.1.2 \
        python-pptx==1.0.2 \
        fastapi==0.115.11 \
        uvicorn==0.34.0 \
        python-multipart==0.0.20 \
        flask==3.1.0 \
        pydantic==2.10.6 \
        sqlalchemy==2.0.38 \
        aiosqlite==0.21.0 \
        httpx==0.28.1 \
        jinja2==3.1.5 \
        pyjwt==2.10.1 \
        bcrypt==4.2.1 \
        uv==0.6.10 \
    && npm install -g tsx@4.19.3 typescript@5.8.2

WORKDIR /opt/or27
COPY app/artefactos.py /opt/or27/app/artefactos.py
COPY app/ejecucion_contratos.py /opt/or27/app/ejecucion_contratos.py
COPY runner/python/ejecutar.py /opt/or27/runner/python/ejecutar.py
COPY runner/python/unittest_runner.py /opt/or27/runner/python/unittest_runner.py
COPY runner/polyglot/supervisor.py /opt/or27/supervisor.py
COPY runner/polyglot/preview_server.py /opt/or27/preview_server.py

ENTRYPOINT ["/opt/or27-tools/bin/python", "-X", "utf8", "-B", "/opt/or27/supervisor.py"]
