import base64
import shutil
import threading
import time
import uuid
from pathlib import Path

from multstudio import config as config_store
from multstudio.config import resolve
from multstudio.engines import run_framepack, run_sd, run_wangp, stop_sd
from multstudio.ffmpeg_ops import concat, extract_last_frame
from multstudio.prompt_gate import seal

_lock = threading.Lock()
_lanes = {"shared": threading.Lock(), "cuda:0": threading.Lock(), "cuda:1": threading.Lock()}
_jobs: dict[str, dict] = {}
_order: list[str] = []
_holders: dict = {"sd": None}
_cancel: dict[str, dict] = {}
_worker_started = False


def stitch_episode(files: list[str], dest: str = "") -> str:
    cfg = config_store.load()
    folder = (cfg.get("paths") or {}).get("output") or ""
    if dest.lower().endswith(".mp4"):
        target = Path(dest)
    else:
        root = dest or folder
        if not root:
            raise RuntimeError("Укажите папку готовых роликов.")
        target = Path(root) / "episode.mp4"
    return str(concat(cfg, [Path(item) for item in files], target))


def list_jobs() -> list[dict]:
    with _lock:
        return [_public(job) for job in (_jobs[item] for item in _order)]


def get_job(job_id: str) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        return _public(job) if job else None


def cancel(job_id: str) -> None:
    flag = _cancel.get(job_id)
    if flag is not None:
        flag["stop"] = True
    with _lock:
        job = _jobs.get(job_id)
        if job and job["status"] == "queued":
            job["status"] = "stopped"
            job["message"] = "Снято с очереди."


def submit(payload: dict, chain: list[dict] | None = None) -> list[str]:
    cfg = config_store.load()
    prompt = seal(payload["prompt"])
    created = []
    group = uuid.uuid4().hex[:8]
    steps = chain or [_one_step(payload, prompt)]
    previous = None
    for index, step in enumerate(steps, start=1):
        job_id = uuid.uuid4().hex[:12]
        shot = _shot(cfg, job_id)
        (shot / "prompt.txt").write_text(prompt, encoding="utf-8")
        _store_frames(shot, step.get("frames") or payload.get("frames") or [])
        job = {
            "id": job_id,
            "prompt": prompt,
            "negative": step.get("negative") or "",
            "engine": step["engine"],
            "status": "queued",
            "message": "В очереди",
            "progress": 0,
            "seed": int(step.get("seed") or payload.get("seed") or 1),
            "width": int(step.get("width") or 768),
            "height": int(step.get("height") or 768),
            "steps": int(step.get("steps") or 20),
            "seconds": int(step.get("seconds") or 4),
            "cfg": float(step.get("cfg") or 5),
            "sampler": step.get("sampler") or "Euler a",
            "checkpoint": step.get("checkpoint") or "",
            "model_type": step.get("model_type") or "",
            "lora": step.get("lora") or "",
            "lora_weight": step.get("lora_weight") or 0.8,
            "tea": bool(step.get("tea")),
            "shot": str(shot),
            "depends_on": previous,
            "chain": group,
            "chain_step": index,
            "file": "",
            "last_frame": "",
        }
        with _lock:
            _jobs[job_id] = job
            _order.append(job_id)
        _cancel[job_id] = {"stop": False}
        created.append(job_id)
        previous = job_id
    _ensure_worker()
    return created


def submit_chain(payload: dict) -> list[str]:
    prompt = seal(payload["prompt"])
    quality = payload.get("quality") or "standard"
    seconds = int(payload.get("seconds") or 8)
    sd, wangp, framepack = _profiles(quality)
    wangp["seconds"] = min(seconds, 5)
    framepack["seconds"] = max(seconds, 5)
    for step in (sd, wangp, framepack):
        step["prompt"] = prompt
        step["negative"] = payload.get("negative") or ""
        step["seed"] = payload.get("seed") or 1
        step["frames"] = payload.get("frames") or []
        step["model_type"] = payload.get("model_type") or ""
        step["lora"] = payload.get("lora") or ""
        step["checkpoint"] = payload.get("checkpoint") or ""
    return submit({"prompt": prompt}, [sd, wangp, framepack])


def _one_step(payload: dict, prompt: str) -> dict:
    pack = payload.get("pack") or {}
    return {
        "engine": payload.get("engine") or "sd",
        "prompt": prompt,
        "negative": payload.get("negative") or "",
        "seed": payload.get("seed") or 1,
        "width": pack.get("width") or payload.get("width") or 768,
        "height": pack.get("height") or payload.get("height") or 768,
        "steps": pack.get("steps") or payload.get("steps") or 20,
        "seconds": pack.get("seconds") or payload.get("seconds") or 4,
        "cfg": pack.get("cfg") or 5,
        "sampler": pack.get("sampler") or "Euler a",
        "tea": pack.get("tea") or False,
        "frames": payload.get("frames") or [],
        "model_type": payload.get("model_type") or "",
        "lora": payload.get("lora") or "",
        "checkpoint": payload.get("checkpoint") or "",
    }


def _profiles(quality: str) -> tuple[dict, dict, dict]:
    if quality == "draft":
        return (
            {"engine": "sd", "width": 512, "height": 512, "steps": 12, "cfg": 4.5, "seconds": 0},
            {"engine": "wangp", "width": 640, "height": 360, "steps": 8, "seconds": 2},
            {"engine": "framepack", "width": 640, "height": 640, "steps": 20, "seconds": 3, "tea": True},
        )
    if quality == "max":
        return (
            {"engine": "sd", "width": 1024, "height": 1024, "steps": 32, "cfg": 5.5, "seconds": 0},
            {"engine": "wangp", "width": 960, "height": 544, "steps": 30, "seconds": 5},
            {"engine": "framepack", "width": 640, "height": 640, "steps": 25, "seconds": 15},
        )
    return (
        {"engine": "sd", "width": 768, "height": 768, "steps": 24, "cfg": 5, "seconds": 0},
        {"engine": "wangp", "width": 832, "height": 480, "steps": 20, "seconds": 4},
        {"engine": "framepack", "width": 640, "height": 640, "steps": 25, "seconds": 8},
    )


def _shot(cfg: dict, job_id: str) -> Path:
    root = resolve((cfg.get("paths") or {}).get("output") or (cfg.get("paths") or {}).get("projects") or "output")
    path = Path(root) / "shots" / job_id
    path.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(path).free
    if free < 5 * 1024**3:
        raise RuntimeError("На диске меньше 5 ГБ свободного места. Тяжёлая серия не запущена.")
    return path


def _store_frames(shot: Path, frames: list[dict]) -> None:
    folder = shot / "in"
    folder.mkdir(exist_ok=True)
    for index, frame in enumerate(frames):
        data = frame.get("dataUrl") or ""
        if "," not in data:
            continue
        raw = base64.b64decode(data.split(",", 1)[1])
        role = frame.get("role") or "reference"
        (folder / f"{index:02d}_{role}.png").write_bytes(raw)


def _frame_path(shot: Path, role: str) -> str:
    folder = shot / "in"
    if not folder.exists():
        return ""
    matches = sorted(folder.glob(f"*_{role}.png"))
    return str(matches[0]) if matches else ""


def _refs(shot: Path) -> list[str]:
    folder = shot / "in"
    if not folder.exists():
        return []
    return [str(path) for path in sorted(folder.glob("*.png")) if "_start" not in path.name and "_end" not in path.name]


def _ensure_worker() -> None:
    global _worker_started
    with _lock:
        if _worker_started:
            return
        _worker_started = True
    threading.Thread(target=_loop, name="multstudio-queue", daemon=True).start()


def _loop() -> None:
    while True:
        job_id = _next_id()
        if not job_id:
            time.sleep(0.3)
            continue
        with _lock:
            job = _jobs[job_id]
            job["status"] = "running"
            job["message"] = "Ждёт свободную карту"
        threading.Thread(target=_run, args=(job_id,), name=f"shot-{job_id}", daemon=True).start()


def _next_id() -> str | None:
    cfg = config_store.load()
    mode = cfg.get("memory_mode") or "careful"
    with _lock:
        running = [job for job in _jobs.values() if job["status"] == "running"]
        for job_id in _order:
            job = _jobs[job_id]
            if job["status"] != "queued":
                continue
            lane = _lane(job["engine"], mode)
            if mode != "split" and running:
                return None
            if any(_lane(item["engine"], mode) == lane for item in running):
                continue
            return job_id
    return None


def _lane(engine: str, mode: str) -> str:
    if mode != "split":
        return "shared"
    return "cuda:0" if engine == "sd" else "cuda:1"


def _run(job_id: str) -> None:
    cfg = config_store.load()
    with _lock:
        job = _jobs[job_id]
        job["status"] = "running"
        job["message"] = "Загрузка движка"
        engine = job["engine"]
        depends = job["depends_on"]
    lane = _lane(engine, cfg.get("memory_mode") or "careful")
    flag = _cancel[job_id]
    lane_lock = _lanes[lane if lane in _lanes else "shared"]
    with lane_lock:
        try:
            if depends:
                with _lock:
                    prev = _jobs.get(depends)
                if not prev or prev["status"] != "done" or not prev.get("last_frame"):
                    raise RuntimeError("Предыдущая сцена цепочки не отдала кадр.")
                handoff = Path(job["shot"]) / "in"
                handoff.mkdir(exist_ok=True)
                dest = handoff / "00_start.png"
                shutil.copyfile(prev["last_frame"], dest)
            _switch_memory(cfg, engine)
            produced = _dispatch(cfg, job, lane, flag)
            last = produced
            if produced.suffix.lower() in {".mp4", ".webm", ".mkv", ".mov"}:
                last = extract_last_frame(cfg, produced, Path(job["shot"]) / "last.png")
            with _lock:
                job["status"] = "done"
                job["progress"] = 1
                job["file"] = str(produced)
                job["last_frame"] = str(last)
                job["message"] = "Сцена готова. Промпт не менялся."
        except Exception as error:
            with _lock:
                stopped = bool(flag.get("stop"))
                job["status"] = "stopped" if stopped else "error"
                job["message"] = str(error)
        finally:
            cool = int(cfg.get("cooldown_sec") or 0)
            if cool and (cfg.get("memory_mode") or "careful") == "careful":
                time.sleep(min(cool, 5))


def _switch_memory(cfg: dict, engine: str) -> None:
    mode = cfg.get("memory_mode") or "careful"
    if mode == "careful" and engine != "sd":
        stop_sd(_holders)
    if mode == "cache" and int(cfg.get("ram_limit_gb") or 0) < 40 and engine != "sd":
        stop_sd(_holders)


def _dispatch(cfg: dict, job: dict, lane: str, flag: dict) -> Path:
    shot = Path(job["shot"])
    start = _frame_path(shot, "start") or _frame_path(shot, "character")
    end = _frame_path(shot, "end")
    refs = _refs(shot)
    common = dict(job)
    common["start"] = start
    common["end"] = end
    common["refs"] = refs
    if start:
        data = base64.b64encode(Path(start).read_bytes()).decode("ascii")
        common["init_image"] = data
    if job["engine"] == "sd":
        with _lock:
            job["message"] = "Stable Diffusion пишет ключевой кадр"
        return run_sd(cfg, common, lane, _holders, flag)
    if job["engine"] == "wangp":
        with _lock:
            job["message"] = "WanGP снимает динамику с переданных кадров"
        return run_wangp(cfg, common, lane, flag)
    with _lock:
        job["message"] = "FramePack держит героя на длинном плане"
    return run_framepack(cfg, common, lane, flag)


def _public(job: dict) -> dict:
    return {
        "id": job["id"],
        "engine": job["engine"],
        "status": job["status"],
        "message": job["message"],
        "progress": job["progress"],
        "prompt": job["prompt"],
        "file": job["file"],
        "last_frame": job["last_frame"],
        "chain": job["chain"],
        "chain_step": job["chain_step"],
    }
