#!/usr/bin/env python3
"""Resumable MiniMax H3 model downloader with dashboard-friendly status."""
from __future__ import annotations

import json
import hashlib
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from huggingface_hub import get_hf_file_metadata, hf_hub_download, hf_hub_url
from tqdm.auto import tqdm as base_tqdm

MODELS_ROOT = Path(os.getenv("MODELS_ROOT", "/workspace/ComfyUI/models"))
LOG_DIR = Path(os.getenv("LOG_DIR", "/workspace/logs"))
STATUS_FILE = LOG_DIR / "model-status.json"
PROFILE = os.getenv("MINIMAX_PROFILE", "full").strip().lower()
WORKERS = max(1, min(int(os.getenv("MODEL_DOWNLOAD_WORKERS", "2")), 4))
HF_TOKEN = os.getenv("HF_TOKEN") or os.getenv("HUGGING_FACE_HUB_TOKEN")

VALID_PROFILES = {"full", "core", "fl2va", "ref2va", "none"}
if PROFILE not in VALID_PROFILES:
    print(f"[models] Unknown MINIMAX_PROFILE={PROFILE!r}; using 'full'.", flush=True)
    PROFILE = "full"

MODELS = [{'name': 'H3 video VAE INT8 ConvRot (two-pass)',
  'repo': 'Comfy-Org/MiniMax-H3',
  'remote_path': 'vae/minimax_h3_video_vae_int8_convrot.safetensors',
  'local_dir': 'vae',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': '4b53a35191437de05370da548e59aeabe2a5a09a',
  'expected_size': 2811065184,
  'sha256': '52a2c8c73583c86e4f41cdcce3a6ad0ea562987bc0bf3d60a0cef5f5c8e60c0e'},
 {'name': 'H3 TA preview decoder',
  'repo': 't8star/Taeh3-Comfy',
  'remote_path': 'models/vae_approx/taeh3_2d_kijai.safetensors',
  'local_dir': 'vae_approx',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': 'd2d91ae1882a05d98645c912d60441a282cfdb48',
  'expected_size': 9791388,
  'sha256': 'f0f60fa072089997f817402098c2fd90777cb2660dd79cf5df42fc1e3e08e527'},
 {'name': 'H3 Qwen3-VL 32B W4/W6 text encoder (two-pass)',
  'repo': 'LokkenJP/TenEros_Max_optimized_learned',
  'remote_path': 'text_encoder/qwen3vl_32b_minimax_h3_native_w4g128_w6protected_15.35gb.safetensors',
  'local_dir': 'text_encoders',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': '3415250db9e2cb89b886f5375c1306fc933e215f',
  'expected_size': 15354664454,
  'sha256': '61cdec876d0a34ced0809664434c013ff2fc8c3f0a39beffae6162942c97c446'},
 {'name': 'H3 LBH 2D learned latent upscaler',
  'repo': 'LBH-123-AI/Minimax_h3_latent_Upscaler',
  'remote_path': 'minimax_h3_latent_upscaler_2d_conv_v1/minimax_h3_latent_upscaler_2d_conv_v1_fp16.safetensors',
  'local_dir': 'latent_upscale_models',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': '85a0187096046badc0a71ab6bd6be182ab06c0f4',
  'expected_size': 364308928,
  'sha256': '6e0f35692784ba2376704a48a90fb07f90aef76ef21200d5525d6627a54fe909'},
 {'name': '10Eros Max 8-step Turbo v1.0 Hybrid INT8 HQ',
  'repo': 'TenStrip/10Eros-Max',
  'remote_path': '10Eros_Max_8stepTurbo_v1.0_hybrid-int8_HQ.safetensors',
  'local_dir': 'diffusion_models',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': '875036a9e9c363483095c82ee5da18fee3cef08b',
  'expected_size': 22893198448,
  'sha256': '776194990379ecaf81f8c56925164894f78f3ab27d905c23d85c1164f20ec5bc'},
 {'name': 'H3 auto-prompt Qwen3.5-4B Heretic vision model',
  'repo': 'tvall43/Qwen3.5-4B-heretic-v2',
  'remote_path': 'Qwen3.5-4B-heretic-v2',
  'local_dir': 'LLM/Qwen-VL',
  'kind': 'prompt_snapshot',
  'profiles': ['full', 'core', 'fl2va', 'ref2va']},
 {'name': 'Singularity V2 x 10Eros Max PRISM-DMAD-PDMD INT8',
  'repo': 'OliviaRossi/Minimax-h3_Singularity-x-10Eros-Max_PRISM',
  'remote_path': 'PRISM_DMAD_PDMD_int8.safetensors',
  'local_dir': 'diffusion_models',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': '4e0e1b17a24638450d4ded398d42dc174a30b9b1',
  'expected_size': 20284678584,
  'sha256': '948e1d56621f5e76677d515939c716ebf85de8131e4e498013c87ec9e4edba46'},
 {'name': 'H3 Character Swap V1.5 LoRA',
  'repo': 'akatz-ai/MiniMax-H3-Character-Swap-LoRA',
  'remote_path': 'h3_character_swap_v1.5.safetensors',
  'local_dir': 'loras',
  'profiles': ['full', 'core', 'ref2va']},
 {'name': 'Ref2VA Pruned INT8 ConvRot (official)',
  'repo': 'Comfy-Org/MiniMax-H3',
  'remote_path': 'diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors',
  'local_dir': '.',
  'profiles': ['full', 'core', 'ref2va']},
 {'name': 'MiniMax H3 video VAE FP16',
  'repo': 'Comfy-Org/MiniMax-H3',
  'remote_path': 'vae/minimax_h3_video_vae_fp16.safetensors',
  'local_dir': '.',
  'profiles': ['full', 'core', 'fl2va', 'ref2va']},
 {'name': 'MiniMax H3 audio VAE FP32',
  'repo': 'Comfy-Org/MiniMax-H3',
  'remote_path': 'vae/minimax_h3_audio_vae_fp32.safetensors',
  'local_dir': '.',
  'profiles': ['full', 'core', 'fl2va', 'ref2va']},
 {'name': 'Qwen3-VL 32B Heretic MiniMax H3 NVFP4',
  'repo': 'Momoking/Qwen3-VL-32B-Heretic-MiniMax-H3-NVFP4',
  'remote_path': 'qwen3vl_32b_heretic_minimax_h3_nvfp4.safetensors',
  'local_dir': 'text_encoders',
  'profiles': ['full', 'core', 'fl2va', 'ref2va']},
 {'name': 'FL2V Turbo 8-step 768p LoRA',
  'repo': 'lightx2v/Minimax-h3-Turbo',
  'remote_path': 'minimax_h3_fl2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors',
  'local_dir': 'loras',
  'profiles': ['full', 'core', 'fl2va', 'ref2va']},
 {'name': 'Ref2V Turbo 8-step 768p LoRA',
  'repo': 'lightx2v/Minimax-h3-Turbo',
  'remote_path': 'minimax_h3_ref2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors',
  'local_dir': 'loras',
  'profiles': ['full', 'core', 'ref2va']},
 {'name': 'minimax_h3_mt_video_vae_int8_convrot.safetensors',
  'repo': 'Kijai/MiniMax-H3-experimental',
  'remote_path': 'minimax_h3_mt_video_vae_int8_convrot.safetensors',
  'local_dir': 'vae',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': '43680538b2fc75274b1852b41b1e9cc7956b5dfb',
  'expected_size': 2811065896,
  'sha256': '76b98fe3e0730541f18afbe38ebd698f06352e84f491acbadae1925674a8384b'},
 {'name': 'qwen3vl_32b_minimax_h3_learned_compact_w4w6int8.safetensors',
  'repo': 'LokkenJP/TenEros_Max_optimized_learned',
  'remote_path': 'text_encoder/Latest_learned/qwen3vl_32b_minimax_h3_learned_compact_w4w6int8.safetensors',
  'local_dir': 'text_encoders',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': 'b4c7a828e2dc413922bdb38e6adefe7b7f34e8ee',
  'expected_size': 17150405906,
  'sha256': '20481abffbdaf69714461eb9f04cb80fd56654958df498b2f755eab3b81b68c1'},
 {'name': '10Eros_Max_8stepTurbo_v1.0_ref2va_orthfix_activation_learned_HQ.safetensors',
  'repo': 'LokkenJP/TenEros_Max_optimized_learned',
  'remote_path': '10Eros_Max_8stepTurbo_v1.0_ref2va_orthfix_activation_learned_HQ.safetensors',
  'local_dir': 'diffusion_models',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': 'b4c7a828e2dc413922bdb38e6adefe7b7f34e8ee',
  'expected_size': 17921431598,
  'sha256': 'ae7df01a3815df1feee23f4f3c70f786d3c0b564f12bf8a7d109831a38ca5fc8'},
 {'name': 'minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors',
  'repo': 'LBH-123-AI/Minimax_h3_latent_Upscaler',
  'remote_path': 'minimax_h3_latent_upscaler_3d_conv_v1/minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors',
  'local_dir': 'latent_upscale_models',
  'profiles': ['full', 'core', 'ref2va', 'fl2va'],
  'revision': '85a0187096046badc0a71ab6bd6be182ab06c0f4',
  'expected_size': 690592672,
  'sha256': '043e5a48e161610ef6c3ea974645220354d06fa618abca15f76d084812eb55c2'}]

lock = threading.Lock()
write_lock = threading.Lock()
state: dict[str, dict] = {}
order: list[str] = []


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def expected_target(m: dict) -> Path:
    local_base = MODELS_ROOT / m["local_dir"]
    if "/" in m["remote_path"] and m["local_dir"] == ".":
        return local_base / m["remote_path"]
    return local_base / Path(m["remote_path"]).name


def write_status() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with lock:
        rows = [state[name].copy() for name in order]
    ready = sum(1 for r in rows if r.get("status") in {"present", "downloaded", "ready"})
    payload = {
        "profile": PROFILE,
        "updated_at": now(),
        "ready": ready,
        "total": len(rows),
        "models": rows,
    }
    # Multiple model downloads report progress from different threads.
    # Give each writer its own temp file and serialize the final replace so
    # concurrent progress updates cannot delete each other's temp file.
    with write_lock:
        tmp = STATUS_FILE.with_name(
            f"{STATUS_FILE.name}.{os.getpid()}.{threading.get_ident()}.tmp"
        )
        try:
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp, STATUS_FILE)
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:
                pass


def update(name: str, **fields) -> None:
    with lock:
        state[name].update(fields)
        state[name]["updated_at"] = now()
    write_status()


def remote_size(m: dict) -> int | None:
    if m.get("expected_size"):
        return m["expected_size"]
    try:
        meta = get_hf_file_metadata(hf_hub_url(m["repo"], m["remote_path"], revision=m.get("revision")), token=HF_TOKEN)
        return int(meta.size) if meta.size is not None else None
    except Exception as exc:
        print(f"[models] SIZE? {m['name']}: {exc}", flush=True)
        return None


def progress_class(model_name: str):
    """Create a throttled tqdm class that mirrors real byte progress to the dashboard."""
    class DashboardTqdm(base_tqdm):
        def __init__(self, *args, **kwargs):
            self._dashboard_last_write = 0.0
            super().__init__(*args, **kwargs)
            self._dashboard_sync(force=True)

        def _dashboard_sync(self, force: bool = False):
            t = time.monotonic()
            if not force and t - self._dashboard_last_write < 0.5:
                return
            self._dashboard_last_write = t
            fields = {"downloaded_bytes": int(getattr(self, "n", 0) or 0)}
            total = getattr(self, "total", None)
            if total:
                fields["size_bytes"] = int(total)
            update(model_name, **fields)

        def update(self, n=1):
            result = super().update(n)
            self._dashboard_sync()
            return result

        def close(self):
            self._dashboard_sync(force=True)
            return super().close()

    return DashboardTqdm


def verify_pinned_model(m: dict, target: Path) -> bool:
    if not target.is_file() or target.stat().st_size != m['expected_size']:
        return False
    stat = target.stat()
    marker = target.with_suffix(target.suffix + '.verified.json')
    identity = {'sha256': m['sha256'], 'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns}
    try:
        if json.loads(marker.read_text()) == identity:
            return True
    except (OSError, ValueError):
        pass
    digest = hashlib.sha256()
    with target.open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(block)
    if digest.hexdigest() != m['sha256']:
        return False
    tmp = marker.with_suffix('.tmp')
    tmp.write_text(json.dumps(identity))
    os.replace(tmp, marker)
    return True


def download_one(m: dict) -> dict:
    name = m["name"]
    target = expected_target(m)
    target.parent.mkdir(parents=True, exist_ok=True)

    if m.get('kind') == 'prompt_snapshot':
        from provision_qwen_prompt import provision
        update(name, status='downloading', started_at=now())
        provision(target)
        size = sum(p.stat().st_size for p in target.iterdir() if p.is_file())
        update(name, status='downloaded', path=str(target), size_bytes=size,
               downloaded_bytes=size, finished_at=now())
        return state[name]

    size = remote_size(m)
    if size:
        update(name, size_bytes=size)

    valid = verify_pinned_model(m, target) if m.get('sha256') else (target.exists() and target.stat().st_size > 1024 * 1024)
    if valid:
        update(name, status="present", path=str(target), downloaded_bytes=target.stat().st_size, finished_at=now())
        print(f"[models] SKIP  {name} -> {target}", flush=True)
        return state[name]

    update(name, status="downloading", started_at=now())
    print(f"[models] GET   {name} ({m['repo']} :: {m['remote_path']})", flush=True)
    local_dir = MODELS_ROOT / m["local_dir"]
    local_dir.mkdir(parents=True, exist_ok=True)

    downloaded = hf_hub_download(
        repo_id=m["repo"],
        filename=m["remote_path"],
        revision=m.get("revision"),
        force_download=bool(m.get("sha256") and target.exists()),
        local_dir=str(local_dir),
        token=HF_TOKEN,
        tqdm_class=progress_class(name),
    )

    got = Path(downloaded)
    if got.exists() and got != target:
        target.parent.mkdir(parents=True, exist_ok=True)
        got.replace(target)

    if m.get("sha256") and not verify_pinned_model(m, target):
        raise RuntimeError("Downloaded checkpoint failed pinned size/SHA256 verification")
    actual = target.stat().st_size if target.exists() else 0
    update(name, status="downloaded", path=str(target), downloaded_bytes=actual, finished_at=now())
    print(f"[models] DONE  {name} -> {target}", flush=True)
    return state[name]


def main() -> int:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_ROOT.mkdir(parents=True, exist_ok=True)

    if PROFILE == "none":
        STATUS_FILE.write_text(json.dumps({"profile": PROFILE, "ready": 0, "total": 0, "models": [], "updated_at": now()}, indent=2), encoding="utf-8")
        print("[models] MINIMAX_PROFILE=none; nothing to download.", flush=True)
        return 0

    selected = [m for m in MODELS if PROFILE in m["profiles"]]
    for m in selected:
        name = m["name"]
        order.append(name)
        state[name] = {
            "name": name,
            "repo": m["repo"],
            "remote_path": m["remote_path"],
            "status": "queued",
            "path": str(expected_target(m)),
            "size_bytes": None,
            "downloaded_bytes": 0,
            "updated_at": now(),
        }
    write_status()

    failures = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(download_one, m): m for m in selected}
        for fut in as_completed(futures):
            m = futures[fut]
            try:
                fut.result()
            except Exception as exc:
                failures += 1
                print(f"[models] ERROR {m['name']}: {exc}", file=sys.stderr, flush=True)
                update(m["name"], status="error", error=str(exc), finished_at=now())

    write_status()
    if failures:
        print(f"[models] Finished with {failures} failure(s). Re-running the script resumes.", flush=True)
        return 2

    print(f"[models] All {len(selected)} selected models are ready.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
