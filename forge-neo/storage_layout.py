"""Prepare only the image at build time. Runtime never moves a directory."""
import os
from pathlib import Path
import shutil

WILDCARDS = 'extensions/sd-dynamic-prompts/wildcards'
MOUNTS = (('models','models'), ('output','outputs'), ('outputs','outputs'), (WILDCARDS,WILDCARDS))


def stage_image(app, seed):
    """Docker build only, before a user can attach persistent storage."""
    for rel, _ in MOUNTS:
        src = app / rel
        if src.is_symlink() or src.is_mount():
            raise RuntimeError(f'Unexpected link or mount in image: {src}')
        if src.exists():
            # copytree works even when the source is a lower read-only image layer.
            shutil.copytree(src, seed / rel, symlinks=True)
            shutil.rmtree(src)


def seed_missing(src, dst):
    """Merge image defaults without modifying or walking existing user data."""
    if not src.is_dir():
        return
    for item in src.iterdir():
        path = dst / item.name
        if path.is_symlink():
            continue
        if item.is_symlink():
            if not path.exists():
                path.symlink_to(os.readlink(item))
        elif item.is_dir():
            path.mkdir(exist_ok=True)
            seed_missing(item, path)
        elif not path.exists():
            with item.open('rb') as inp, path.open('xb') as out:
                shutil.copyfileobj(inp, out)


def attach(app, root, seed):
    for rel, dest in MOUNTS:
        link = app / rel
        target = root / dest
        target.mkdir(parents=True, exist_ok=True)
        if link.is_symlink() and link.resolve() == target.resolve():
            continue
        if link.exists() and not link.is_symlink():
            raise RuntimeError(f'Unexpected existing directory {link}. Left intact.')
        seed_missing(seed / rel, target)
        if link.is_symlink():
            link.unlink()
        link.symlink_to(target, target_is_directory=True)
    for name in ('POSES.txt', 'INTERCHANGE.txt', 'EXTRA.txt'):
        try:
            (root / WILDCARDS / name).touch(exist_ok=False)
        except FileExistsError:
            pass
