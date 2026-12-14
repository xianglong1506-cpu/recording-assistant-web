@echo off
chcp 65001 >nul
rem 录音分析助手 - 静默无黑框启动（Windows 网页版）
set "ROOT=%~dp0"
if exist "%ROOT%portable\start_web.py" goto run
set "ROOT=%~dp0..\"
:run
cd /d "%ROOT%"
set "WORKBENCH_SILENT=1"
if exist "%ROOT%python\pythonw.exe" (
  start "" /B "%ROOT%python\pythonw.exe" "%ROOT%portable\start_web.py"
  exit /b 0
)
set "PY=%ROOT%python\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%ROOT%portable\start_web.py"
if errorlevel 1 (
  echo.
  echo [错误] 启动失败，请查看 data\startup.log 或把本窗口内容截图反馈。
  pause
)
