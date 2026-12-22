param(
  [Parameter(Mandatory)] [string] $Cad,
  [Parameter(Mandatory)] [string] $Backups,
  [Parameter(Mandatory)] [string] $PostgresBin,
  [Parameter(Mandatory)] [string] $DatabaseOwner,
  [Parameter(Mandatory)] [string] $Marker
)
$ErrorActionPreference = 'Stop'
$erp = Get-Service -Name CrisErp
$wasRunning = $erp.Status -eq 'Running'
if (-not $wasRunning -and $erp.Status -ne 'Stopped') { throw 'ERP service is transitioning.' }
try {
  if ($wasRunning) { Stop-Service -Name CrisErp }
  $erp.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(60))
  & C:\CRIS\ERP\venv\Scripts\python.exe C:\CRIS\ERP\deploy\windows\backup.py `
    --pg-bin $PostgresBin --passfile C:\ProgramData\CRIS\secrets\backup.pgpass `
    --cad $Cad --backups $Backups --owner $DatabaseOwner --marker $Marker
  if ($LASTEXITCODE -ne 0) { throw 'Paired backup failed. Check protected task logs.' }
} finally {
  if ($wasRunning) {
    Start-Service -Name CrisErp
    $erp.WaitForStatus('Running', [TimeSpan]::FromSeconds(60))
  }
}
