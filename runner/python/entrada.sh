#!/bin/bash
set -euo pipefail
mkdir -p /workspace /output /tmp
chown 65534:65534 /workspace /output
chmod 1777 /tmp
exec prlimit --nproc=64:64 --fsize=4194304:4194304 --cpu=90:90 \
  setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs \
  --inh-caps=-all --ambient-caps=-all --bounding-set=-all \
  python /opt/or27/ejecutar.py "$@"
