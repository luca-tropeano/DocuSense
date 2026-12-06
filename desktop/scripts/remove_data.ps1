#requires -Version 5.1
<#
Rimuove i dati locali di DocuSense Desktop.
Usa PostgreSQL incluso nell'installazione: non richiede Docker.
Per impostazione predefinita crea un backup, elimina uploads e configurazione
locale, ma NON tocca il database. Con -ResetDatabase svuota anche lo schema
PostgreSQL di DocuSense.

L'installer Windows va disinstallato da Impostazioni > App. Questo script non
cancella i file del programma, Ollama o i suoi modelli.

Uso tipico:
  powershell -ExecutionPolicy Bypass -File remove_data.ps1
  powershell -ExecutionPolicy Bypass -File remove_data.ps1 -ResetDatabase -Force
#>
[CmdletBinding()]
param(
    [string]$ConfigPath = '',
    [string]$UploadDir = '',
    [switch]$ResetDatabase,
    [switch]$KeepUploads,
    [switch]$KeepConfig,
    [switch]$SkipBackup,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'docusense_common.ps1')

if ([string]::IsNullOrWhiteSpace($ConfigPath)) {
    $ConfigPath = Get-DocuSenseConfigPath
}
if ([string]::IsNullOrWhiteSpace($UploadDir)) {
    $UploadDir = Join-Path (Get-DocuSenseDataDir) 'uploads'
}

if (-not $Force) {
    $answer = Read-Host 'Questa operazione rimuove dati locali. Scrivi RIMUOVI per continuare'
    if ($answer -ne 'RIMUOVI') {
        Write-Host 'Operazione annullata.'
        exit 1
    }
}

Assert-DocuSenseNotRunning

if (-not $SkipBackup) {
    $safety = Join-Path ([Environment]::GetFolderPath('MyDocuments')) ("DocuSense PreRemove " + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    Write-Host "Backup di sicurezza in corso: $safety"
    try {
        & (Join-Path $PSScriptRoot 'backup_data.ps1') -Destination $safety -ConfigPath $ConfigPath -UploadDir $UploadDir
    }
    catch {
        throw "Backup di sicurezza non riuscito: rimozione annullata. $($_.Exception.Message)"
    }
}

if ($ResetDatabase) {
    $config = Read-DocuSenseEnv -Path $ConfigPath
    $database = Get-DocuSenseDatabase -Config $config
    $started = $false
    try {
        $started = Start-DocuSensePostgres -Database $database
        Write-Host 'Svuoto lo schema PostgreSQL...'
        Invoke-DocuSensePsql -Database $database -Command 'DROP SCHEMA public CASCADE; CREATE SCHEMA public;'
    }
    finally {
        Stop-DocuSensePostgres -Database $database -Started $started
    }
}

if (-not $KeepUploads -and (Test-Path -LiteralPath $UploadDir)) {
    Write-Host "Rimuovo $UploadDir"
    Remove-Item -LiteralPath $UploadDir -Recurse -Force
}

if (-not $KeepConfig -and (Test-Path -LiteralPath $ConfigPath)) {
    Write-Host "Rimuovo $ConfigPath"
    Remove-Item -LiteralPath $ConfigPath -Force
}

Write-Host ''
Write-Host 'Operazione completata.'
if ($ResetDatabase) {
    Write-Host 'Il database è stato svuotato; al prossimo avvio verrà ricreato.'
}
Write-Host 'Per disinstallare il programma usa Impostazioni > App > DocuSense Desktop.'
