$ErrorActionPreference = 'Stop'
try {
    $source = $PSScriptRoot
    $dest = Join-Path $env:LOCALAPPDATA 'Nagashar'
    # Use an existing Windows Python installation; no admin or pip needed.
    $python = $null
    foreach ($candidate in @('py','python')) {
        if (-not (Get-Command $candidate -ErrorAction SilentlyContinue)) { continue }
        $args2 = @('-c','import sys,tkinter; assert sys.version_info >= (3,10); print(sys.executable)')
        if ($candidate -eq 'py') { $args2 = @('-3') + $args2 }
        try {
            $out = & $candidate @args2 2>$null
            if ($LASTEXITCODE -eq 0 -and $out) {
                $path = [string]($out | Select-Object -Last 1)
                $w = Join-Path (Split-Path -Parent $path) 'pythonw.exe'
                if (Test-Path -LiteralPath $w) { $python = $w; break }
            }
        } catch { continue }
    }
    if (-not $python) { throw 'Нужен Python 3.10+ для Windows с Tkinter. Установите с python.org, затем повторите install.cmd.' }
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $save = Join-Path $dest 'nagashar_save.json'
    if (Test-Path -LiteralPath $save) {
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
        Copy-Item -LiteralPath $save -Destination (Join-Path $dest "nagashar_save.backup-$stamp.json")
    } else {
        foreach ($candidate in @((Join-Path $source 'nagashar_save.json'),(Join-Path $source 'dist\nagashar_save.json'))) {
            if (Test-Path -LiteralPath $candidate) { Copy-Item -LiteralPath $candidate -Destination $save; break }
        }
    }
    foreach ($name in @('run.py','nagashar.ico','nagashar_icon.png','citadel.png','arcane.png','README.md','VERSION.txt')) {
        $from = Join-Path $source $name
        $to = Join-Path $dest $name
        if ($from -ne $to) { Copy-Item -LiteralPath $from -Destination $to -Force }
    }
    Copy-Item -LiteralPath (Join-Path $source 'nagashar') -Destination (Join-Path $dest 'nagashar') -Recurse -Force
    $shell = New-Object -ComObject WScript.Shell
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $shortcut = $shell.CreateShortcut((Join-Path $desktop 'Нагашар.lnk'))
    $shortcut.TargetPath = $python
    $shortcut.Arguments = '"' + (Join-Path $dest 'run.py') + '"'
    $shortcut.WorkingDirectory = $dest
    $shortcut.IconLocation = (Join-Path $dest 'nagashar.ico') + ',0'
    $shortcut.Description = 'Нагашар — Gothic Edition 1.6.0'
    $shortcut.Save()
    Write-Host 'Готово! Ярлык «Нагашар» создан на рабочем столе.' -ForegroundColor Green
    Write-Host "Папка приложения и сохранения: $dest"
    Start-Process -FilePath $python -ArgumentList ('"' + (Join-Path $dest 'run.py') + '"') -WorkingDirectory $dest
    exit 0
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
