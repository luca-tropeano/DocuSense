#requires -Version 5.1
<#
Ripristina un backup creato da backup_data.ps1.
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
    [string]$Container = 'documentsense-db',
    [string]$Database = 'documentsense',
    [string]$DbUser = 'documentsense',
    [string]$UploadDir = (Join-Path $env:LOCALAPPDATA 'DocuSense\uploads'),
    [string]$ConfigPath = (Join-Path $env:LOCALAPPDATA 'DocuSense\.env'),
    [switch]$Force,
    [switch]$RestoreConfig,
    [switch]$SkipSafetyBackup
)

$ErrorActionPreference = 'Stop'

function Assert-NotRunning {
    $listener = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
    if ($listener) {
        throw 'DocuSense Desktop sembra in esecuzione sulla porta 8765. Chiudilo e riprova.'
    }
}

function Assert-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker non trovato: serve per raggiungere PostgreSQL.'
    }
    $running = & cmd.exe /d /c "docker inspect -f `"{{.State.Running}}`" `"$Container`" 2>nul"
    if ($LASTEXITCODE -ne 0 -or ($running | Select-Object -First 1) -ne 'true') {
        throw "Container '$Container' non attivo. Avvia PostgreSQL e riprova."
    }
}

if (-not (Test-Path -LiteralPath $Backup)) {
    throw "Backup non trovato: $Backup"
}
$dumpPath = Join-Path $Backup 'database.dump'
if (-not (Test-Path -LiteralPath $dumpPath)) {
    throw "Dump del database mancante: $dumpPath"
}

Assert-NotRunning
Assert-Docker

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
        & (Join-Path $PSScriptRoot 'backup_data.ps1') -Destination $safety -Container $Container -Database $Database -DbUser $DbUser -UploadDir $UploadDir -ConfigPath $ConfigPath
    } catch {
        throw "Backup di sicurezza non riuscito: ripristino annullato. $($_.Exception.Message)"
    }
}

Write-Host 'Ripristino il database...'
$restoreCommand = "docker exec -i `"$Container`" pg_restore -U `"$DbUser`" -d `"$Database`" --clean --if-exists --no-owner --no-privileges -Fc < `"$dumpPath`""
& cmd.exe /d /c $restoreCommand
if ($LASTEXITCODE -ne 0) {
    throw 'pg_restore ha restituito un errore. Controlla i dati correnti prima di usare l app.'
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
