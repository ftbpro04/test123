# Vast.ai template settings

## Recommended settings

- **Template name:** MiniMax H3 - Dashboard
- **Image:** `ghcr.io/YOUR_GITHUB_USERNAME/vast-minimax-h3:latest`
- **Launch mode:** `docker ENTRYPOINT`
- **Ports:** `8080/tcp`, `8188/tcp`, `8888/tcp`
- **Container disk:** 35-50 GB
- **Recommended volume:** 180-250 GB
- **Volume mount/install path:** `/workspace`
- **Visibility:** Private while testing

Use Docker create/run options:

```text
-p 8080:8080 -p 8188:8188 -p 8888:8888
```

Vast maps these container ports to available public ports. Port `8080` is the landing/control panel; from there the **Open ComfyUI** and **Open JupyterLab** buttons use the `VAST_TCP_PORT_8188` and `VAST_TCP_PORT_8888` mappings automatically.

Do **not** select Vast's "Jupyter + SSH" launch mode. This image starts its own dashboard, ComfyUI and JupyterLab.

## Suggested environment variables

```text
MINIMAX_PROFILE=full
DOWNLOAD_MODELS=1
MODEL_DOWNLOAD_WORKERS=2
ENABLE_DASHBOARD=1
DASHBOARD_PORT=8080
ENABLE_JUPYTER=1
COMFY_PORT=8188
JUPYTER_PORT=8888
```

Optional but recommended for an internet-exposed instance:

```text
DASHBOARD_PASSWORD=choose-a-password
```

If set, the dashboard uses browser Basic Auth with username `minimax`.

Put `HF_TOKEN` in Vast **Account Settings -> Environment Variables**, not in a public/shared template.

## How you use it

1. Start the Vast instance.
2. Open the web UI for container port **8080** from Vast's instance/port controls.
3. The MiniMax H3 Control Panel appears.
4. Click **Open ComfyUI** or **Open JupyterLab**.
5. Model download state, GPU/VRAM, disk usage and live logs remain visible on the same page.


## Advanced reference workflow (December 1, 2026)

Image: `ghcr.io/ftbpro04/vast-minimax-h3:h3-advanced-ref-v1c-20261201`

Workflow: `H3_Turbo_2Pass_ErosMax_v1_Ref_advanced_v1c.json` in ComfyUI's workflow browser.
Startup seeds this file without overwriting existing workflows. Downloads include the
activation-learned ref2va H3 model, learned compact W4/W6 text encoder, MT INT8 video
VAE, audio VAE, TA preview decoder, and both 2D/3D latent upscalers. Required new
weights add approximately 38.6 GB to the existing default model set; leave additional
room for the container, caches, inputs and generated videos.

Use `DOWNLOAD_MODELS=1` and the default `MINIMAX_PROFILE=full`. Wait until the
model download panel is ready before queueing. `UPDATE_COMFYUI=0` uses the
build-checked core; automatic updates are now opt-in. The template backs up curated
node packs once when upgrading an existing persistent workspace.

RefMod nodes are installed; place your own optional RefMods in
`/workspace/ComfyUI/models/refmods/`. Optional LoRA rows remain disabled and are not
part of this workflow's required downloads. Upload your own image/audio/video
references before enabling their loaders. The original workflow defaults to text-to-video.
The existing PRISM auto-prompt workflow is retained separately.

The build checks backend node registration on CPU. Actual generation and NVIDIA RTX
video processing require a supported NVIDIA GPU and host driver; CPU checks do not
validate GPU inference or guarantee a particular duration/resolution fits VRAM.
