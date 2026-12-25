@echo off
chcp 936 >nul
cd /d "%~dp0"
echo ==========================================
echo   SurveyCalcPro 一键重新打包
echo ==========================================
python -m PyInstaller --noconfirm --clean --onefile --windowed --name SurveyCalcPro --icon "assets\app_icon.ico" --add-data "assets;assets" --add-data "src\style.qss;." --distpath "." --workpath "build" --specpath "." "src\main.py"
echo.
echo 打包完成：SurveyCalcPro.exe
pause
