@echo off
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python launcher "py" not found. Please install Python 3.9+ from python.org
    echo         and check "Add python.exe to PATH" / "py launcher" during setup.
    pause
    exit /b 1
)

if not exist s2t_selection.py (
    echo [ERROR] s2t_selection.py must be in the same folder as this file.
    pause
    exit /b 1
)

echo === Installing packages ===
py -m pip install --upgrade pip
py -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail

echo === Building exe ===
py -m PyInstaller --noconsole --onefile --clean --name S2T_Selection --icon assets\s2t_icon.ico --add-data "assets\s2t_icon.ico;assets" --collect-data opencc --hidden-import pystray._win32 s2t_selection.py
if errorlevel 1 goto fail

echo.
echo === Done ===
echo Output: %~dp0dist\S2T_Selection.exe
explorer "%~dp0dist"
pause
exit /b 0

:fail
echo.
echo [ERROR] Build failed. Please check the messages above.
pause
exit /b 1
