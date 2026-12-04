# Локальна публікація з Windows на VPS: git archive -> scp -> розпаковка -> рестарт.
# Запуск:  .\deploy\deploy.ps1 -ServerIp 1.2.3.4 -User root
#          .\deploy\deploy.ps1 -ServerIp 1.2.3.4 -User deploy -Port 22
param(
    [Parameter(Mandatory = $true)][string]$ServerIp,
    [Parameter(Mandatory = $true)][string]$User,
    [int]$Port = 22,
    [string]$KeyPath = "$env:USERPROFILE\.ssh\discount_bot_deploy",
    [string]$AppDir = "/opt/discount-bot",
    [string]$Service = "discount-bot"
)

$ErrorActionPreference = 'Stop'
$ssh = 'ssh'; $scp = 'scp'
$sshArgs = @('-i', $KeyPath, '-p', $Port, '-o', 'StrictHostKeyChecking=accept-new', '-o', 'BatchMode=yes')

Write-Host "==> Архівую поточний HEAD" -ForegroundColor Cyan
$tar = Join-Path $env:TEMP 'discount-bot.tar'
git archive --format=tar -o $tar HEAD
if (-not (Test-Path $tar)) { throw 'git archive не створив архів' }
Write-Host "    $( (Get-Item $tar).Length ) байт -> $User@$ServerIp"

Write-Host "==> Копіюю архів" -ForegroundColor Cyan
& $scp -i $KeyPath -P $Port -o 'StrictHostKeyChecking=accept-new' -o 'BatchMode=yes' $tar "$User`@$ServerIp`:discount-bot.tar"
if ($LASTEXITCODE -ne 0) { throw 'scp не вдався — перевір IP, користувача, ключ і Port' }

Write-Host "==> Розгортаю на сервері" -ForegroundColor Cyan
$remote = @(
    "set -e",
    "mkdir -p $AppDir",
    "tar -xf /root/discount-bot.tar -C $AppDir 2>/dev/null || tar -xf `$HOME/discount-bot.tar -C $AppDir",
    "rm -f `$HOME/discount-bot.tar /root/discount-bot.tar",
    "test -f $AppDir/.env || cp $AppDir/.env.example $AppDir/.env",
    "test -d $AppDir/.venv || python3 -m venv $AppDir/.venv",
    "$AppDir/.venv/bin/pip install -q -r $AppDir/requirements.txt",
    "chown -R discountbot:discountbot $AppDir 2>/dev/null || true",
    "chmod 600 $AppDir/.env",
    "cp $AppDir/deploy/discount-bot.service /etc/systemd/system/$Service.service",
    "systemctl daemon-reload",
    "systemctl enable $Service >/dev/null 2>&1 || true",
    "systemctl restart $Service",
    "sleep 3",
    "systemctl --no-pager --lines=15 status $Service || true"
) -join ' && '

& $ssh @sshArgs "$User@$ServerIp" $remote
if ($LASTEXITCODE -ne 0) { throw 'Віддалена команда повернула помилку' }

Write-Host "==> Готово" -ForegroundColor Green
Write-Host "Логи:  ssh -i $KeyPath -p $Port $User@$ServerIp 'journalctl -u $Service -n 50 --no-pager'"
