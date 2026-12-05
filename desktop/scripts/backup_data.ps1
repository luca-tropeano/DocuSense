#requires -Version 5.1
<#
Crea un backup completo dei dati di DocuSense Desktop:
- dump PostgreSQL in formato custom;
- cartella uploads (originali cifrati);
- configurazione locale, opzionale, con le chiavi di cifratura.

Uso tipico:
  powershell -ExecutionPolicy Bypass -File backup_data.ps1

Il backup predefinito finisce in Documenti. Non stampa mai i segreti.
#>
[CmdletBinding()]
param(
    [string]$Destination = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) ("DocuSense Backup " + (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [string]$Container = 'documentsense-db',
    [string]$Database = 'documentsense',
    [string]$DbUser = 'documentsense',
    [string]$UploadDir = (Join-Path $env:LOCALAPPDATA 'DocuSense\uploads'),
    [string]$ConfigPath = (Join-Path $env:LOCALAPPDATA 'DocuSense\.env'),
    [switch]$SkipSecrets
)

$ErrorActionPreference = 'Stop'

function Assert-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker non trovato: serve per raggiungere PostgreSQL.'
    }
}

function Assert-Container {
    $running = & cmd.exe /d /c "docker inspect -f `"{{.State.Running}}`" `"$Container`" 2>nul"
    if ($LASTEXITCODE -ne 0 -or ($running | Select-Object -First 1) -ne 'true') {
        throw "Container '$Container' non attivo. Avvia PostgreSQL e riprova."
    }
}

Assert-Docker
Assert-Container

New-Item -ItemType Directory -Force -Path $Destination | Out-Null

$dumpPath = Join-Path $Destination 'database.dump'
$dumpCommand = "docker exec -i `"$Container`" pg_dump -U `"$DbUser`" -d `"$Database`" -Fc > `"$dumpPath`""
Write-Host 'Esporto il database...'
& cmd.exe /d /c $dumpCommand
if ($LASTEXITCODE -ne 0) {
    Remove-Item -LiteralPath $dumpPath -Force -ErrorAction SilentlyContinue
    throw 'pg_dump non riuscito. Il backup e incompleto.'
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
    database         = $Database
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
