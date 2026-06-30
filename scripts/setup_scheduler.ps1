# Создаёт задачу в Windows Task Scheduler: ежедневный запуск pipeline.py в 07:00
$TaskName = "EmailScraperPipeline"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source

if (-not $PythonExe) {
    Write-Error "python не найден в PATH"
    exit 1
}

$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ProjectRoot\pipeline.py`"" -WorkingDirectory $ProjectRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At "07:00"
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force

Write-Host "Задача '$TaskName' создана: ежедневно 07:00"
Write-Host "Путь: $ProjectRoot\pipeline.py"
