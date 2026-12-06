#requires -Version 5.1
<#
Crea un backup completo dei dati di DocuSense Desktop:
- dump PostgreSQL in formato custom;
- cartella uploads (originali cifrati);
- configurazione locale, opzionale, con le chiavi di cifratura.

Usa PostgreSQL incluso nell'installazione: non richiede Docker.
Il backup predefinito finisce in Documenti. Non stampa mai i segreti.

Uso tipico:
  powershell -ExecutionPolicy Bypass -File backup_data.ps1
#>
[CmdletBinding()]
param(
    [string]$Destination = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) ("DocuSense Backup " + (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [string]$ConfigPath = '',
    [string]$UploadDir = '',
    [switch]$SkipSecrets
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'docusense_common.ps1')

if ([string]::IsNullOrWhiteSpace($ConfigPath)) {
    $ConfigPath = Get-DocuSenseConfigPath
}
if ([string]::IsNullOrWhiteSpace($UploadDir)) {
    $UploadDir = Join-Path (Get-DocuSenseDataDir) 'uploads'
}

New-Item -ItemType Directory -Force -Path $Destination | Out-Null

$config = Read-DocuSenseEnv -Path $ConfigPath
$database = Get-DocuSenseDatabase -Config $config

$dumpPath = Join-Path $Destination 'database.dump'
$started = $false
try {
    $started = Start-DocuSensePostgres -Database $database
    Write-Host 'Esporto il database...'
    Invoke-DocuSensePgDump -Database $database -Destination $dumpPath
}
catch {
    Remove-Item -LiteralPath $dumpPath -Force -ErrorAction SilentlyContinue
    throw
}
finally {
    Stop-DocuSensePostgres -Database $database -Started $started
}

$uploadsIncluded = $false
if (Test-Path -LiteralPath $UploadDir) {
    Write-Host 'Copio gli upload cifrati...'
    Copy-Item -LiteralPath $UploadDir -Destination (Join-Path $Destination 'uploads') -Recurse -Force
    $uploadsIncluded = $true
}

$configIncluded = $false
if (-not $SkipSecrets -and (Test-Path -LiteralPath $ConfigPath)) {
    Write-Host 'Copio la configurazione locale...'
    Copy-Item -LiteralPath $ConfigPath -Destination (Join-Path $Destination 'config.env') -Force
    $configIncluded = $true
}

$info = [ordered]@{
    format           = 'docusense-backup-v1'
    created_at       = (Get-Date).ToString('o')
    database         = $database.Database
    includes_uploads = $uploadsIncluded
    includes_config  = $configIncluded
}
$info | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Destination 'backup-info.json') -Encoding UTF8

if ($configIncluded) {
    @'
ATTENZIONE
Questo backup contiene config.env con le chiavi di cifratura degli originali.
Conservalo in un luogo protetto e non condividerlo.
Senza config.env gli upload cifrati non possono essere ripristinati.
'@ | Set-Content -LiteralPath (Join-Path $Destination 'LEGGIMI.txt') -Encoding UTF8
} else {
    @'
Backup creato senza configurazione locale (--SkipSecrets).
Per ripristinare gli originali cifrati servono le stesse chiavi presenti
nel file %LOCALAPPDATA%\DocuSense\.env della macchina di origine.
'@ | Set-Content -LiteralPath (Join-Path $Destination 'LEGGIMI.txt') -Encoding UTF8
}

Write-Host ''
Write-Host "Backup completato: $Destination"
Write-Host "Database: $dumpPath"
Write-Host "Uploads inclusi: $uploadsIncluded"
Write-Host "Configurazione inclusa: $configIncluded"
