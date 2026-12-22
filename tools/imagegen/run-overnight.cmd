@echo off
rem Starts (or resumes) the AI picture run; output goes to data\aigen\run.log. Used by the MealPrepImageGen task.
cd /d "%~dp0"
".venv\Scripts\python.exe" gen.py >> "..\..\data\aigen\run.log" 2>&1
