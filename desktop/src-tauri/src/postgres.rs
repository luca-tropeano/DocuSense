//! Gestione del PostgreSQL/pgvector incluso nel runtime desktop.

use std::collections::HashMap;
use std::fs;
use std::fs::OpenOptions;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Duration;

use crate::config::{
    database_url, data_dir, parse_database_url, DatabaseSettings, POSTGRES_DEFAULT_PORT,
};
use crate::util::{debug_log, find_free_port, port_is_free, wait_tcp, CREATE_NO_WINDOW};

fn pg_ctl(runtime: &Path) -> PathBuf {
    runtime.join("postgres").join("bin").join("pg_ctl.exe")
}

fn postgres_data_dir() -> PathBuf {
    data_dir().join("postgres")
}

fn postgres_log_path() -> PathBuf {
    data_dir().join("logs").join("postgres.log")
}

fn postgres_is_running(runtime: &Path) -> bool {
    let data = postgres_data_dir();
    if !data.join("PG_VERSION").is_file() {
        return false;
    }
    Command::new(pg_ctl(runtime))
        .args(["status", "-D"])
        .arg(&data)
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|status| status.success())
        .unwrap_or(false)
}

fn run_pg_tool(program: &Path, args: &[String], password: &str) -> Result<String, String> {
    let output = Command::new(program)
        .args(args)
        .env("PGPASSWORD", password)
        .env("PGCONNECT_TIMEOUT", "15")
        .env("PGSSLMODE", "disable")
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(|error| format!("{} non avviato: {error}", program.display()))?;
    if output.status.success() {
        Ok(String::from_utf8_lossy(&output.stdout).trim().to_string())
    } else {
        let stderr = String::from_utf8_lossy(&output.stderr);
        Err(format!(
            "{} ha restituito un errore: {}",
            program.display(),
            stderr.trim()
        ))
    }
}

fn start_postgres(runtime: &Path, settings: &DatabaseSettings, port: u16) -> Result<(), String> {
    let data = postgres_data_dir();
    let log = postgres_log_path();
    if let Some(parent) = log.parent() {
        fs::create_dir_all(parent)
            .map_err(|error| format!("log PostgreSQL non creato: {error}"))?;
    }

    if !data.join("PG_VERSION").is_file() {
        if let Some(parent) = data.parent() {
            fs::create_dir_all(parent)
                .map_err(|error| format!("cartella database non creata: {error}"))?;
        }
        let password_file = data_dir().join("postgres-password.tmp");
        fs::write(&password_file, &settings.password)
            .map_err(|error| format!("file password temporaneo non creato: {error}"))?;
        let initdb = runtime
            .join("postgres")
            .join("bin")
            .join("initdb.exe");
        let output = Command::new(&initdb)
            .args(["-D"])
            .arg(&data)
            .args(["-U", &settings.user])
            .arg("--pwfile")
            .arg(&password_file)
            .args([
                "--auth=scram-sha-256",
                "--encoding=UTF8",
                "--locale=C",
            ])
            .creation_flags(CREATE_NO_WINDOW)
            .output();
        let _ = fs::remove_file(&password_file);
        let output = output.map_err(|error| format!("initdb non avviato: {error}"))?;
        if !output.status.success() {
            return Err(format!(
                "inizializzazione PostgreSQL non riuscita: {}",
                String::from_utf8_lossy(&output.stderr).trim()
            ));
        }
        debug_log("postgres: cluster inizializzato");
    }

    // Non usare output(): postgres eredita gli handle del padre e terrebbe
    // aperta la pipe anche dopo l'uscita di pg_ctl. I log vanno su file.
    let start_log = data_dir().join("logs").join("pg_ctl-start.log");
    if let Some(parent) = start_log.parent() {
        fs::create_dir_all(parent)
            .map_err(|error| format!("log pg_ctl non creato: {error}"))?;
    }
    let start_output = OpenOptions::new()
        .create(true)
        .truncate(true)
        .write(true)
        .open(&start_log)
        .map_err(|error| format!("log pg_ctl non creato: {error}"))?;
    let start_error = start_output
        .try_clone()
        .map_err(|error| format!("log pg_ctl non duplicato: {error}"))?;
    let status = Command::new(pg_ctl(runtime))
        .args(["start", "-D"])
        .arg(&data)
        .arg("-l")
        .arg(&log)
        .args(["-o", &format!("-p {port} -h 127.0.0.1")])
        .args(["-w", "-t", "90"])
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(Stdio::from(start_output))
        .stderr(Stdio::from(start_error))
        .status()
        .map_err(|error| format!("pg_ctl non avviato: {error}"))?;
    if !status.success() {
        let detail = fs::read_to_string(&start_log).unwrap_or_default();
        return Err(format!("PostgreSQL non avviato: {}", detail.trim()));
    }
    if !wait_tcp(port, Duration::from_secs(30)) {
        return Err(format!(
            "PostgreSQL non ha aperto la porta {port} entro 30 secondi"
        ));
    }
    Ok(())
}

fn ensure_database(runtime: &Path, settings: &DatabaseSettings, port: u16) -> Result<(), String> {
    let bin = runtime.join("postgres").join("bin");
    let psql = bin.join("psql.exe");
    let createdb = bin.join("createdb.exe");
    let host = "127.0.0.1".to_string();

    let exists = run_pg_tool(
        &psql,
        &[
            "-h".into(),
            host.clone(),
            "-p".into(),
            port.to_string(),
            "-U".into(),
            settings.user.clone(),
            "-d".into(),
            "postgres".into(),
            "-tAc".into(),
            format!(
                "SELECT 1 FROM pg_database WHERE datname = '{}'",
                settings.database.replace('\'', "''")
            ),
        ],
        &settings.password,
    )?;
    if exists.trim() != "1" {
        run_pg_tool(
            &createdb,
            &[
                "-h".into(),
                host.clone(),
                "-p".into(),
                port.to_string(),
                "-U".into(),
                settings.user.clone(),
                "--encoding=UTF8".into(),
                "--locale=C".into(),
                "--template=template0".into(),
                settings.database.clone(),
            ],
            &settings.password,
        )?;
        debug_log("postgres: database creato");
    }

    run_pg_tool(
        &psql,
        &[
            "-h".into(),
            host,
            "-p".into(),
            port.to_string(),
            "-U".into(),
            settings.user.clone(),
            "-d".into(),
            settings.database.clone(),
            "-v".into(),
            "ON_ERROR_STOP=1".into(),
            "-c".into(),
            "CREATE EXTENSION IF NOT EXISTS vector".into(),
        ],
        &settings.password,
    )?;
    Ok(())
}

pub fn stop_postgres(runtime: &Path) {
    let data = postgres_data_dir();
    if !data.join("PG_VERSION").is_file() {
        return;
    }
    let _ = Command::new(pg_ctl(runtime))
        .args(["stop", "-D"])
        .arg(&data)
        .args(["-m", "fast", "-w", "-t", "30"])
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
}

pub fn ensure_postgres_running(
    runtime: &Path,
    config: &mut HashMap<String, String>,
) -> Result<u16, String> {
    let url = config
        .get("DATABASE_URL")
        .cloned()
        .ok_or_else(|| "DATABASE_URL mancante".to_string())?;
    let settings = parse_database_url(&url)
        .ok_or_else(|| "DATABASE_URL non è nel formato atteso".to_string())?;
    let configured_port = settings.port;

    if postgres_is_running(runtime) && wait_tcp(configured_port, Duration::from_millis(800)) {
        ensure_database(runtime, &settings, configured_port)?;
        return Ok(configured_port);
    }
    if postgres_is_running(runtime) {
        // Processo rimasto da un avvio precedente su una porta diversa.
        stop_postgres(runtime);
    }

    let port = if port_is_free(configured_port) {
        configured_port
    } else {
        find_free_port(POSTGRES_DEFAULT_PORT)
            .ok_or_else(|| "nessuna porta libera per PostgreSQL locale".to_string())?
    };
    if port != configured_port {
        let updated = database_url(&settings, port);
        config.insert("DATABASE_URL".into(), updated);
    }
    start_postgres(runtime, &settings, port)?;
    ensure_database(runtime, &settings, port)?;
    Ok(port)
}
