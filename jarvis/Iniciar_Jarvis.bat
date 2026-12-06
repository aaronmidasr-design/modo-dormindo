@echo off
chcp 65001 >nul
title JARVIS
cd /d "%~dp0"

where python >nul 2>nul || (echo Python nao encontrado. Instale em python.org e marque "Add to PATH". & pause & exit /b)
where ollama >nul 2>nul || (echo Ollama nao encontrado. Instale em ollama.com. & pause & exit /b)

if not exist ".instalado" (
  echo Instalando dependencias, so na primeira vez...
  python -m pip install -r requirements.txt || (pause & exit /b)
  echo Baixando o modelo de visao, ~3 GB...
  ollama pull qwen3-vl:4b-instruct || (pause & exit /b)
  echo ok> .instalado
)

python jarvis.py
pause
