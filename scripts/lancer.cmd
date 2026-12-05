@echo off
rem Lance monKu en local (verifications, choix du port, serveur, navigateur) : voir scripts\lancer.py
title monKu - serveur local
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
if not exist ".venv\Scripts\python.exe" (
  echo [ERREUR] Environnement Python introuvable : %CD%\.venv
  echo Creez-le : python -m venv .venv puis .venv\Scripts\pip install -r requirements.txt
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scripts\lancer.py
if errorlevel 1 pause
