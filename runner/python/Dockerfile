FROM python:3.13-slim@sha256:e123d49d13f666b842ae2b925bf30703910481c67c89edc0a6b42e09d2b2168d

COPY runner/python/requirements-tools.txt /tmp/requirements-tools.txt
RUN python -m pip install --no-cache-dir --require-hashes --no-deps -r /tmp/requirements-tools.txt \
    && rm /tmp/requirements-tools.txt \
    && uv --version

COPY runner/python/ejecutar.py runner/python/unittest_runner.py runner/python/resolver.py app/ejecucion_contratos.py runner/python/entrada.sh /opt/or27/
RUN chmod 0555 /opt/or27/ejecutar.py /opt/or27/unittest_runner.py /opt/or27/resolver.py /opt/or27/ejecucion_contratos.py \
    && chmod 0555 /opt/or27/entrada.sh \
    && mkdir -p /workspace /output /tmp

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
ENTRYPOINT ["/opt/or27/entrada.sh"]
