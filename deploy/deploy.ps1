# Локальна публікація з Windows на сервер: git archive -> scp -> sudo update.sh -> рестарт.
# Потрібен SSH-ключ (~/.ssh/discount_bot_deploy) на сервері та sudoers-правило
# NOPASSWD на /usr/local/bin/discount-bot-update (див. DEPLOY.md).
# Запуск:  .\deploy\deploy.ps1
# Інший сервер: .\deploy\deploy.ps1 -ServerIp 1.2.3.4 -User deploy -Port 22
param(
    [string]$ServerIp = '192.168.0.103',
    [string]$User = 'green128',
    [int]$Port = 22,
    [string]$KeyPath = "$env:USERPROFILE\.ssh\discount_bot_deploy",
    [string]$Updater = '/usr/local/bin/discount-bot-update'
)

$ErrorActionPreference = 'Stop'
$git  = 'C:\Program Files\Git\cmd\git.exe'
$ssh  = 'C:\Windows\System32\OpenSSH\ssh.exe'
$scp  = 'C:\Windows\System32\OpenSSH\scp.exe'
$root = Split-Path -Parent $PSScriptRoot
$tar  = Join-Path $env:TEMP 'discount-bot.tar'
$common = @('-i', $KeyPath, '-o', 'BatchMode=yes')

if (-not (Test-Path $KeyPath)) { throw "Немає ключа: $KeyPath" }

Write-Host '==> Архівую поточний HEAD' -ForegroundColor Cyan
Push-Location $root
try {
    $head = (& $git rev-parse --short HEAD).Trim()
    & $git archive --format=tar -o $tar HEAD
} finally { Pop-Location }
if (-not (Test-Path $tar)) { throw 'git archive не створив архів' }
Write-Host "    HEAD=$head, $((Get-Item $tar).Length) байт -> $User@$ServerIp" -ForegroundColor DarkGray

Write-Host '==> Копіюю архів' -ForegroundColor Cyan
& $scp @common -P $Port $tar "$User@$ServerIp`:discount-bot.tar"
if ($LASTEXITCODE -ne 0) { throw 'scp не вдався — перевір IP, користувача, ключ, Port' }

Write-Host '==> Розгортаю та перезапускаю' -ForegroundColor Cyan
& $ssh @common -p $Port "$User@$ServerIp" "sudo -n $Updater /home/$User/discount-bot.tar"
if ($LASTEXITCODE -ne 0) {
    throw 'Віддалена команда повернула помилку (sudo -n? sudoers? шлях до оновлювача?)'
}

Write-Host '==> Готово' -ForegroundColor Green
Write-Host "Логи: ssh -i $KeyPath -p $Port $User@$ServerIp 'journalctl -u discount-bot -n 80 --no-pager'"
