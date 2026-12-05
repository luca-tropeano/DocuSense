#requires -Version 5.1
<#
Rimuove i dati locali di DocuSense Desktop.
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
    [string]$Container = 'documentsense-db',
    [string]$Database = 'documentsense',
    [string]$DbUser = 'documentsense',
    [string]$UploadDir = (Join-Path $env:LOCALAPPDATA 'DocuSense\uploads'),
    [string]$ConfigPath = (Join-Path $env:LOCALAPPDATA 'DocuSense\.env'),
    [switch]$ResetDatabase,
    [switch]$KeepUploads,
    [switch]$KeepConfig,
    [switch]$SkipBackup,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

function Assert-NotRunning {
    $listener = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
    if ($listener) {
        throw 'DocuSense Desktop sembra in esecuzione sulla porta 8765. Chiudilo e riprova.'
    }
}

if (-not $Force) {
    $answer = Read-Host 'Questa operazione rimuove dati locali. Scrivi RIMUOVI per continuare'
    if ($answer -ne 'RIMUOVI') {
        Write-Host 'Operazione annullata.'
        exit 1
    }
}

Assert-NotRunning

if (-not $SkipBackup) {
    $safety = Join-Path ([Environment]::GetFolderPath('MyDocuments')) ("DocuSense PreRemove " + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    Write-Host "Backup di sicurezza in corso: $safety"
    try {
        & (Join-Path $PSScriptRoot 'backup_data.ps1') -Destination $safety -Container $Container -Database $Database -DbUser $DbUser -UploadDir $UploadDir -ConfigPath $ConfigPath
    } catch {
        throw "Backup di sicurezza non riuscito: rimozione annullata. $($_.Exception.Message)"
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

if ($ResetDatabase) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker non trovato: impossibile svuotare il database.'
    }
    $running = & cmd.exe /d /c "docker inspect -f `"{{.State.Running}}`" `"$Container`" 2>nul"
    if ($LASTEXITCODE -ne 0 -or ($running | Select-Object -First 1) -ne 'true') {
        throw "Container '$Container' non attivo: impossibile svuotare il database."
    }
    Write-Host 'Svuoto lo schema PostgreSQL...'
    & docker exec -i $Container psql -U $DbUser -d $Database -v ON_ERROR_STOP=1 -c 'DROP SCHEMA public CASCADE; CREATE SCHEMA public;'
    if ($LASTEXITCODE -ne 0) {
        throw 'Reset del database non riuscito.'
    }
}

Write-Host ''
Write-Host 'Operazione completata.'
if ($ResetDatabase) {
    Write-Host 'Il database e stato svuotato; al prossimo avvio verra ricreato.'
}
Write-Host 'Per disinstallare il programma usa Impostazioni > App > DocuSense Desktop.'
