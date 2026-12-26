# Reuse the known November build, including its five extension environments.
FROM ghcr.io/ftbpro04/vast-forge-neo@sha256:a665da7e0d77a7d27547977ce9f56523ba679e2c6e7fde0db912498ae4fb74eb
RUN apt-get update && apt-get install -y --no-install-recommends nginx openssl && rm -rf /var/lib/apt/lists/*
ENV GRADIO_ANALYTICS_ENABLED=False PIP_DISABLE_PIP_VERSION_CHECK=1 OMP_NUM_THREADS=2
COPY . /opt/template/
WORKDIR /opt/forge-neo
RUN python -m compileall -q /opt/template && python -c 'import json,subprocess; exts=json.load(open("/opt/template/extensions.json")); assert len(exts)==5 and all(subprocess.check_output(["git","-C","extensions/"+e["name"],"rev-parse","HEAD"],text=True).strip()==e["ref"] for e in exts)'
ENTRYPOINT ["/usr/bin/tini","-g","--","python","-u","/opt/template/start.py"]
