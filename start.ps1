#requires -Version 5.1
<#
.SYNOPSIS
    安装项目依赖，启动 FastAPI 与 Vite，按 Ctrl+C 停止两个服务。
#>
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$backend = Join-Path $PSScriptRoot 'backend'
$frontend = Join-Path $PSScriptRoot 'frontend'
$venv = Join-Path $backend '.venv'
$python = Join-Path $venv 'Scripts\python.exe'

$node = Get-Command node.exe -ErrorAction SilentlyContinue
$npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $node -or -not $npm) { throw '请先安装带 npm 的 Node.js，然后重新打开 PowerShell。' }
& $node.Source -e "const n = Number(process.versions.node.split('.')[0]); process.exit(n === 20 || n >= 22 ? 0 : 1)"
if ($LASTEXITCODE -ne 0) { throw '请使用 Node.js 20.x 或 22 及以上版本。' }

$listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
foreach ($port in 8000, 5173) {
    if ($listeners.Port -contains $port) { throw "端口 $port 已被占用。请先关闭占用它的服务，再次启动。" }
}

if (-not (Test-Path -LiteralPath $python)) {
    $basePython = Get-Command py.exe -ErrorAction SilentlyContinue
    $launcherArgs = @('-3')
    if (-not $basePython) {
        $basePython = Get-Command python.exe -ErrorAction SilentlyContinue
        $launcherArgs = @()
    }
    if (-not $basePython) { throw '请安装带 venv 和 pip 的 Python 3.10 或更高版本，然后重新打开 PowerShell。' }
    & $basePython.Source @launcherArgs -c "import sys; sys.exit(sys.version_info < (3, 10))"
    if ($LASTEXITCODE -ne 0) { throw '创建虚拟环境需要 Python 3.10 或更高版本。' }
    Write-Host '正在创建 backend\.venv ...'
    & $basePython.Source @launcherArgs -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw '创建 Python 虚拟环境失败。' }
}
& $python -c "import sys; sys.exit(sys.version_info < (3, 10))"
if ($LASTEXITCODE -ne 0) { throw 'backend\.venv 需要可运行的 Python 3.10 或更高版本。' }

$requirements = Join-Path $backend 'requirements.txt'
$pythonStamp = Join-Path $venv '.workbench-requirements'
$pythonHash = (Get-FileHash -LiteralPath $requirements).Hash
if (-not (Test-Path -LiteralPath (Join-Path $venv 'Scripts\uvicorn.exe')) -or
    (Get-Content -LiteralPath $pythonStamp -Raw -ErrorAction SilentlyContinue) -ne $pythonHash) {
    Write-Host '正在安装后端依赖 ...'
    & $python -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('pip') is None)"
    if ($LASTEXITCODE -ne 0) {
        & $python -m ensurepip
        if ($LASTEXITCODE -ne 0) { throw '无法为项目虚拟环境安装 pip。' }
    }
    & $python -m pip install --disable-pip-version-check -r $requirements
    if ($LASTEXITCODE -ne 0) { throw '后端依赖安装失败，请检查上方 pip 输出后重试。' }
    Set-Content -LiteralPath $pythonStamp -Value $pythonHash -Encoding ascii -NoNewline
}

$npmStamp = Join-Path $frontend 'node_modules\.workbench-dependencies'
$manifests = (Join-Path $frontend 'package.json'), (Join-Path $frontend 'package-lock.json')
$nodeAbi = & $node.Source -p 'process.versions.modules'
$npmHash = ((Get-FileHash -LiteralPath $manifests).Hash -join '-') + '-' + $nodeAbi
if (-not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules\vite\bin\vite.js')) -or
    (Get-Content -LiteralPath $npmStamp -Raw -ErrorAction SilentlyContinue) -ne $npmHash) {
    Write-Host '正在按 package-lock.json 安装前端依赖 ...'
    & $npm.Source --prefix $frontend ci --include=dev --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw '前端依赖安装失败，请检查上方 npm 输出后重试。' }
    Set-Content -LiteralPath $npmStamp -Value $npmHash -Encoding ascii -NoNewline
}

$runService = {
    param($directory, $executable, $serviceArgs)
    Set-Location -LiteralPath $directory
    & $executable @serviceArgs 2>&1 | ForEach-Object { $_.ToString() }
    if ($LASTEXITCODE -ne 0) { throw "服务退出，退出码 $LASTEXITCODE" }
}

$jobs = @()
try {
    $apiArgs = @('-m', 'uvicorn', 'app.main:app', '--reload', '--host', '127.0.0.1', '--port', '8000')
    $uiArgs = @('node_modules/vite/bin/vite.js', '--strictPort')
    $jobs += Start-Job -Name WorkbenchAPI -ScriptBlock $runService -ArgumentList $backend, $python, $apiArgs
    $jobs += Start-Job -Name WorkbenchUI -ScriptBlock $runService -ArgumentList $frontend, $node.Source, $uiArgs
    $deadline = (Get-Date).AddSeconds(45)
    $ready = $false
    while (($jobs.State -notcontains 'Failed') -and ($jobs.State -notcontains 'Completed')) {
        Receive-Job -Job $jobs
        if (-not $ready) {
            try {
                # 后端开始接收请求后再检查前端代理，避免正常冷启动产生代理报错。
                $null = Invoke-RestMethod -UseBasicParsing -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 2
                $page = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:5173/' -TimeoutSec 2
                $health = Invoke-RestMethod -UseBasicParsing -Uri 'http://127.0.0.1:5173/api/health' -TimeoutSec 2
                $ready = $page.Content.Contains('id="app"') -and $health.status -eq 'ok'
            } catch {
                $ready = $false
            }
            if ($ready) {
                Write-Host '工作台已就绪  http://127.0.0.1:5173' -ForegroundColor Green
                Write-Host 'API 文档      http://127.0.0.1:8000/docs'
                Write-Host '保持此窗口打开，按 Ctrl+C 停止两个服务。'
            } elseif ((Get-Date) -ge $deadline) {
                throw '工作台未在 45 秒内通过页面和 API 健康检查，请查看上方日志。'
            }
        }
        Wait-Job -Job $jobs -Any -Timeout 1 | Out-Null
    }
    Receive-Job -Job $jobs
    throw '工作台服务已退出，请查看上方日志。'
} finally {
    if ($jobs.Count -gt 0) {
        Stop-Job -Job $jobs
        Remove-Job -Job $jobs -Force
    }
}
