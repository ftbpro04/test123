# Forge Neo — Anima + Jupyter v3

## V3.1 storage fix

Use the explicit tag below to avoid cached v3 images. The build now stages the bundled directories before deployment. Startup creates links to your persistent files without renaming image directories. This fixes the Errno 18 crash on hosts with separate filesystems. An unrelated storage failure leaves the dashboard and Jupyter running so you can correct the mount and retry.

## Install on Vast

The easiest upgrade is to **duplicate your v2 template** in My Templates. Keep it private. Change the following fields and keep your existing private `CIVITAI_API_KEY` variable. The Windows installer in this folder is an alternative if you prefer creating a new private template through the Vast API.

| Field | Value |
| --- | --- |
| Image | `ghcr.io/ftbpro04/vast-forge-neo:anima-v3.1-amd64` |
| Launch | Docker ENTRYPOINT |
| Docker port options | `-p 18080:18080` |
| Command, on-start, arguments | Leave empty |
| Recommended storage | 80 GB or more. Reuse your /workspace volume to preserve downloads |
| Host | One NVIDIA GPU, CUDA maximum 13.0 or newer. Start with 24 GB VRAM |
| Secrets | `CIVITAI_API_KEY` or `CIVITAI_TOKEN` for Civitai. `HF_TOKEN` is optional |

Do not add a dashboard password or expose 7860 and 8888. Remove old startup overrides. Save as a new private template. A running v2 container keeps its old image. Start a new instance with v3 when ready. Keep your previous instance or back up /workspace until you have verified the replacement.

### Windows option

Download this folder and extract it. Run **Install-Vast.cmd** on Windows. It calls the official Vast template endpoint once. Enter your Vast API key locally, then optionally supply a Civitai key for the private template. If you skip it, supply the Civitai variable privately before launch. Never make a template containing keys public. The installer creates a template only. It does not rent a machine. If Windows blocks the script, use the manual fields above.

## Open both apps

1. Open **Instance logs** in Vast and find **Private dashboard**. Open the full HTTPS link, including its random path. Opening the port without the link returns 403 by design.
2. The instance generates a self-signed certificate. Compare the browser certificate's SHA-256 fingerprint with the one in your private Vast logs before accepting it. Stop if they differ.
3. Click **Open Forge Neo** or **Open JupyterLab**. Neither app prompts for a password. A new instance start generates a fresh link. Keep the URL and raw instance logs private. Anyone with the link can execute code in your instance. Use a separate browser profile for the instance, especially on a shared host.

## What installs

The image inherits the five installed extensions at the commits in [extensions.json](extensions.json). It checks their Git revisions during the build. The extensions are Civitai Browser Neo, Dynamic Prompts, Tag Autocomplete, Infinite Image Browsing and ADetailer Neo. Forge includes Hires. fix. Code is kept in the image to avoid mixing old extension files into the new installation. Old extension directories on the volume remain untouched except for the shared wildcards directory. Extra extensions installed manually in v2 are not auto-loaded.

The first start creates these blank files only if missing. Edit them in JupyterLab under **neo-data → extensions → sd-dynamic-prompts → wildcards**. Forge sees the same folder at `/opt/forge-neo/extensions/sd-dynamic-prompts/wildcards`.

| Filename | Prompt |
| --- | --- |
| POSES.txt | `__POSES__` |
| INTERCHANGE.txt | `__INTERCHANGE__` |
| EXTRA.txt | `__EXTRA__` |

Add one choice per line before using a wildcard. Your changes survive restarts on the same volume.

### Nine automatic downloads

| Purpose | Files or model versions |
| --- | --- |
| Checkpoints | [FN Moment Anima Turbo](https://civitai.com/models/2733842), [Nova 3DCG AM](https://civitai.com/models/2678095?modelVersionId=3370060) |
| LoRAs | [AIPlumpArt Style Anima](https://civitai.com/models/2507594), [General Butch GB Style Anima](https://civitai.com/models/2715148?modelVersionId=3050606), [Breast Size Slider](https://civitai.com/models/2692638?modelVersionId=3144574) |
| Encoder and VAE | qwen_3_06b_base.safetensors and qwen_image_vae.safetensors |
| Upscalers | 4x-AnimeSharp.pth and 4x-UltraSharp.pth |

See [models.json](models.json) for exact destinations, IDs and checksums. FN Moment and AIPlumpArt use the first available Anima version, cached on disk. To pin them, set ANIMA_VERSION_ID or LORA_VERSION_ID. The LoRAs install without applying a weight to every image. Trigger words are under neo-data/metadata. Civitai Browser may need its own API key in its settings.

Three transfer workers start automatically. Once a checkpoint, the text encoder and the VAE are available, Forge can launch while extras finish. The UI can also open after a three-minute wait or a failed download pass. Wait for **9 of 9** before checking all assets. If a late download is missing from the selectors, click **Restart Forge** after the queue finishes. This interrupts any running generation.

## Recovery

- Use **Retry downloads** after a temporary failure. Validated files are reused. Set NEO_RECHECK=1 to force integrity checks on restart. Interrupted downloads resume when the server supports ranges.
- HTTP 401 or 403 means to check the key, account access and model availability. HTTP 451 indicates a legal restriction at the provider. A key alone cannot resolve it. Provider availability and permission to download are external requirements.
- For incompatible settings, the launcher preserves the old files in neo-data/settings-backup-* before creating new settings. If startup repeatedly fails it retries, then attempts a diagnostic launch with third-party extensions paused. Use **Restart Forge** to try all five again.
- If the GPU is unavailable, inspect the Forge log for driver errors and check the host CUDA maximum. The dashboard and Jupyter run independently. Look in /workspace/logs. Do not post full logs or private URLs publicly.
- To roll back, keep the original template and v2 image tag. Do not mount the same writable volume to two active instances at once.

## Verification

Local tests use small synthetic payloads. The release workflow checks UI startup using CPU mode without user model files, verifies the dashboard, checks access control and queries the Jupyter API. These tests do not measure GPU speed or validate a paid model download. On the target host, generate a small image, apply one LoRA, try an upscaler and confirm that restarting preserves wildcard changes.

[Source branch](https://github.com/ftbpro04/test123/tree/forge-neo-anima-v3/forge-neo) · [Vast template guide](https://docs.vast.ai/guides/templates/creating-templates) · [Forge model matrix](https://github.com/Haoming02/sd-webui-forge-classic/wiki/Download-Models)
