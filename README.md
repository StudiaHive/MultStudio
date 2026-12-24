# МультСтудия

Локальный комбайн для мультфильма на Windows. Одна очередь, три движка, русский смысл стыка: кадры ходят файлами, текст сцены не переписывается.

Движки, которые уже лежат у студии:

- [StableDiffusion](https://github.com/StudiaHive/StableDiffusion) — ключевой кадр, лист персонажа, фон
- [WanGP](https://github.com/StudiaHive/WanGP) — стиль, мимика, короткая динамика, LoRA
- [FramePack](https://github.com/StudiaHive/FramePack) — длинный план без распада героя

Комбайн использует WanGP.

## Как три источника стыкуются

```text
фото персонажа / фона
        │  файл PNG
        ▼
Stable Diffusion  ── keyframe.png
        │  тот же prompt.txt, без правки текста
        ▼
WanGP            ── clip.mp4 ── ffmpeg: последний кадр → last.png
        │
        ▼
FramePack        ── long.mp4
        │
        ▼
ffmpeg concat    ── эпизод.mp4
```

Промпт записывается в `prompt.txt` и уходит в API или раннер той же строкой. Отдельный негативный промпт Stable Diffusion не подмешивается в текст сцены. Улучшатели промпта WanGP перед запуском выключаются.

Память на двух RTX 3060 по 12 ГБ и 32 ГБ ОЗУ:

- `careful` — в видеопамяти один движок. Перед видео Stable Diffusion выгружается.
- `split` — кадр на `cuda:0`, видео на `cuda:1`.
- `cache` — при потолке ОЗУ от 40 ГБ процесс Stable Diffusion можно не гасить между кадрами.

Пути к каталогам, python каждого движка и ffmpeg задаются в `config.json`. В коде готовых дисков нет.

## Запуск

1. Скопируйте `config.example.json` в `config.json` рядом с этим файлом.
2. Впишите каталоги трёх репозиториев, их python и папку выхода.
3. Запустите `launch_windows.bat`.

Служба слушает `127.0.0.1:7865`.

- `POST /api/jobs` — одна сцена
- `POST /api/chain` — кадр, затем WanGP, затем FramePack, с передачей последнего кадра
- `POST /api/stitch` — склеить выбранные ролики через FFmpeg
- `POST /api/jobs/{id}/cancel` — остановить задачу
- `GET /api/health`

FramePack вызывается своей функцией `worker`, Gradio при этом не открывается. WanGP вызывается через `shared.api.submit_task`. Stable Diffusion — через `--api` и `/sdapi/v1/txt2img` или `img2img`.
