@echo off
rem Opens the settings file (.env) in Notepad. Save it, then restart ScrapeDesk.
cd /d "%~dp0"
if not exist .env copy .env.example .env >nul
start "" notepad .env
