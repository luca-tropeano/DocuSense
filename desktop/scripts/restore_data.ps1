#requires -Version 5.1
<#
Ripristina un backup creato da backup_data.ps1.
Usa PostgreSQL incluso nell'installazione: non richiede Docker.
Per sicurezza esegue prima un backup automatico dei dati correnti, salvo
-SkipSafetyBackup, e richiede che DocuSense sia chiuso.

Uso tipico:
  powershell -ExecutionPolicy Bypass -File restore_data.ps1 -Backup "C:\...\DocuSense Backup ..." -Force

La configurazione locale viene ripristinata solo con -RestoreConfig: le chiavi
di cifratura devono essere le stesse del backup per leggere gli originali.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Backup,
    [string]$ConfigPath = '',
    [string]$UploadDir = '',
    [switch]$Force,
    [switch]$RestoreConfig,
    [switch]$SkipSafetyBackup
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'docusense_common.ps1')

if ([string]::IsNullOrWhiteSpace($ConfigPath)) {
    $ConfigPath = Get-DocuSenseConfigPath
}
if ([string]::IsNullOrWhiteSpace($UploadDir)) {
    $UploadDir = Join-Path (Get-DocuSenseDataDir) 'uploads'
}

if (-not (Test-Path -LiteralPath $Backup)) {
    throw "Backup non trovato: $Backup"
}
$dumpPath = Join-Path $Backup 'database.dump'
if (-not (Test-Path -LiteralPath $dumpPath)) {
    throw "Dump del database mancante: $dumpPath"
}

Assert-DocuSenseNotRunning

if (-not $Force) {
    $answer = Read-Host 'Il ripristino sostituisce i dati correnti. Scrivi RIPRISTINA per continuare'
    if ($answer -ne 'RIPRISTINA') {
        Write-Host 'Operazione annullata.'
        exit 1
    }
}

if (-not $SkipSafetyBackup) {
    $safety = Join-Path ([Environment]::GetFolderPath('MyDocuments')) ("DocuSense PreRestore " + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    Write-Host "Backup di sicurezza in corso: $safety"
    try {
        & (Join-Path $PSScriptRoot 'backup_data.ps1') -Destination $safety -ConfigPath $ConfigPath -UploadDir $UploadDir
    }
    catch {
        throw "Backup di sicurezza non riuscito: ripristino annullato. $($_.Exception.Message)"
    }
}

$config = Read-DocuSenseEnv -Path $ConfigPath
$database = Get-DocuSenseDatabase -Config $config

$started = $false
try {
    $started = Start-DocuSensePostgres -Database $database
    Write-Host 'Ripristino il database...'
    Invoke-DocuSensePgRestore -Database $database -DumpPath $dumpPath
}
finally {
    Stop-DocuSensePostgres -Database $database -Started $started
}

$backupUploads = Join-Path $Backup 'uploads'
if (Test-Path -LiteralPath $backupUploads) {
    Write-Host 'Ripristino gli upload cifrati...'
    if (Test-Path -LiteralPath $UploadDir) {
        Remove-Item -LiteralPath $UploadDir -Recurse -Force
    }
    $parent = Split-Path -Parent $UploadDir
    if ($parent) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    Copy-Item -LiteralPath $backupUploads -Destination $UploadDir -Recurse -Force
} else {
    Write-Host 'Nessuna cartella uploads nel backup: gli upload correnti non sono stati toccati.'
}

$backupConfig = Join-Path $Backup 'config.env'
if ($RestoreConfig) {
    if (-not (Test-Path -LiteralPath $backupConfig)) {
        throw 'config.env non presente nel backup: usa -RestoreConfig solo con un backup completo.'
    }
    $configParent = Split-Path -Parent $ConfigPath
    if ($configParent) {
        New-Item -ItemType Directory -Force -Path $configParent | Out-Null
    }
    Copy-Item -LiteralPath $backupConfig -Destination $ConfigPath -Force
    Write-Host 'Configurazione locale ripristinata.'
} else {
    Write-Host 'Configurazione locale non modificata. Per ripristinarla usa -RestoreConfig.'
}

Write-Host ''
Write-Host 'Ripristino completato. Riavvia DocuSense e verifica un documento.'
