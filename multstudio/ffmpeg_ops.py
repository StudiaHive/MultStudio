import os
import shutil
import subprocess
from pathlib import Path

from multstudio.config import resolve


def ffmpeg_bin(cfg: dict) -> str:
    chosen = resolve((cfg.get("engines") or {}).get("ffmpeg") or "")
    if chosen and Path(chosen).exists():
        return chosen
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise RuntimeError(
        "FFmpeg ещё не собран. Запустите install_windows.bat — он кладёт ffmpeg в папку runtime."
    )


def extract_last_frame(cfg: dict, video: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin(cfg),
        "-y",
        "-sseof",
        "-0.08",
        "-i",
        str(video),
        "-frames:v",
        "1",
        str(dest),
    ]
    run(cmd, cfg)
    if not dest.exists():
        raise RuntimeError("Не удалось снять последний кадр.")
    return dest


def concat(cfg: dict, videos: list[Path], dest: Path) -> Path:
    if len(videos) < 2:
        raise RuntimeError("Для склейки нужны минимум две сцены.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    listing = dest.with_suffix(".txt")
    lines = []
    for video in videos:
        escaped = str(video.resolve()).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    listing.write_text("\n".join(lines), encoding="utf-8")
    cmd = [
        ffmpeg_bin(cfg),
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(listing),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-threads",
        str(int(cfg.get("cpu_threads") or 8)),
        str(dest),
    ]
    run(cmd, cfg)
    return dest


def run(cmd: list[str], cfg: dict) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "")[-800:]
        raise RuntimeError(f"ffmpeg остановился: {tail}")


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], check=False)
        return
    try:
        os.killpg(os.getpgid(proc.pid), 15)
    except (ProcessLookupError, PermissionError):
        proc.terminate()
