# Only the dashboard, JupyterLab and required Ubuntu libraries are pulled by Vast.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 WORKSPACE=/workspace NEO_PERSIST_ROOT=/workspace/neo-data \
    DASHBOARD_PORT=18080 WEBUI_PORT=7860 JUPYTER_PORT=8888 OMP_NUM_THREADS=2 GRADIO_ANALYTICS_ENABLED=False \
    NVIDIA_VISIBLE_DEVICES=all NVIDIA_DRIVER_CAPABILITIES=compute,utility \
    LD_LIBRARY_PATH=/usr/local/nvidia/lib:/usr/local/nvidia/lib64 PIP_DISABLE_PIP_VERSION_CHECK=1
# A failed Docker pull retries the affected layer. Keep heavy dependencies
# separate and keep the apt index out of every layer.
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends ca-certificates curl openssl tini nginx zstd
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends git
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends aria2 libglib2.0-0 libgomp1
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends python3.12 python-is-python3 python3-venv
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends python3-dev libc6-dev
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends cpp binutils
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends libgcc-13-dev
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends gcc
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends g++
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends libllvm20
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends mesa-libgallium libgl1 libcairo2 libsm6 libxext6 libxrender1 libsndfile1
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends libcodec2-1.2 libflite1
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends libavcodec60
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update -qq && apt-get install -y --no-install-recommends ffmpeg

RUN python3 -m venv /opt/lab && /opt/lab/bin/pip install --no-cache-dir --no-compile ipykernel==7.4.0
RUN /opt/lab/bin/pip install --no-cache-dir --no-compile jupyterlab-server==2.29.0
RUN /opt/lab/bin/pip install --no-cache-dir --no-compile jupyterlab==4.7.0 && /opt/lab/bin/pip check
RUN /opt/lab/bin/python -m jupyterlab --version
WORKDIR /opt/template
COPY *.py *.json gateway.conf ./
RUN python3 -m compileall -q /opt/template
EXPOSE 18080
ENTRYPOINT ["/usr/bin/tini","-g","--","/usr/bin/python3","-u","/opt/template/start.py"]
