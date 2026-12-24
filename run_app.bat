@echo off
rem Double-click this file to start the app on Windows.
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto install
echo Preparing the app. This happens once and takes a few minutes.
py -3 -m venv .venv 2>nul || python -m venv .venv 2>nul
if not exist .venv\Scripts\python.exe goto nopython
:install
.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.txt || goto failed
.venv\Scripts\python.exe -m streamlit run app.py --server.address localhost
goto end
:nopython
echo Python was not found. Install Python 3.10 or newer from python.org, then try again.
goto end
:failed
echo The packages could not be installed. Check the internet connection and try again.
:end
pause
