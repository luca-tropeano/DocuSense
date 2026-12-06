#requires -Version 5.1
<#
Funzioni condivise dagli script dati di DocuSense Desktop.
Usano esclusivamente il runtime incluso nell'installazione: PostgreSQL con
pgvector in <installazione>\runtime\postgres. Docker non è richiesto.
#>

$script:DocuSenseDataDir = Join-Path $env:LOCALAPPDATA 'DocuSense'

function Get-DocuSenseDataDir {
    return $script:DocuSenseDataDir
}

function Get-DocuSenseInstallRoot {
    return (Split-Path -Parent $PSScriptRoot)
}

function Get-DocuSenseRuntimeRoot {
    $root = Get-DocuSenseInstallRoot
    $candidate = Join-Path $root 'runtime'
    $pgCtl = Join-Path (Join-Path $candidate 'postgres') 'bin\pg_ctl.exe'
    if (Test-Path -LiteralPath $pgCtl) {
        return $candidate
    }

    # Layout sorgente: desktop/scripts -> desktop/release/runtime.
    $desktop = Split-Path -Parent $PSScriptRoot
    $candidate = Join-Path (Join-Path $desktop 'release') 'runtime'
    $pgCtl = Join-Path (Join-Path $candidate 'postgres') 'bin\pg_ctl.exe'
    if (Test-Path -LiteralPath $pgCtl) {
        return $candidate
    }
    return $null
}

function Get-DocuSenseConfigPath {
    $root = Get-DocuSenseInstallRoot
    $candidate = Join-Path $root '.env'
    if (Test-Path -LiteralPath $candidate) {
        return $candidate
    }
    return (Join-Path (Get-DocuSenseDataDir) '.env')
}

function Read-DocuSenseEnv {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Configurazione non trovata: $Path. Avvia DocuSense almeno una volta."
    }
    $values = @{}
    foreach ($line in Get-Content -LiteralPath $Path -Encoding UTF8) {
        $trimmed = $line.Trim()
        if ($trimmed.Length -eq 0 -or $trimmed.StartsWith('#')) {
            continue
        }
        $index = $trimmed.IndexOf('=')
        if ($index -lt 1) {
            continue
        }
        $key = $trimmed.Substring(0, $index).Trim()
        $value = $trimmed.Substring($index + 1).Trim()
        if ($value.Length -ge 2) {
            if (($value.StartsWith('"') -and $value.EndsWith('"')) -or
                ($value.StartsWith("'") -and $value.EndsWith("'"))) {
                $value = $value.Substring(1, $value.Length - 2)
            }
        }
        $values[$key] = $value
    }
    return $values
}

function Get-DocuSenseInstallInfo {
    $path = Join-Path (Get-DocuSenseDataDir) 'install.json'
    $info = [ordered]@{
        postgres_port = $null
        ollama_port   = $null
        backend_port  = 8765
    }
    if (Test-Path -LiteralPath $path) {
        $text = Get-Content -LiteralPath $path -Raw -Encoding UTF8
        foreach ($key in @('postgres_port', 'ollama_port', 'backend_port')) {
            $match = [regex]::Match($text, '"' + $key + '"\s*:\s*(\d+)')
            if ($match.Success) {
                $info[$key] = [int]$match.Groups[1].Value
            }
        }
    }
    return [pscustomobject]$info
}

function Get-DocuSenseDatabase {
    param([Parameter(Mandatory = $true)][hashtable]$Config)
    if (-not $Config.ContainsKey('DATABASE_URL')) {
        throw 'DATABASE_URL non presente nella configurazione locale.'
    }
    $url = $Config['DATABASE_URL']
    $pattern = '^postgresql\+asyncpg://(?<user>[^:]+):(?<password>[^@]+)@(?<host>[^:/]+):(?<port>\d+)/(?<database>.+)$'
    $match = [regex]::Match($url, $pattern)
    if (-not $match.Success) {
        throw 'DATABASE_URL non è nel formato atteso.'
    }
    $port = [int]$match.Groups['port'].Value
    $info = Get-DocuSenseInstallInfo
    if ($null -ne $info.postgres_port) {
        $port = [int]$info.postgres_port
    }
    return [pscustomobject]@{
        User     = [uri]::UnescapeDataString($match.Groups['user'].Value)
        Password = [uri]::UnescapeDataString($match.Groups['password'].Value)
        Port     = $port
        Database = [uri]::UnescapeDataString($match.Groups['database'].Value)
    }
}

function Test-DocuSensePort {
    param([Parameter(Mandatory = $true)][int]$Port)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
        if (-not $async.AsyncWaitHandle.WaitOne(700)) {
            return $false
        }
        $client.EndConnect($async)
        return $true
    }
    catch {
        return $false
    }
    finally {
        $client.Dispose()
    }
}

function Assert-DocuSenseNotRunning {
    $info = Get-DocuSenseInstallInfo
    $port = 8765
    if ($null -ne $info.backend_port) {
        $port = [int]$info.backend_port
    }
    if (Test-DocuSensePort -Port $port) {
        throw "DocuSense Desktop sembra in esecuzione sulla porta $port. Chiudilo e riprova."
    }
}

function Assert-DocuSenseRuntime {
    $runtime = Get-DocuSenseRuntimeRoot
    if (-not $runtime) {
        throw 'Runtime PostgreSQL incluso non trovato. Reinstalla DocuSense Desktop.'
    }
    return $runtime
}

function Start-DocuSensePostgres {
    param([Parameter(Mandatory = $true)][pscustomobject]$Database)
    $runtime = Assert-DocuSenseRuntime
    if (Test-DocuSensePort -Port $Database.Port) {
        return $false
    }

    $data = Join-Path (Get-DocuSenseDataDir) 'postgres'
    if (-not (Test-Path -LiteralPath (Join-Path $data 'PG_VERSION'))) {
        throw 'Database locale non inizializzato. Avvia DocuSense Desktop almeno una volta.'
    }
    $logDir = Join-Path (Get-DocuSenseDataDir) 'logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $log = Join-Path $logDir 'postgres.log'
    $pgCtl = Join-Path (Join-Path $runtime 'postgres') 'bin\pg_ctl.exe'

    Write-Host 'Avvio PostgreSQL incluso...'
    $startLog = Join-Path $logDir 'pg_ctl-start.log'
    $startErr = Join-Path $logDir 'pg_ctl-start-error.log'
    $arguments = 'start -D "{0}" -l "{1}" -o "-p {2} -h 127.0.0.1" -w -t 90' -f $data, $log, $Database.Port
    $process = Start-Process -FilePath $pgCtl -ArgumentList $arguments -PassThru -WindowStyle Hidden -RedirectStandardOutput $startLog -RedirectStandardError $startErr
    $deadline = (Get-Date).AddSeconds(95)
    while ((Get-Date) -lt $deadline) {
        if (Test-DocuSensePort -Port $Database.Port) {
            return $true
        }
        if ($process.HasExited -and $process.ExitCode -ne 0) {
            break
        }
        Start-Sleep -Milliseconds 500
    }
    $detail = ''
    if (Test-Path -LiteralPath $startErr) {
        $detail = (Get-Content -LiteralPath $startErr -Raw -ErrorAction SilentlyContinue)
    }
    throw "PostgreSQL non si è avviato. Controlla $log. $detail"
}

function Stop-DocuSensePostgres {
    param(
        [Parameter(Mandatory = $true)][pscustomobject]$Database,
        [Parameter(Mandatory = $true)][bool]$Started
    )
    if (-not $Started) {
        return
    }
    $runtime = Get-DocuSenseRuntimeRoot
    if (-not $runtime) {
        return
    }
    $data = Join-Path (Get-DocuSenseDataDir) 'postgres'
    $pgCtl = Join-Path (Join-Path $runtime 'postgres') 'bin\pg_ctl.exe'
    & $pgCtl stop -D $data '-m' 'fast' '-w' '-t' '30' | Out-Null
}

function Invoke-DocuSensePgDump {
    param(
        [Parameter(Mandatory = $true)][pscustomobject]$Database,
        [Parameter(Mandatory = $true)][string]$Destination
    )
    $runtime = Assert-DocuSenseRuntime
    $pgDump = Join-Path (Join-Path $runtime 'postgres') 'bin\pg_dump.exe'
    $oldPassword = $env:PGPASSWORD
    $oldSsl = $env:PGSSLMODE
    $env:PGPASSWORD = $Database.Password
    $env:PGSSLMODE = 'disable'
    try {
        & $pgDump -h '127.0.0.1' -p $Database.Port -U $Database.User -d $Database.Database -Fc -f $Destination
        if ($LASTEXITCODE -ne 0) {
            throw 'pg_dump non riuscito. Il backup è incompleto.'
        }
    }
    finally {
        $env:PGPASSWORD = $oldPassword
        $env:PGSSLMODE = $oldSsl
    }
}

function Invoke-DocuSensePgRestore {
    param(
        [Parameter(Mandatory = $true)][pscustomobject]$Database,
        [Parameter(Mandatory = $true)][string]$DumpPath
    )
    $runtime = Assert-DocuSenseRuntime
    $pgRestore = Join-Path (Join-Path $runtime 'postgres') 'bin\pg_restore.exe'
    $oldPassword = $env:PGPASSWORD
    $oldSsl = $env:PGSSLMODE
    $env:PGPASSWORD = $Database.Password
    $env:PGSSLMODE = 'disable'
    try {
        & $pgRestore -h '127.0.0.1' -p $Database.Port -U $Database.User -d $Database.Database --clean --if-exists --no-owner --no-privileges -Fc $DumpPath
        if ($LASTEXITCODE -ne 0) {
            throw 'pg_restore ha restituito un errore. Controlla i dati correnti prima di usare l app.'
        }
    }
    finally {
        $env:PGPASSWORD = $oldPassword
        $env:PGSSLMODE = $oldSsl
    }
}

function Invoke-DocuSensePsql {
    param(
        [Parameter(Mandatory = $true)][pscustomobject]$Database,
        [Parameter(Mandatory = $true)][string]$Command
    )
    $runtime = Assert-DocuSenseRuntime
    $psql = Join-Path (Join-Path $runtime 'postgres') 'bin\psql.exe'
    $oldPassword = $env:PGPASSWORD
    $oldSsl = $env:PGSSLMODE
    $env:PGPASSWORD = $Database.Password
    $env:PGSSLMODE = 'disable'
    try {
        & $psql -h '127.0.0.1' -p $Database.Port -U $Database.User -d $Database.Database -v ON_ERROR_STOP=1 -c $Command
        if ($LASTEXITCODE -ne 0) {
            throw 'Comando SQL non riuscito.'
        }
    }
    finally {
        $env:PGPASSWORD = $oldPassword
        $env:PGSSLMODE = $oldSsl
    }
}
