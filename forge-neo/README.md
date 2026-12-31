# Forge Neo — Anima + Jupyter v3.2.1

Vast pulls the dashboard and JupyterLab in separate, smaller Docker layers. A retry only needs to fetch the affected layer. The first boot downloads Forge, the five extensions and CUDA libraries from GHCR in resumable parts. The dashboard shows progress. Setup verifies every part with SHA-256 before unpacking. Restarting the same container reuses the installed runtime. A new container downloads it again. The runtime transfer happens while the instance is running and can incur GPU charges.

## Create a private template

In [Vast Templates](https://console.vast.ai/templates/), click **+ New** or duplicate your previous template. Use these settings and click **Create**. Editing a template only affects future instances.

| Field | Value |
| --- | --- |
| Name | Forge Neo — Anima + Jupyter v3.2.1 |
| Image Path:Tag | `ghcr.io/ftbpro04/vast-forge-neo:anima-v3.2.1-amd64` |
| Version Tag | `anima-v3.2.1-amd64` |
| Launch mode | **Docker ENTRYPOINT** |
| Docker Options | `-p 18080:18080` |
| Arguments, on-start script, registry credentials | Leave blank |
| Environment | Private `CIVITAI_API_KEY` or `CIVITAI_TOKEN`. Optional `HF_TOKEN` |
| Container disk | 80 GB or more. A mounted volume is additional storage |
| Host | Linux x86-64, one NVIDIA GPU with at least 16 GB VRAM, CUDA maximum 13.0 or newer. 24 GB VRAM recommended |
| Visibility | **Private** |

Enter the tag only once. If the editor uses two separate fields, use `ghcr.io/ftbpro04/vast-forge-neo` for the image and `anima-v3.2.1-amd64` for the tag. Keep ports 7860 and 8888 internal. Remove previous startup commands and password variables.

To reuse models, outputs and wildcard edits, keep your `/workspace` volume or back up `/workspace/neo-data`. Attach a writable volume to one active instance at a time.

**Windows option.** Extract the folder and run `Install-Vast.cmd`. Enter the Vast API key locally when prompted. Optionally add a Civitai key to the private template or supply it privately before launch. The script creates a template without renting a machine.

## Open both apps

1. In **Instance Logs**, open the latest **Private dashboard** HTTPS link, including its random path. The bare port returns 403. Each restart produces a new link.
2. Verify that the self-signed certificate’s SHA-256 fingerprint matches the one in your private logs. Stop if they differ.
3. Choose **Open JupyterLab** or **Open Forge Neo** when available. Neither prompts for a password. Keep the URL and raw logs private. Anyone with the link can run code on your instance.

## Extensions and wildcards

[extensions.json](extensions.json) pins Civitai Browser Neo, Dynamic Prompts, Tag Autocomplete, Infinite Image Browsing and ADetailer Neo. Forge includes Hires. fix. Extra extensions from old installations are not automatically loaded.

In JupyterLab, open **neo-data → extensions → sd-dynamic-prompts → wildcards**. Forge sees the same folder at `/opt/forge-neo/extensions/sd-dynamic-prompts/wildcards`. Setup creates missing files blank and preserves edits. Add one choice per line.

| Filename | Prompt |
| --- | --- |
| POSES.txt | `__POSES__` |
| INTERCHANGE.txt | `__INTERCHANGE__` |
| EXTRA.txt | `__EXTRA__` |

## Nine automatic downloads

| Purpose | Files or model versions |
| --- | --- |
| Checkpoints | [FN Moment Anima Turbo](https://civitai.com/models/2733842), [Nova 3DCG AM](https://civitai.com/models/2678095?modelVersionId=3370060) |
| LoRAs | [AIPlumpArt Style Anima](https://civitai.com/models/2507594), [General Butch GB Style Anima](https://civitai.com/models/2715148?modelVersionId=3050606), [Breast Size Slider](https://civitai.com/models/2692638?modelVersionId=3144574) |
| Encoder and VAE | qwen_3_06b_base.safetensors and qwen_image_vae.safetensors |
| Upscalers | 4x-AnimeSharp.pth and 4x-UltraSharp.pth |

[models.json](models.json) lists destinations, IDs and checksums. FN Moment and AIPlumpArt use the first matching Anima versions and cache those selections. Set `ANIMA_VERSION_ID` and `LORA_VERSION_ID` to pin versions. Apply LoRAs manually. Trigger words are in `neo-data/metadata`. Civitai Browser may need its own key in Settings.

## Troubleshooting

- **Vast stays on Loading.** Vast is still preparing the image. Confirm the full v3.2.1 tag, 80 GB container disk and Docker ENTRYPOINT. Repeated retries on a layer happen before Forge or CUDA can start. If they persist, try a different verified host with a faster internet connection. Changing a template only affects new instances.
- **Setup paused.** Check the runtime log and space on the container disk, then click **Retry downloads**. Runtime parts and model downloads require access to GHCR, Hugging Face and Civitai.
- **Missing models.** Wait for **9 of 9**. Click **Retry downloads** for temporary failures. Verified models are reused. Set `NEO_RECHECK=1` to verify again. Check access and keys for 401 or 403. A provider restriction can cause 451.
- **Forge recovery.** Check `/workspace/logs` for driver or extension errors. Incompatible settings are backed up under `neo-data/settings-backup-*`. **Restart Forge** restores the full extension set after recovery mode and refreshes late downloads. It interrupts active generation.

## Verification

[test_release.sh](test_release.sh) exercises a CPU cold boot and restart, private access, both apps, extensions and wildcard persistence. GPU generation and authenticated model downloads still need testing on the target host.

[Vast template guide](https://docs.vast.ai/guides/templates/creating-templates) · [Vast instance status](https://docs.vast.ai/cli/reference/show-instance) · [Forge model matrix](https://github.com/Haoming02/sd-webui-forge-classic/wiki/Download-Models)
