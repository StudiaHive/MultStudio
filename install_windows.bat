@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul
title МультСтудия — сборка

echo.
echo МультСтудия собирает портативную среду прямо в этой папке.
echo В Windows ничего отдельно ставить не нужно.
echo Первый запуск долгий: качаются Python, Git, FFmpeg и библиотеки трёх движков.
echo.

set "ROOT=%~dp0"
set "PY=%ROOT%runtime\python\python.exe"
if not exist "%ROOT%runtime\installers" mkdir "%ROOT%runtime\installers"

echo [1/6] Git
if not exist "%ROOT%runtime\git\cmd\git.exe" (
  curl -L --fail --retry 3 -o "%ROOT%runtime\installers\mingit.zip" "https://github.com/git-for-windows/git/releases/download/v2.47.1.windows.1/MinGit-2.47.1-64-bit.zip"
  if errorlevel 1 goto fail
  mkdir "%ROOT%runtime\git"
  tar -xf "%ROOT%runtime\installers\mingit.zip" -C "%ROOT%runtime\git"
  if not exist "%ROOT%runtime\git\cmd\git.exe" goto fail
)

echo [2/6] Python 3.11
if not exist "%PY%" (
  mkdir "%ROOT%runtime\python"
  curl -L --fail --retry 3 -o "%ROOT%runtime\installers\python-3.11.9-amd64.exe" "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe"
  if errorlevel 1 goto fail
  "%ROOT%runtime\installers\python-3.11.9-amd64.exe" /quiet InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_test=0 Include_doc=0 Include_pip=1 Shortcuts=0 "TargetDir=%ROOT%runtime\python"
  if not exist "%PY%" goto fail
)

set "PATH=%ROOT%runtime\git\cmd;%ROOT%runtime\python;%ROOT%runtime\python\Scripts;%PATH%"

echo [3/6] FFmpeg
if not exist "%ROOT%runtime\ffmpeg\ffmpeg.exe" (
  curl -L --fail --retry 3 -o "%ROOT%runtime\installers\ffmpeg.zip" "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
  if errorlevel 1 goto fail
  mkdir "%ROOT%runtime\ffmpeg-src"
  tar -xf "%ROOT%runtime\installers\ffmpeg.zip" -C "%ROOT%runtime\ffmpeg-src"
  mkdir "%ROOT%runtime\ffmpeg"
  for /f "delims=" %%F in ('dir /b /s "%ROOT%runtime\ffmpeg-src\ffmpeg.exe"') do copy /y "%%F" "%ROOT%runtime\ffmpeg\ffmpeg.exe" >nul
  if not exist "%ROOT%runtime\ffmpeg\ffmpeg.exe" goto fail
)

echo [4/6] FramePack
if not exist "%ROOT%runtime\framepack\Scripts\python.exe" (
  "%PY%" -m venv "%ROOT%runtime\framepack"
  if errorlevel 1 goto fail
)
"%ROOT%runtime\framepack\Scripts\python.exe" -m pip install -U pip
"%ROOT%runtime\framepack\Scripts\python.exe" -m pip install torch==2.6.0 torchvision==0.21.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu126
if errorlevel 1 goto fail
"%ROOT%runtime\framepack\Scripts\python.exe" -m pip install -r "%ROOT%engines\framepack\requirements.txt"
if errorlevel 1 goto fail

echo [5/6] WanGP
if not exist "%ROOT%runtime\wangp\Scripts\python.exe" (
  "%PY%" -m venv "%ROOT%runtime\wangp"
  if errorlevel 1 goto fail
)
"%ROOT%runtime\wangp\Scripts\python.exe" -m pip install -U pip
"%ROOT%runtime\wangp\Scripts\python.exe" -m pip install torch==2.10.0 torchvision==0.25.0 torchaudio==2.10.0 --index-url https://download.pytorch.org/whl/cu130
if errorlevel 1 goto fail
"%ROOT%runtime\wangp\Scripts\python.exe" -m pip install -r "%ROOT%engines\wangp\requirements.txt"
if errorlevel 1 goto fail
"%ROOT%runtime\wangp\Scripts\python.exe" -m pip install -U "triton-windows>=3.7.0.post26,<=3.7.1.post27"
"%ROOT%runtime\wangp\Scripts\python.exe" -m pip uninstall -y sageattention
"%ROOT%runtime\wangp\Scripts\python.exe" -m pip install "https://github.com/deepbeepmeep/SageGP/releases/download/v1.0.2/sagegp-1.0.2+cu130torch2.10.0andhigher-cp310-abi3-win_amd64.whl"
"%ROOT%runtime\wangp\Scripts\python.exe" -m pip install "https://github.com/deepbeepmeep/kernels/releases/download/Flash2/flash_attn-2.8.3-cp311-cp311-win_amd64.whl"
"%ROOT%runtime\wangp\Scripts\python.exe" -m pip install --no-deps "https://github.com/deepbeepmeep/WGPKernels/releases/download/v1.5.1/wgpkernels-1.5.1%%2Bcu130-py3-none-win_amd64.whl"

echo [6/6] Stable Diffusion
if not exist "%ROOT%engines\sd\venv\Scripts\python.exe" (
  "%PY%" -m venv "%ROOT%engines\sd\venv"
  if errorlevel 1 goto fail
)
"%ROOT%engines\sd\venv\Scripts\python.exe" -m pip install -U pip
pushd "%ROOT%engines\sd"
"%ROOT%engines\sd\venv\Scripts\python.exe" -c "from modules import launch_utils; launch_utils.prepare_environment()"
if errorlevel 1 (
  popd
  goto fail
)
popd

echo ok>"%ROOT%runtime\STAMP.txt"
echo.
echo Сборка готова.
echo Чекпоинт мультфильма положите в папку models\sd
echo Дальше запускайте launch_windows.bat
echo Веса WanGP и FramePack докачаются сами при первой генерации.
echo.
pause
exit /b 0

:fail
echo.
echo Сборка остановилась. Текст ошибки выше. Окно можно закрыть после просмотра.
pause
exit /b 1
