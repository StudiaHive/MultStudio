"""Запускается интерпретатором FramePack. Промпт читается из JSON как есть."""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def main() -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    root = Path(job["root"])
    source_path = root / "demo_gradio.py"
    source = source_path.read_text(encoding="utf-8")
    cut = source.rfind("block.launch")
    if cut < 0:
        raise SystemExit("В FramePack нет block.launch — проверьте каталог движка.")
    sys.path.insert(0, str(root))
    namespace = {"__name__": "demo_gradio", "__file__": str(source_path)}
    sys.argv = [str(source_path)]
    exec(compile(source[:cut], str(source_path), "exec"), namespace)
    prompt = job["prompt"]
    if not isinstance(prompt, str):
        raise SystemExit("Промпт FramePack повреждён.")
    image = np.array(Image.open(job["image"]).convert("RGB"))
    outputs = root / "outputs"
    before = set(outputs.glob("*.mp4")) if outputs.exists() else set()
    namespace["worker"](
        image,
        prompt,
        "",
        int(job["seed"]),
        float(job["seconds"]),
        9,
        int(job["steps"]),
        1.0,
        10.0,
        0.0,
        float(job.get("preserve_gb", 6)),
        bool(job.get("tea", False)),
        16,
    )
    if namespace.get("encode_prompt_conds") is None:
        pass
    found = set(outputs.glob("*.mp4")) - before
    if not found:
        found = set(outputs.glob("*.mp4"))
    if not found:
        raise SystemExit("FramePack не записал ролик.")
    latest = max(found, key=lambda path: path.stat().st_mtime)
    print(json.dumps({"ok": True, "file": str(latest), "prompt": prompt}, ensure_ascii=False))


if __name__ == "__main__":
    main()
