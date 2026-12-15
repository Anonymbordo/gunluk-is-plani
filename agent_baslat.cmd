@echo off
rem Gmail icindeki BILGE panelinin yerel sunucusu: http://127.0.0.1:8765
cd /d "%~dp0"
set PYTHONUTF8=1
set OPENBLAS_NUM_THREADS=1
set GIP_BILGE_DEVICE=cpu
set GIP_TTS=none
rem Ses ayarlari (ses motoru kurulunca .private\ses_ayar.cmd olusturulur)
if exist .private\ses_ayar.cmd call .private\ses_ayar.cmd
echo BILGE yukleniyor (ilk acilis ~30 sn)... Bu pencere acik kaldikca Gmail paneli calisir.
python -m gip.agent_server
pause
