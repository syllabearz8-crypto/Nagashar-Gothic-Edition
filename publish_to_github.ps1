# Nagashar Gothic Edition 1.6.0 — publish to a private GitHub repository
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$RepoName = "Nagashar-Gothic-Edition"
$ExpectedVersion = "1.6.0"

function Require-Command([string]$Name, [string]$InstallHint) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Write-Host "Не найдена команда '$Name'." -ForegroundColor Yellow
        Write-Host $InstallHint
        throw "Установите требуемую программу и запустите этот файл ещё раз."
    }
}

try {
    Write-Host ""
    Write-Host "=== Nagashar Gothic Edition ${ExpectedVersion}: публикация в GitHub ===" -ForegroundColor Cyan
    Write-Host "Будет создан приватный репозиторий: $RepoName"
    Write-Host "Папка проекта: $PSScriptRoot"
    Write-Host ""

    Require-Command "git" "Установите Git for Windows: https://git-scm.com/download/win"
    Require-Command "gh" "Установите GitHub CLI: winget install --id GitHub.cli -e"

    Push-Location $PSScriptRoot
    try {
        if (-not (Test-Path ".\run.py") -or -not (Test-Path ".\nagashar") -or -not (Test-Path ".\VERSION.txt")) {
            throw "Не найдены run.py, пакет nagashar и VERSION.txt. Запускайте скрипт из распакованной папки проекта."
        }

        # Read UTF-8 explicitly. Extract only the semantic version, not the whole
        # multi-line Russian VERSION.txt file.
        $versionText = [System.IO.File]::ReadAllText((Join-Path $PSScriptRoot "VERSION.txt"), [System.Text.Encoding]::UTF8)
        $versionMatch = [regex]::Match($versionText, '(?<!\d)(\d+\.\d+\.\d+)(?!\d)')
        if (-not $versionMatch.Success) {
            throw "Не удалось определить номер версии из VERSION.txt."
        }
        $version = $versionMatch.Groups[1].Value
        if ($version -ne $ExpectedVersion) {
            throw "В архиве обнаружена версия $version, а этот пакет предназначен для $ExpectedVersion. Не продолжайте публикацию."
        }
        Write-Host "Версия проекта проверена: $version" -ForegroundColor Green

        # Browser-based GitHub CLI authentication, if not already logged in.
        & gh auth status --hostname github.com *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Сейчас откроется браузер для входа в GitHub." -ForegroundColor Yellow
            & gh auth login --hostname github.com --git-protocol https --web
            if ($LASTEXITCODE -ne 0) {
                throw "Авторизация не завершена. Повторите: gh auth login --hostname github.com --git-protocol https --web"
            }
        }

        & gh auth status --hostname github.com
        if ($LASTEXITCODE -ne 0) { throw "GitHub CLI не авторизован. Выполните gh auth login." }

        $owner = (& gh api user --jq .login | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($owner)) {
            throw "Не удалось определить имя пользователя GitHub."
        }
        $fullName = "$owner/$RepoName"

        if (-not (Test-Path ".\.git")) {
            & git init
            if ($LASTEXITCODE -ne 0) { throw "git init завершился с ошибкой." }
        }

        # Set commit identity locally for this repository only.
        # Use GitHub's noreply address so commits are attributed to the
        # authenticated GitHub account without exposing a personal email.
        $githubUserId = (& gh api user --jq .id | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($githubUserId)) {
            throw "Не удалось получить ID аккаунта GitHub для настройки автора коммитов."
        }
        $gitAuthorEmail = "$githubUserId+$owner@users.noreply.github.com"
        & git config --local user.name $owner
        if ($LASTEXITCODE -ne 0) { throw "Не удалось настроить имя автора Git." }
        & git config --local user.email $gitAuthorEmail
        if ($LASTEXITCODE -ne 0) { throw "Не удалось настроить email автора Git." }
        Write-Host "Автор коммитов настроен для GitHub: $owner" -ForegroundColor Green

        & git branch -M main
        if ($LASTEXITCODE -ne 0) { throw "Не удалось установить ветку main." }

        & git add -A
        if ($LASTEXITCODE -ne 0) { throw "git add завершился с ошибкой." }

        & git diff --cached --quiet
        $diffExit = $LASTEXITCODE
        if ($diffExit -eq 1) {
            & git commit -m "Initial import: Nagashar Gothic Edition $version"
            if ($LASTEXITCODE -ne 0) { throw "Не удалось создать начальный коммит." }
        } elseif ($diffExit -gt 1) {
            throw "Не удалось проверить подготовленные файлы."
        } else {
            & git rev-parse --verify HEAD *> $null
            if ($LASTEXITCODE -ne 0) { throw "Нет файлов для первого коммита." }
        }

        # If repo already exists, use it only if private and empty.
        # Capture the native exit code immediately. Do not pipe gh output
        # through Out-String before reading $LASTEXITCODE: that can replace
        # the exit code with the pipeline's success status in PowerShell.
        $visibilityOutput = & gh repo view $fullName --json visibility --jq .visibility 2>$null
        $viewExitCode = $LASTEXITCODE
        $visibility = ($visibilityOutput -join "`n").Trim()
        $repoExists = ($viewExitCode -eq 0)

        if ($repoExists) {
            if ($visibility -ne "PRIVATE") {
                throw "Репозиторий $fullName уже существует и не является приватным. Остановлено для безопасности."
            }

            $remoteUrl = "https://github.com/$fullName.git"
            $currentRemote = (& git remote get-url origin 2>$null | Out-String).Trim()
            if ($LASTEXITCODE -eq 0 -and $currentRemote -ne $remoteUrl) {
                throw "У origin уже задан другой адрес ($currentRemote). Скрипт не будет его менять."
            }
            if ($LASTEXITCODE -ne 0) {
                & git remote add origin $remoteUrl
                if ($LASTEXITCODE -ne 0) { throw "Не удалось добавить remote origin." }
            }

            $remoteHeads = & git ls-remote --heads origin
            if ($LASTEXITCODE -ne 0) { throw "Не удалось проверить удалённый репозиторий." }
            if (-not [string]::IsNullOrWhiteSpace(($remoteHeads | Out-String))) {
                throw "Репозиторий $fullName уже содержит ветки. Чтобы не перезаписать историю, публикация остановлена."
            }

            & git push -u origin main
            if ($LASTEXITCODE -ne 0) { throw "Не удалось отправить main в GitHub." }
        } else {
            Write-Host "Репозиторий ещё не найден. Создаю новый приватный репозиторий..." -ForegroundColor Yellow
            & gh repo create $RepoName --private --source . --remote origin --push
            if ($LASTEXITCODE -ne 0) { throw "GitHub не смог создать приватный репозиторий и отправить main." }
        }

        $localDevelop = & git branch --list develop
        if ([string]::IsNullOrWhiteSpace(($localDevelop | Out-String))) {
            & git switch -c develop
        } else {
            & git switch develop
        }
        if ($LASTEXITCODE -ne 0) { throw "Не удалось переключиться на develop." }

        & git push -u origin develop
        if ($LASTEXITCODE -ne 0) { throw "Не удалось отправить develop в GitHub." }

        Write-Host ""
        Write-Host "ГОТОВО! Приватный репозиторий опубликован:" -ForegroundColor Green
        Write-Host "https://github.com/$fullName" -ForegroundColor Cyan
        Write-Host "Созданы ветки main и develop."
        Write-Host "main содержит исходную сборку $version."
    }
    finally {
        Pop-Location
    }
}
catch {
    Write-Host ""
    Write-Host "ОШИБКА: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Файлы проекта не удалялись. Исправьте причину и запустите скрипт повторно."
    exit 1
}

Write-Host ""
Read-Host "Нажмите Enter для закрытия окна"
