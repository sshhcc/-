@echo off
chcp 65001 >nul
echo ========================================
echo   大学生就业指导 Agent v3.0
echo   多模型 + RAG + AI语音 + Agent编排
echo ========================================
echo.

cd /d "%~dp0"

:: 检查虚拟环境
if not exist "AGENT\Scripts\python.exe" (
    echo [错误] 未找到虚拟环境，请先运行安装脚本
    pause
    exit /b 1
)

:: 检查 .env 文件
if not exist ".env" (
    echo [提示] 未找到 .env 文件，复制模板...
    copy .env.template .env >nul
    echo [提示] 请编辑 .env 文件配置API密钥后重新运行
    start notepad .env
    pause
    exit /b 0
)

echo [启动] 正在启动 Streamlit 应用...
echo [提示] 浏览器打开后，请先在"设置"页面配置API密钥
echo [提示] 访问地址: http://localhost:8501
echo.

AGENT\Scripts\streamlit run app.py --server.port 8501 --server.address localhost

pause
