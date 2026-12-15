@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set OPENBLAS_NUM_THREADS=1
if not exist results\logs mkdir results\logs
echo === E10: decoder karsilastirmasi (Ollama) ===
python scripts\experiments\e10_decoder.py > results\logs\6_e10.log 2>&1
type results\logs\6_e10.log
echo.
echo === Asistan konusma metinleri ===
python scripts\assistant_demo.py --no-voice > results\logs\7_asistan.log 2>&1
type results\logs\7_asistan.log
echo.
echo Bitti. Bu pencereyi kapatabilirsin.
pause
