@echo off
cd /d "%~dp0"
set PY=py
%PY% -c "import tkinter" >nul 2>&1 || set PY=python
%PY% -c "import tkinter" >nul 2>&1 || (echo Install Python 3 from python.org first. & goto fail)
%PY% -m venv buildenv || goto fail
buildenv\Scripts\python -m pip install pyinstaller -r requirements.txt || goto fail
buildenv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --name SalvagedComponentNotebook --icon notebook.ico app.py || goto fail
call :findiscc
if not defined ISCC winget install -e --id JRSoftware.InnoSetup
call :findiscc
if not defined ISCC (echo Install Inno Setup from jrsoftware.org, then run this again. & goto fail)
"%ISCC%" setup.iss || goto fail
echo.
echo Ready: SalvagedComponentNotebook_Setup.exe
pause
exit /b
:fail
echo Build failed. See the messages above.
pause
exit /b 1
:findiscc
for %%V in (6 7) do for %%D in ("%ProgramFiles(x86)%" "%ProgramFiles%" "%LOCALAPPDATA%\Programs") do if exist "%%~D\Inno Setup %%V\ISCC.exe" set "ISCC=%%~D\Inno Setup %%V\ISCC.exe"
exit /b
