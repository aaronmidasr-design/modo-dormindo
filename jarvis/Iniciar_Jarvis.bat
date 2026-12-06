@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".instalado" (call Instalar_Tudo.bat & exit /b)
for /f "delims=" %%p in ('powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')"') do set "PATH=%%p"
set "PY=python"
py -3.12 -c "import sys" >nul 2>nul && set "PY=py -3.12"
%PY% -m pip install -q --disable-pip-version-check -r requirements.txt >nul 2>nul
ollama list >nul 2>nul || (start "" /min ollama serve & timeout /t 6 >nul)
for /f "delims=" %%w in ('%PY% -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"') do set "PYW=%%w"
if exist "%PYW%" (
  start "" "%PYW%" jarvis_janela.py
) else (
  %PY% jarvis_janela.py
)
