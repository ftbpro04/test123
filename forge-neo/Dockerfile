# Only the dashboard, JupyterLab and required Ubuntu libraries are pulled by Vast.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 WORKSPACE=/workspace NEO_PERSIST_ROOT=/workspace/neo-data \
    DASHBOARD_PORT=18080 WEBUI_PORT=7860 JUPYTER_PORT=8888 OMP_NUM_THREADS=2 GRADIO_ANALYTICS_ENABLED=False \
    NVIDIA_VISIBLE_DEVICES=all NVIDIA_DRIVER_CAPABILITIES=compute,utility \
    LD_LIBRARY_PATH=/usr/local/nvidia/lib:/usr/local/nvidia/lib64 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl git openssl tini nginx zstd aria2 ffmpeg libgl1 libglib2.0-0 libgomp1 \
    python3.12 python-is-python3 python3-venv python3-dev gcc g++ libcairo2 libsm6 libxext6 libxrender1 libsndfile1 \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/lab && /opt/lab/bin/python -m pip install --no-cache-dir 'jupyterlab>=4.4,<5' \
    && /opt/lab/bin/python -m jupyterlab --version
WORKDIR /opt/template
COPY *.py *.json gateway.conf ./
RUN python3 -m compileall -q /opt/template
EXPOSE 18080
ENTRYPOINT ["/usr/bin/tini","-g","--","/usr/bin/python3","-u","/opt/template/start.py"]
