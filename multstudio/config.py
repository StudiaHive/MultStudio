import json
from pathlib import Path

TEMPLATE = {
    "ram_limit_gb": 20,
    "memory_mode": "careful",
    "cpu_threads": 12,
    "cooldown_sec": 12,
    "vram_reserve_gb": 2,
    "paths": {
        "models": "",
        "lora": "",
        "projects": "",
        "output": "",
        "temp": "",
        "cache": "",
        "frames": "",
    },
    "engines": {
        "stable_diffusion": {
            "root": "",
            "python": "",
            "api": "http://127.0.0.1:7860",
            "extra_args": ["--api", "--nowebui", "--medvram"],
        },
        "wangp": {
            "root": "",
            "python": "",
            "model_type": "",
            "cli_args": ["--attention", "sdpa"],
        },
        "framepack": {"root": "", "python": ""},
        "ffmpeg": "",
    },
}


def config_path() -> Path:
    return Path.cwd() / "config.json"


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
