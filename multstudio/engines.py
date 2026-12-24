import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from multstudio.config import resolve
from multstudio.ffmpeg_ops import kill_tree
from multstudio.prompt_gate import assert_unchanged, seal

ROOT = Path(__file__).resolve().parents[1]
RUNNERS = ROOT / "runners"


def _env_for(lane: str) -> dict:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONNOUSERSITE"] = "1"
    cache = resolve("models/cache")
    env["HF_HOME"] = cache
    env["HUGGINGFACE_HUB_CACHE"] = str(Path(cache) / "hub")
    if lane == "cuda:0":
        env["CUDA_VISIBLE_DEVICES"] = "0"
    elif lane == "cuda:1":
        env["CUDA_VISIBLE_DEVICES"] = "1"
    return env


def _abs(value: str) -> str:
    return resolve(value)


def _ready(python: str) -> None:
    if not python or not Path(python).exists():
        raise RuntimeError(
            "Портативная сборка ещё не собрана. Запустите install_windows.bat в папке МультСтудии и дождитесь конца."
        )


def _popen(cmd: list[str], cwd: str, env: dict) -> subprocess.Popen:
    return subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )


def _read(proc: subprocess.Popen, cancel_flag: dict) -> str:
    chunks: list[str] = []
    assert proc.stdout is not None
    while True:
        if cancel_flag.get("stop"):
            kill_tree(proc)
            raise RuntimeError("Задача остановлена, память освобождена.")
        line = proc.stdout.readline()
        if line:
            chunks.append(line)
            continue
        if proc.poll() is not None:
            break
        time.sleep(0.05)
    tail = "".join(chunks)
    if proc.returncode not in (0, None):
        lowered = tail.lower()
        if "out of memory" in lowered:
            raise RuntimeError(
                "Нехватка видеопамяти CUDA. Понизьте разрешение или длину, либо усильте выгрузку. Комбайн не закрыт."
            )
        raise RuntimeError(tail[-1200:] or "Движок завершился с ошибкой.")
    return tail


def sd_alive(api: str) -> bool:
    try:
        with urllib.request.urlopen(api.rstrip("/") + "/sdapi/v1/memory", timeout=2) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def ensure_sd(cfg: dict, lane: str, holders: dict) -> str:
    block = cfg["engines"]["stable_diffusion"]
    api = str(block.get("api") or "http://127.0.0.1:7860").rstrip("/")
    if sd_alive(api):
        return api
    root = _abs(str(block.get("root") or "engines/sd"))
    if not root:
        raise RuntimeError("Не задан каталог Stable Diffusion.")
    python = _abs(str(block.get("python") or "engines/sd/venv/Scripts/python.exe"))
    _ready(python)
    if holders.get("sd") and holders["sd"].poll() is None:
        return api
    args: list[str] = []
    raw = [str(item) for item in (block.get("extra_args") or [])]
    index = 0
    while index < len(raw):
        item = raw[index]
        if item in {"--ckpt-dir", "--lora-dir"} and index + 1 < len(raw):
            args.extend([item, _abs(raw[index + 1])])
            index += 2
            continue
        args.append(item)
        index += 1
    cmd = [python, str(Path(root) / "webui.py"), *args]
    holders["sd"] = _popen(cmd, root, _env_for(lane))
    for _ in range(180):
        if sd_alive(api):
            return api
        if holders["sd"].poll() is not None:
            raise RuntimeError("Stable Diffusion не поднял API. Проверьте каталог и аргументы запуска.")
        time.sleep(1)
    raise RuntimeError("Stable Diffusion не ответил за три минуты.")


def stop_sd(holders: dict) -> None:
    proc = holders.get("sd")
    if proc is not None and proc.poll() is None:
        kill_tree(proc)
    holders["sd"] = None


def run_sd(cfg: dict, job: dict, lane: str, holders: dict, cancel_flag: dict) -> Path:
    prompt = seal(job["prompt"])
    api = ensure_sd(cfg, lane, holders)
    shot = Path(job["shot"])
    init = job.get("init_image")
    payload = {
        "prompt": prompt,
        "negative_prompt": job.get("negative") or "",
        "steps": int(job["steps"]),
        "cfg_scale": float(job["cfg"]),
        "width": int(job["width"]),
        "height": int(job["height"]),
        "sampler_name": job.get("sampler") or "Euler a",
        "seed": int(job["seed"]),
    }
    checkpoint = job.get("checkpoint") or ""
    if checkpoint:
        payload["override_settings"] = {"sd_model_checkpoint": checkpoint}
    url = api + "/sdapi/v1/txt2img"
    if init:
        payload["init_images"] = [init]
        payload["denoising_strength"] = 0.42
        url = api + "/sdapi/v1/img2img"
    assert_unchanged(payload["prompt"], prompt)
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    if cancel_flag.get("stop"):
        raise RuntimeError("Задача остановлена, память освобождена.")
    try:
        with urllib.request.urlopen(request, timeout=3600) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[-800:]
        if "out of memory" in detail.lower():
            raise RuntimeError("Нехватка видеопамяти в Stable Diffusion. Понизьте разрешение.") from error
        raise RuntimeError(f"Stable Diffusion отклонил запрос: {detail}") from error
    images = body.get("images") or []
    if not images:
        raise RuntimeError("Stable Diffusion не вернул кадр.")
    raw = images[0]
    if "," in raw[:40]:
        raw = raw.split(",", 1)[1]
    dest = shot / "keyframe.png"
    dest.write_bytes(base64.b64decode(raw))
    (shot / "prompt.txt").write_text(prompt, encoding="utf-8")
    return dest


def run_wangp(cfg: dict, job: dict, lane: str, cancel_flag: dict) -> Path:
    prompt = seal(job["prompt"])
    block = cfg["engines"]["wangp"]
    root = _abs(str(block.get("root") or "engines/wangp"))
    if not Path(root).exists():
        raise RuntimeError("В пакете нет WanGP. Репозиторий скачан не целиком.")
    model = job.get("model_type") or block.get("model_type") or "i2v"
    python = _abs(str(block.get("python") or "runtime/wangp/Scripts/python.exe"))
    _ready(python)
    shot = Path(job["shot"])
    payload = {
        "root": root,
        "output_dir": str(shot),
        "cli_args": list(block.get("cli_args") or []),
        "model_type": model,
        "prompt": prompt,
        "resolution": f"{int(job['width'])}x{int(job['height'])}",
        "steps": int(job["steps"]),
        "video_length": f"{int(job['seconds'])}s",
        "seed": int(job["seed"]),
        "start": job.get("start") or "",
        "end": job.get("end") or "",
        "refs": job.get("refs") or [],
        "lora": job.get("lora") or "",
        "lora_weight": job.get("lora_weight") or 0.8,
    }
    assert_unchanged(payload["prompt"], prompt)
    spec = shot / "wangp-job.json"
    spec.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    proc = _popen([python, str(RUNNERS / "wangp_job.py"), str(spec)], root, _env_for(lane))
    log = _read(proc, cancel_flag)
    line = _last_json(log)
    files = line.get("files") or []
    if not line.get("ok") or not files:
        errors = "; ".join(line.get("errors") or []) or log[-800:]
        raise RuntimeError(f"WanGP не собрал ролик. {errors}")
    return Path(files[0])


def run_framepack(cfg: dict, job: dict, lane: str, cancel_flag: dict) -> Path:
    prompt = seal(job["prompt"])
    block = cfg["engines"]["framepack"]
    root = _abs(str(block.get("root") or "engines/framepack"))
    if not Path(root).exists():
        raise RuntimeError("В пакете нет FramePack. Репозиторий скачан не целиком.")
    image = job.get("start") or ""
    if not image:
        raise RuntimeError("FramePack нужен стартовый кадр: фото или последний кадр прошлой сцены.")
    python = _abs(str(block.get("python") or "runtime/framepack/Scripts/python.exe"))
    _ready(python)
    shot = Path(job["shot"])
    payload = {
        "root": root,
        "prompt": prompt,
        "image": image,
        "seed": int(job["seed"]),
        "seconds": float(job["seconds"]),
        "steps": int(job["steps"]),
        "preserve_gb": 6,
        "tea": bool(job.get("tea")),
    }
    assert_unchanged(payload["prompt"], prompt)
    spec = shot / "framepack-job.json"
    spec.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    proc = _popen([python, str(RUNNERS / "framepack_job.py"), str(spec)], root, _env_for(lane))
    log = _read(proc, cancel_flag)
    line = _last_json(log)
    if not line.get("file"):
        raise RuntimeError(log[-800:] or "FramePack не вернул файл.")
    return Path(line["file"])


def _last_json(log: str) -> dict:
    for line in reversed(log.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict):
                return data
    return {}
