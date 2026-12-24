# МультСтудия

Локальный комбайн. Одна очередь, три движка. Кадры ходят файлами, текст сцены не переписывается.

- https://github.com/StudiaHive/StableDiffusion — ключевой кадр
- https://github.com/StudiaHive/WanGP — стиль и динамика
- https://github.com/StudiaHive/FramePack — длинный план

Комбайн использует WanGP.

Стык: фото → Stable Diffusion (keyframe.png) → WanGP (clip.mp4) → последний кадр → FramePack → ffmpeg concat.

Пути задаются в config.json. Запуск: launch_windows.bat

POST /api/jobs, POST /api/chain, POST /api/stitch, POST /api/jobs/{id}/cancel, GET /api/health
