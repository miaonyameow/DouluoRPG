@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
title Douluo AI RPG v0.5.9

cd /d "%~dp0"

echo ========================================================
echo   斗罗手记 AI 跑团  v0.5.9  一键启动器
echo ========================================================
echo.

set "VENV_PY=%~dp0backend\.venv\Scripts\python.exe"

if exist "%VENV_PY%" (
    "%VENV_PY%" -c "import google.auth.transport.requests" >nul 2>&1
    if errorlevel 1 (
        "%VENV_PY%" -m pip install -r "%~dp0backend\requirements.txt"
        if errorlevel 1 exit /b 1
    )
)

if not exist "%VENV_PY%" (
    echo [1/3] 首次运行：正在检测本机 Python 环境...
    set "SYS_PY="
    py -3 --version >nul 2>&1
    if !errorlevel! equ 0 (
        set "SYS_PY=py -3"
    ) else (
        python --version >nul 2>&1
        if !errorlevel! equ 0 (
            set "SYS_PY=python"
        )
    )

    if "!SYS_PY!"=="" (
        echo.
        echo [错误] 未检测到 Python 3.10+ 环境！
        echo 请前往 https://www.python.org/downloads/ 下载安装 Python 3.10 或更高版本，
        echo 安装时务必勾选 "Add python.exe to PATH"，然后重新双击本脚本。
        echo.
        pause
        exit /b 1
    )

    echo [2/3] 正在创建独立运行环境 backend\.venv ...
    !SYS_PY! -m venv "%~dp0backend\.venv"
    if !errorlevel! neq 0 (
        echo [错误] 创建虚拟环境失败，请检查 Python 安装是否完整。
        pause
        exit /b 1
    )

    echo [3/3] 正在安装运行依赖（仅首次运行需要，请稍候）...
    "%VENV_PY%" -m pip install --upgrade pip >nul 2>&1
    "%VENV_PY%" -m pip install -r "%~dp0backend\requirements.txt"
    if !errorlevel! neq 0 (
        echo [提示] 默认源安装较慢或失败，正在自动切换清华镜像源重试...
        "%VENV_PY%" -m pip install -r "%~dp0backend\requirements.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple
        if !errorlevel! neq 0 (
            echo [错误] 依赖安装失败，请检查网络连接后重试。
            pause
            exit /b 1
        )
    )
    echo.
    echo [完成] 运行环境初始化成功！
    echo.
)

set "PORT=8000"
for /f %%p in ('powershell -NoProfile -Command "$p=8000; while($p -le 8020){ try { $l=[System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback,$p); $l.Start(); $l.Stop(); Write-Output $p; break } catch { $p++ } }"') do set "PORT=%%p"

set "GAME_URL=http://127.0.0.1:%PORT%"

echo [启动中] 游戏服务地址：%GAME_URL%
echo [提示]   服务就绪后将自动打开默认浏览器。
echo [提示]   游玩期间请勿关闭本窗口；按 Ctrl+C 或关闭窗口即可安全退出。
echo.

start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 40;$i++){ Start-Sleep -Milliseconds 500; try { $r=Invoke-WebRequest -Uri '%GAME_URL%/api/health' -UseBasicParsing -TimeoutSec 1; if($r.StatusCode -eq 200){ Start-Process '%GAME_URL%'; break } } catch {} }"

"%VENV_PY%" -m uvicorn app.main:app --app-dir "%~dp0backend" --host 127.0.0.1 --port %PORT%

echo.
echo 服务已停止。
pause
