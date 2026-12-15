@echo off
rem VoxCPM2 GGUF ses motoru: llama.cpp-omni (voxcpm2-cli) derle, Q8 modeli indir, senin sesinle test et.
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist results\logs mkdir results\logs
set LOG=%~dp0results\logs\11_ses_motoru.log
set SRC=%~dp0.cache\llama.cpp-omni
set MDL=%~dp0.cache\voxcpm2-gguf
echo [%date% %time%] basladi > "%LOG%"

rem --- Visual Studio derleyici ortami
set VSV="C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if not exist %VSV% (echo VS Build Tools bulunamadi >> "%LOG%" & echo VS Build Tools bulunamadi & pause & exit /b 1)
call %VSV% >nul
rem --- CUDA (yeniden baslatmadan da bulunsun)
for /d %%d in ("C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v*") do set "CUDA_PATH=%%~fd"
if "%CUDA_PATH%"=="" (echo CUDA bulunamadi >> "%LOG%" & echo CUDA bulunamadi & pause & exit /b 1)
set "PATH=%CUDA_PATH%\bin;%PATH%"
echo CUDA_PATH=%CUDA_PATH% >> "%LOG%"
where cmake >> "%LOG%" 2>&1
nvcc --version >> "%LOG%" 2>&1

echo === 1/3 Kaynak kod (llama.cpp-omni) ===
if not exist "%SRC%\.git" git clone --depth 1 https://github.com/tc-mb/llama.cpp-omni.git "%SRC%" >> "%LOG%" 2>&1
git -C "%SRC%" log -1 --format="commit %%H" >> "%LOG%" 2>&1
python scripts\ses_motoru_yamasi.py "%SRC%" >> "%LOG%" 2>&1

echo === 2/3 Derleme (RTX 4050 = sm_89), ~10-15 dk ===
cmake -S "%SRC%" -B "%SRC%\build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DLLAMA_CURL=OFF >> "%LOG%" 2>&1
cmake --build "%SRC%\build" --target voxcpm2-cli -j >> "%LOG%" 2>&1
set EXE=
for /r "%SRC%\build" %%f in (voxcpm2-cli.exe) do if exist "%%f" set "EXE=%%f"
if "%EXE%"=="" (echo Derleme basarisiz, ayrinti: %LOG% & echo derleme basarisiz >> "%LOG%" & pause & exit /b 1)
echo EXE=%EXE% >> "%LOG%"

echo === 3/3 Model (Q8 BaseLM 1.7 GB + Acoustic 1.8 GB) ===
python -c "from huggingface_hub import hf_hub_download as d; [print(d('DennisHuang648/VoxCPM2-GGUF', f, local_dir=r'%MDL%')) for f in ('VoxCPM2-BaseLM-Q8_0.gguf','VoxCPM2-Acoustic-F16.gguf')]" >> "%LOG%" 2>&1
if not exist "%MDL%\VoxCPM2-Acoustic-F16.gguf" (echo Model indirilemedi & pause & exit /b 1)

rem --- sunucu ayari
if not exist .private mkdir .private
if exist .private\ses_ayar.cmd (echo Mevcut ses ayarlari korundu. & exit /b 0)
(
echo set GIP_TTS=voxcpm_cli
echo set "GIP_VOXCPM_CLI=%EXE%"
echo set "GIP_VOXCPM_BASE=%MDL%\VoxCPM2-BaseLM-Q8_0.gguf"
echo set "GIP_VOXCPM_ACOUSTIC=%MDL%\VoxCPM2-Acoustic-F16.gguf"
echo set "PATH=%CUDA_PATH%\bin;%%PATH%%"
) > .private\ses_ayar.cmd

echo === Test: senin sesinle iki cumle ===
python scripts\ses_testi.py >> "%LOG%" 2>&1
type "%LOG%" | findstr /c:"TEST"
echo.
echo Bitti. Test sesleri: .private\voice_cache\test_*.wav  (dinle)
echo Sonra agent_baslat.cmd'yi kapatip yeniden ac.
pause
