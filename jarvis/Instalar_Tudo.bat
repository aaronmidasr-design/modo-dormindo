@echo off
chcp 65001 >nul
title Instalando o JARVIS
cd /d "%~dp0"
echo ==================================================
echo   Instalador do JARVIS
echo ==================================================
echo.

call :refresh
call :tem_python
if errorlevel 1 (
  echo [1/4] Instalando o Python 3.12...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  call :refresh
  call :tem_python || (echo. & echo Nao consegui instalar o Python. Instale em python.org marcando "Add to PATH". & pause & exit /b 1)
) else (
  echo [1/4] Python ja instalado.
)

where ollama >nul 2>nul
if errorlevel 1 (
  echo [2/4] Instalando o Ollama...
  winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
  call :refresh
  if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "PATH=%LOCALAPPDATA%\Programs\Ollama;%PATH%"
  where ollama >nul 2>nul || (echo. & echo Nao consegui instalar o Ollama. Baixe em ollama.com. & pause & exit /b 1)
) else (
  echo [2/4] Ollama ja instalado.
)

echo [3/4] Instalando as bibliotecas do Jarvis (pode demorar uns minutos)...
%PY% -m pip install --upgrade pip >nul
%PY% -m pip install -r requirements.txt || (echo. & echo Falhou instalar as bibliotecas. & pause & exit /b 1)

echo [4/4] Baixando o modelo de visao (uns 3 GB)...
ollama list >nul 2>nul || (start "" /min ollama serve & timeout /t 6 >nul)
ollama pull qwen3-vl:4b-instruct || (echo. & echo Falhou baixar o modelo. & pause & exit /b 1)

echo ok> .instalado
echo.
echo ==================================================
echo   Tudo instalado! Abrindo a janela do JARVIS...
echo ==================================================
echo.
call Iniciar_Jarvis.bat
exit /b 0

:refresh
for /f "delims=" %%p in ('powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')"') do set "PATH=%%p"
exit /b 0

:tem_python
set "PY="
py -3.12 -c "import sys" >nul 2>nul && (set "PY=py -3.12" & exit /b 0)
python -c "import sys; sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,13) else 1)" >nul 2>nul && (set "PY=python" & exit /b 0)
py -3.13 -c "import sys" >nul 2>nul && (set "PY=py -3.13" & exit /b 0)
py -3.11 -c "import sys" >nul 2>nul && (set "PY=py -3.11" & exit /b 0)
py -3.10 -c "import sys" >nul 2>nul && (set "PY=py -3.10" & exit /b 0)
exit /b 1
