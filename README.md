# МультСтудия

Стабильный релиз: [v1.0.0](https://github.com/StudiaHive/MultStudio/releases/tag/v1.0.0).

Готовый исходный пакет. В репозитории уже лежат все три движка. На компьютере один файл собирает из них портативную папку: Python, Git, FFmpeg и библиотеки ставятся внутрь `runtime`, в систему ничего ставить не нужно.

- `engines/sd` — [StableDiffusion](https://github.com/StudiaHive/StableDiffusion), ключевой кадр
- `engines/wangp` — [WanGP](https://github.com/StudiaHive/WanGP), короткая динамика. Комбайн использует WanGP.
- `engines/framepack` — [FramePack](https://github.com/StudiaHive/FramePack), длинный план

## Что сделать

1. Скачать архив релиза [v1.0.0](https://github.com/StudiaHive/MultStudio/releases/tag/v1.0.0) (исходники) или клонировать тег `v1.0.0`.
2. Запустить `install_windows.bat` и дождаться конца. Это сборка, один раз.
3. Положить чекпоинт мультфильма, файл `.safetensors`, в папку `models\sd`.
4. Запустить `launch_windows.bat`.

Веса WanGP и FramePack в git не входят: при первой генерации они скачиваются сами в `models\cache` и `engines\wangp\ckpts`. Стиль кадра выбираете вы, поэтому чекпоинт Stable Diffusion кладётся вручную.

Пути уже прописаны относительно папки пакета. Отдельные каталоги трёх репозиториев указывать не нужно.

## Как стыкуется

Фото и фраза без изменений идут в Stable Diffusion, он пишет `keyframe.png`. Тот же файл и та же фраза идут в WanGP. FFmpeg снимает последний кадр. FramePack держит героя на длинном плане. FFmpeg склеивает ролики.

Промпт не переписывается. Улучшатели промпта WanGP выключены.
