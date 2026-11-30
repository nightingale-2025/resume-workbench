<#
.SYNOPSIS
    一键启动 Resume Workbench 前后端服务（FastAPI :8000 + Vue 3 Vite :5173）
#>

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "=== 启动 Resume Workbench 后端 (http://127.0.0.1:8000) ===" -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000"

Start-Sleep -Seconds 2
Write-Host "=== 启动 Resume Workbench 前端 (http://127.0.0.1:5173) ===" -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm run dev"

Write-Host "`n已在新窗口启动前后端服务：" -ForegroundColor Yellow
Write-Host "  前端工作台：http://127.0.0.1:5173"
Write-Host "  后端接口文档：http://127.0.0.1:8000/docs"
