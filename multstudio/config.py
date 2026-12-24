import json
from pathlib import Path

TEMPLATE = {
    "ram_limit_gb": 20,
    "memory_mode": "careful",
    "cpu_threads": 12,
    "cooldown_sec": 12,
    "vram_reserve_gb": 2,
    "paths": {
        "models": "models",
        "lora": "models/lora",
        "projects": "output",
        "output": "output",
        "temp": "temp",
        "cache": "models/cache",
        "frames": "frames",
    },
    "engines": {
        "stable_diffusion": {
            "root": "engines/sd",
            "python": "engines/sd/venv/Scripts/python.exe",
            "api": "http://127.0.0.1:7860",
            "extra_args": [
                "--api",
                "--nowebui",
                "--medvram",
                "--ckpt-dir",
                "models/sd",
                "--lora-dir",
                "models/lora",
            ],
        },
        "wangp": {
            "root": "engines/wangp",
            "python": "runtime/wangp/Scripts/python.exe",
            "model_type": "i2v",
            "cli_args": ["--attention", "sdpa"],
        },
        "framepack": {
            "root": "engines/framepack",
            "python": "runtime/framepack/Scripts/python.exe",
        },
        "ffmpeg": "runtime/ffmpeg/ffmpeg.exe",
    },
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def config_path() -> Path:
    return repo_root() / "config.json"


def resolve(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    path = Path(text)
    if path.is_absolute():
        return str(path)
    return str((repo_root() / path).resolve())


def load() -> dict:
    path = config_path()
    if not path.exists():
        path.write_text(json.dumps(TEMPLATE, ensure_ascii=False, indent=2), encoding="utf-8")
        return json.loads(json.dumps(TEMPLATE))
    data = json.loads(path.read_text(encoding="utf-8"))
    return _merge(json.loads(json.dumps(TEMPLATE)), data)


def save(data: dict) -> None:
    config_path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _merge(base: dict, incoming: dict) -> dict:
    for key, value in incoming.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base
