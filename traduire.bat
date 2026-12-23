@echo off
rem Traduction locale d'un chapitre : traduire.bat <serie> <chapitre> [--relire]
rem Utilise le meme Python que l'appli clean (PyTorch pour la carte graphique deja installe).
setlocal
set "PY="
if defined TRAD_PYTHON set "PY=%TRAD_PYTHON%"
if not defined PY if exist "%~dp0..\clean\.venv\Scripts\python.exe" set "PY=%~dp0..\clean\.venv\Scripts\python.exe"
if not defined PY if exist "%USERPROFILE%\sdenv\.venv\Scripts\python.exe" set "PY=%USERPROFILE%\sdenv\.venv\Scripts\python.exe"
if not defined PY (
  echo Python de l'appli clean introuvable. Lance d'abord installer.bat dans clean.
  exit /b 1
)
"%PY%" "%~dp0outils\traduire_local.py" %*
