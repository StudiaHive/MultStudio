"""Запускается интерпретатором WanGP и вызывает shared.api без правки промпта."""

import json
import sys
from pathlib import Path


def _mute_enhancers(settings: dict) -> None:
    for key in list(settings):
        low = key.lower()
        if "enhancer" in low or "enhance_prompt" in low:
            value = settings[key]
            settings[key] = "" if isinstance(value, str) else False


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    root = Path(job["root"])
    sys.path.insert(0, str(root))
    from shared.api import init

    prompt = job["prompt"]
    if not isinstance(prompt, str):
        raise SystemExit("Промпт WanGP повреждён.")
    session = init(
        root=root,
        output_dir=Path(job["output_dir"]),
        cli_args=list(job.get("cli_args") or []),
    )
    model = job["model_type"]
    settings = dict(session.get_default_settings(model))
    _mute_enhancers(settings)
    settings["prompt"] = prompt
    settings["resolution"] = job["resolution"]
    settings["num_inference_steps"] = int(job["steps"])
    settings["video_length"] = job["video_length"]
    settings["seed"] = int(job["seed"])
    if job.get("start"):
        settings["image_start"] = job["start"]
    if job.get("end"):
        settings["image_end"] = job["end"]
    if job.get("refs"):
        settings["image_refs"] = job["refs"]
    if job.get("lora"):
        settings["activated_loras"] = [job["lora"]]
        settings["loras_multipliers"] = str(job.get("lora_weight", 0.8))
    if settings.get("prompt") != prompt:
        raise SystemExit("Промпт WanGP был изменён. Запуск прерван.")
    result = session.submit_task(settings).result()
    files = [str(path) for path in (result.generated_files or [])]
    errors = [getattr(err, "message", str(err)) for err in (result.errors or [])]
    print(json.dumps({"ok": bool(result.success), "files": files, "errors": errors, "prompt": prompt}, ensure_ascii=False))
    if not result.success:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
