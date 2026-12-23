@echo off
title Traduction
cd /d "%~dp0"
set "PY="
if defined TRAD_PYTHON set "PY=%TRAD_PYTHON%"
if not defined PY if exist "%~dp0..\clean\.venv\Scripts\python.exe" set "PY=%~dp0..\clean\.venv\Scripts\python.exe"
if not defined PY if exist "%USERPROFILE%\sdenv\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\sdenv\.venv\Scripts\python.exe"
if not defined PY (echo Python de l'appli clean introuvable. & pause & exit /b 1)
echo Demarrage de Traduction... (ne ferme pas cette fenetre pendant que tu utilises l'app)
"%PY%" app.py
pause
