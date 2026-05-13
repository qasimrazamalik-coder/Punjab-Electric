import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any


class FileOperationError(RuntimeError):
    pass


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def ensure_dir(path: Path) -> Path:
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise FileOperationError(f"Cannot create folder: {path}") from error
    if not path.is_dir():
        raise FileOperationError(f"Path is not a folder: {path}")
    return path


def check_writable_dir(path: Path) -> None:
    ensure_dir(path)
    probe = path / f".write-test-{os.getpid()}.tmp"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as error:
        raise FileOperationError(f"Folder is not writable: {path}") from error


def rotate_backups(backup_dir: Path, stem: str, keep: int = 10) -> None:
    if keep <= 0 or not backup_dir.exists():
        return
    backups = sorted(backup_dir.glob(f"{stem}.*.bak"), key=lambda item: item.stat().st_mtime, reverse=True)
    for stale in backups[keep:]:
        try:
            stale.unlink()
        except OSError:
            pass


def atomic_write_text(path: Path, text: str, backup_dir: Path | None = None, keep_backups: int = 10) -> None:
    ensure_dir(path.parent)
    temp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temp_path.write_text(text, encoding="utf-8")
        if backup_dir and path.exists():
            ensure_dir(backup_dir)
            backup_path = backup_dir / f"{path.name}.{timestamp()}.bak"
            shutil.copy2(path, backup_path)
            rotate_backups(backup_dir, path.name, keep_backups)
        temp_path.replace(path)
    except OSError as error:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise FileOperationError(f"Cannot write file safely: {path}") from error


def atomic_write_json(path: Path, data: Any, backup_dir: Path | None = None, keep_backups: int = 10) -> None:
    atomic_write_text(path, json.dumps(data, indent=2), backup_dir, keep_backups)


def quarantine_file(path: Path, target_dir: Path) -> Path | None:
    if not path.exists():
        return None
    ensure_dir(target_dir)
    target = target_dir / f"{path.name}.{timestamp()}.corrupt"
    shutil.copy2(path, target)
    return target


def read_json(path: Path, default: Any, corrupt_dir: Path | None = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        if corrupt_dir:
            quarantine_file(path, corrupt_dir)
        raise FileOperationError(f"JSON file is corrupt: {path}") from error
    except OSError as error:
        raise FileOperationError(f"Cannot read JSON file: {path}") from error


def copy_tree_contents(source: Path, target: Path) -> int:
    if not source.exists() or not source.is_dir():
        return 0
    ensure_dir(target)
    copied = 0
    for item in source.rglob("*"):
        relative = item.relative_to(source)
        destination = target / relative
        if item.is_dir():
            ensure_dir(destination)
            continue
        if destination.exists():
            continue
        ensure_dir(destination.parent)
        shutil.copy2(item, destination)
        copied += 1
    return copied
