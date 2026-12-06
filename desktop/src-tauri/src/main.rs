#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::collections::HashMap;
use std::fs;
use std::fs::OpenOptions;
use std::io::Write;
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use rand::{distr::Alphanumeric, Rng};
use serde::Serialize;
use tauri::{Manager, State};

const CREATE_NO_WINDOW: u32 = 0x0800_0000;
const POSTGRES_DEFAULT_PORT: u16 = 55_432;
const OLLAMA_DEFAULT_PORT: u16 = 55_434;
const BACKEND_DEFAULT_PORT: u16 = 8_765;
const DATABASE_NAME: &str = "documentsense";
const DATABASE_USER: &str = "documentsense";

#[derive(Default)]
struct Processes {
    backend: Option<Child>,
    ollama: Option<Child>,
    postgres_started: bool,
}

#[derive(Default)]
struct AppState {
    processes: Mutex<Processes>,
}

#[derive(Serialize)]
struct ServiceStatus {
    label: String,
    ready: bool,
    detail: String,
}

#[derive(Serialize)]
struct BootstrapReport {
    ready: bool,
    services: Vec<ServiceStatus>,
    detail: String,
    dashboard_url: String,
}

#[derive(Clone)]
struct DatabaseSettings {
    user: String,
    password: String,
    port: u16,
    database: String,
}

fn root() -> PathBuf {
    // Sviluppo: DOCUSENSE_ROOT punta al repository. Installazione: le risorse
    // stanno accanto all'eseguibile. Il fallback serve solo a `cargo run`.
    if let Ok(value) = std::env::var("DOCUSENSE_ROOT") {
        let path = PathBuf::from(value);
        if path.join("backend").is_dir() {
            return path;
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            if dir.join("backend").is_dir() {
                return dir.to_path_buf();
            }
        }
    }
    // In sviluppo src-tauri/target/debug -> src-tauri -> desktop -> repository.
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    manifest
        .parent()
        .and_then(|desktop| desktop.parent())
        .map(|project| project.to_path_buf())
        .unwrap_or(manifest)
}

fn debug_log(message: &str) {
    // Diagnostica facoltativa: DOCUSENSE_DEBUG=1 scrive solo stati, mai segreti.
    if std::env::var("DOCUSENSE_DEBUG").as_deref() != Ok("1") {
        return;
    }
    if let Ok(temp) = std::env::var("TEMP") {
        let path = PathBuf::from(temp).join("docusense-desktop-debug.log");
        if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(path) {
            let _ = writeln!(file, "{message}");
        }
    }
}

fn data_dir() -> PathBuf {
    // I file cifrati e il database restano nel profilo utente, mai nella
    // cartella del programma.
    if let Ok(base) = std::env::var("LOCALAPPDATA") {
        PathBuf::from(base).join("DocuSense")
    } else {
        root().join("data")
    }
}

fn installed_root() -> Option<PathBuf> {
    // Solo un'installazione/portable reale ha backend e frontend accanto all'exe:
    // in sviluppo l'eseguibile resta dentro target/ e usa il repository.
    let exe = std::env::current_exe().ok()?;
    let dir = exe.parent()?.to_path_buf();
    (dir.join("backend").is_dir() && dir.join("frontend").is_dir()).then_some(dir)
}

fn runtime_root() -> Option<PathBuf> {
    // L'installer include PostgreSQL, pgvector, Ollama e i modelli in runtime/.
    if let Some(installed) = installed_root() {
        let candidate = installed.join("runtime");
        if candidate.join("postgres").join("bin").is_dir()
            && candidate.join("ollama").join("ollama.exe").is_file()
        {
            return Some(candidate);
        }
    }
    // Sviluppo: desktop/release/runtime preparato da prepare_runtime.py.
    let candidate = root().join("desktop").join("release").join("runtime");
    if candidate.join("postgres").join("bin").is_dir()
        && candidate.join("ollama").join("ollama.exe").is_file()
    {
        return Some(candidate);
    }
    None
}

fn local_config_path() -> PathBuf {
    data_dir().join(".env")
}

fn random_secret() -> String {
    rand::rng()
        .sample_iter(&Alphanumeric)
        .take(64)
        .map(char::from)
        .collect()
}

fn port_is_free(port: u16) -> bool {
    TcpListener::bind(("127.0.0.1", port)).is_ok()
}

fn find_free_port(preferred: u16) -> Option<u16> {
    (preferred..preferred.saturating_add(100)).find(|port| port_is_free(*port))
}

fn ensure_installed_config() -> Option<PathBuf> {
    let local = local_config_path();
    if local.is_file() {
        return Some(local);
    }
    if let Some(parent) = local.parent() {
        fs::create_dir_all(parent).ok()?;
    }
    // Con il runtime incluso usiamo porte dedicate, così non entriamo in
    // conflitto con PostgreSQL/Ollama eventualmente già installati.
    let (database_port, ollama_port) = if runtime_root().is_some() {
        (
            find_free_port(POSTGRES_DEFAULT_PORT).unwrap_or(POSTGRES_DEFAULT_PORT),
            find_free_port(OLLAMA_DEFAULT_PORT).unwrap_or(OLLAMA_DEFAULT_PORT),
        )
    } else {
        (5432, 11_434)
    };
    let database_password = random_secret();
    let content = format!(
        "# Configurazione locale generata da DocuSense Desktop.\n\
         # Non condividere questo file: contiene le chiavi di cifratura.\n\
         APP_MODE=single_user\n\
         PORT={BACKEND_DEFAULT_PORT}\n\
         DATABASE_URL=postgresql+asyncpg://{DATABASE_USER}:{database_password}@127.0.0.1:{database_port}/{DATABASE_NAME}\n\
         OLLAMA_BASE_URL=http://127.0.0.1:{ollama_port}\n\
         JWT_SECRET={}\n\
         STORAGE_ENCRYPTION_KEY={}\n",
        random_secret(),
        random_secret()
    );
    let mut options = OpenOptions::new();
    options.write(true).create_new(true);
    match options.open(&local) {
        Ok(mut file) => {
            file.write_all(content.as_bytes()).ok()?;
            Some(local)
        }
        Err(_) if local.is_file() => Some(local),
        Err(_) => None,
    }
}

fn config_files() -> Vec<PathBuf> {
    let project = root();
    let root_env = project.join(".env");
    let desktop_env = project.join("desktop").join(".env");
    let mut files = vec![root_env.clone(), desktop_env.clone()];
    // Un'installazione nuova non ha .env accanto all'exe: generiamo chiavi
    // locali nel profilo utente. Se esiste già una configurazione esplicita
    // (portable o sorgente) la rispettiamo e non la sovrascriviamo.
    if installed_root().is_some() && !root_env.is_file() && !desktop_env.is_file() {
        if let Some(local) = ensure_installed_config() {
            files.push(local);
        }
    }
    files
}

fn validate_config(config: &HashMap<String, String>) -> Result<(), String> {
    let jwt = config.get("JWT_SECRET").map(String::as_str).unwrap_or("");
    let storage = config
        .get("STORAGE_ENCRYPTION_KEY")
        .map(String::as_str)
        .unwrap_or("");
    // Rifiuta solo i segnaposto noti: una chiave generata può legittimamente
    // iniziare con "cambia-" ma essere comunque casuale e sufficientemente lunga.
    let placeholders = [
        "cambia-questa-chiave-in-produzione",
        "cambia-questa-chiave-di-cifratura-lunga-e-casuale",
    ];
    for (name, value) in [("JWT_SECRET", jwt), ("STORAGE_ENCRYPTION_KEY", storage)] {
        if value.len() < 32 || placeholders.contains(&value) {
            return Err(format!(
                "{name} non è configurato: esegui `python scripts/setup_local_env.py`"
            ));
        }
    }

    let database = config.get("DATABASE_URL").map(String::as_str).unwrap_or("");
    if !database.contains("postgresql+asyncpg://")
        || !(database.contains("@127.0.0.1:") || database.contains("@localhost:"))
    {
        return Err("DATABASE_URL deve puntare a PostgreSQL locale".into());
    }
    let ollama = config
        .get("OLLAMA_BASE_URL")
        .map(String::as_str)
        .unwrap_or("");
    if !(ollama.contains("127.0.0.1") || ollama.contains("localhost")) {
        return Err("OLLAMA_BASE_URL deve puntare a Ollama locale".into());
    }
    let app_mode = config
        .get("APP_MODE")
        .map(String::as_str)
        .unwrap_or("single_user");
    if app_mode != "web" && app_mode != "single_user" {
        return Err("APP_MODE deve essere `web` o `single_user`".into());
    }
    Ok(())
}

fn load_config() -> HashMap<String, String> {
    let mut config: HashMap<String, String> = HashMap::new();
    config.insert("PORT".into(), BACKEND_DEFAULT_PORT.to_string());
    config.insert("BACKEND_PYTHON".into(), "python".into());
    config.insert("BACKEND_EXECUTABLE".into(), String::new());
    // La build desktop è personale: un solo proprietario, admin nascosto e
    // registrazione pubblica chiusa dopo il primo avvio.
    config.insert("APP_MODE".into(), "single_user".into());
    config.insert(
        "DATABASE_URL".into(),
        format!(
            "postgresql+asyncpg://{DATABASE_USER}:{DATABASE_USER}@127.0.0.1:5432/{DATABASE_NAME}"
        ),
    );
    config.insert("OLLAMA_BASE_URL".into(), "http://127.0.0.1:11434".into());
    config.insert(
        "UPLOAD_DIR".into(),
        data_dir().join("uploads").to_string_lossy().into_owned(),
    );
    config.insert(
        "JWT_SECRET".into(),
        "cambia-questa-chiave-in-produzione".into(),
    );
    config.insert(
        "STORAGE_ENCRYPTION_KEY".into(),
        "cambia-questa-chiave-di-cifratura-lunga-e-casuale".into(),
    );

    // Riutilizza il .env locale generato da scripts/setup_local_env.py;
    // desktop/.env può sovrascrivere i valori per il solo desktop.
    // Primo il .env del progetto (chiavi generate), poi eventuali override
    // specifici del desktop (percorso Python, porta), infine la configurazione
    // creata al primo avvio dell'installer in %LOCALAPPDATA%\DocuSense.
    for file in config_files() {
        if let Ok(text) = fs::read_to_string(file) {
            for line in text.lines() {
                let line = line.trim();
                if line.is_empty() || line.starts_with('#') {
                    continue;
                }
                if let Some((key, value)) = line.split_once('=') {
                    config.insert(key.trim().into(), value.trim().into());
                }
            }
        }
    }

    // Un eseguibile definito relativo è sempre relativo alla radice installata.
    if let Some(executable) = config.get_mut("BACKEND_EXECUTABLE") {
        if !executable.is_empty() {
            let path = PathBuf::from(executable.as_str());
            if !path.is_absolute() {
                *executable = root().join(path).to_string_lossy().into_owned();
            }
        }
    }

    // In Docker i servizi si chiamano `db` e `ollama`; sul PC host diventano loopback.
    if let Some(url) = config.get_mut("DATABASE_URL") {
        if url.contains("@db:") {
            *url = url.replacen("@db:", "@127.0.0.1:", 1);
        }
    }
    if let Some(url) = config.get_mut("OLLAMA_BASE_URL") {
        if url.contains("://ollama:") {
            *url = url.replacen("://ollama:", "://127.0.0.1:", 1);
        }
    }
    config
}

fn parse_database_url(url: &str) -> Option<DatabaseSettings> {
    let rest = url.strip_prefix("postgresql+asyncpg://")?;
    let (userinfo, hostpart) = rest.split_once('@')?;
    let (user, password) = userinfo.split_once(':')?;
    let (hostport, database) = hostpart.split_once('/')?;
    if database.is_empty() {
        return None;
    }
    let port = hostport
        .rsplit_once(':')
        .and_then(|(_, value)| value.parse().ok())
        .unwrap_or(5432);
    Some(DatabaseSettings {
        user: user.to_string(),
        password: password.to_string(),
        port,
        database: database.to_string(),
    })
}

fn database_url(settings: &DatabaseSettings, port: u16) -> String {
    format!(
        "postgresql+asyncpg://{}:{}@127.0.0.1:{port}/{}",
        settings.user, settings.password, settings.database
    )
}

fn ollama_port(config: &HashMap<String, String>) -> u16 {
    config
        .get("OLLAMA_BASE_URL")
        .and_then(|url| url.rsplit_once(':'))
        .and_then(|(_, value)| value.trim_end_matches('/').parse().ok())
        .unwrap_or(OLLAMA_DEFAULT_PORT)
}

fn ollama_url(port: u16) -> String {
    format!("http://127.0.0.1:{port}")
}

fn wait_tcp(port: u16, timeout: Duration) -> bool {
    let address = SocketAddr::from(([127, 0, 0, 1], port));
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if TcpStream::connect_timeout(&address, Duration::from_millis(400)).is_ok() {
            return true;
        }
        thread::sleep(Duration::from_millis(300));
    }
    false
}

fn http_client() -> Option<reqwest::blocking::Client> {
    reqwest::blocking::Client::builder()
        .timeout(Duration::from_secs(3))
        .build()
        .ok()
}

fn wait_http(url: &str, timeout: Duration) -> bool {
    let client = match http_client() {
        Some(client) => client,
        None => return false,
    };
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if let Ok(response) = client.get(url).send() {
            if response.status().is_success() {
                return true;
            }
        }
        thread::sleep(Duration::from_millis(300));
    }
    false
}

fn ollama_models_ready(port: u16) -> bool {
    let client = match http_client() {
        Some(client) => client,
        None => return false,
    };
    let url = format!("{}/api/tags", ollama_url(port));
    match client.get(url).send().and_then(|response| response.text()) {
        Ok(body) => {
            let body = body.to_lowercase();
            body.contains("llama3.2") && body.contains("nomic-embed-text")
        }
        Err(_) => false,
    }
}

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
        fs::create_dir_all(parent).map_err(|error| format!("log PostgreSQL non creato: {error}"))?;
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
        fs::create_dir_all(parent).map_err(|error| format!("log pg_ctl non creato: {error}"))?;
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
        return Err(format!(
            "PostgreSQL non avviato: {}",
            detail.trim()
        ));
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

fn stop_postgres(runtime: &Path) {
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

fn persist_env_updates(updates: &[(&str, String)]) {
    // Aggiorna solo il file locale generato dall'app. Un .env portable
    // accanto all'eseguibile resta dell'utente e non viene riscritto.
    let path = local_config_path();
    let Ok(text) = fs::read_to_string(&path) else {
        return;
    };
    let mut lines: Vec<String> = Vec::new();
    let mut written: Vec<&str> = Vec::new();
    for line in text.lines() {
        let trimmed = line.trim();
        if let Some((key, _)) = trimmed.split_once('=') {
            if let Some((name, value)) = updates.iter().find(|(name, _)| *name == key.trim()) {
                lines.push(format!("{name}={value}"));
                written.push(name);
                continue;
            }
        }
        lines.push(line.to_string());
    }
    for (name, value) in updates {
        if !written.contains(name) {
            lines.push(format!("{name}={value}"));
        }
    }
    let mut content = lines.join("\r\n");
    content.push_str("\r\n");
    let _ = fs::write(path, content);
}

fn persist_installation_info(postgres_port: u16, ollama_port: u16, backend_port: u16) {
    let content = format!(
        "{{\n  \"postgres_port\": {postgres_port},\n  \"ollama_port\": {ollama_port},\n  \"backend_port\": {backend_port},\n  \"database\": \"{DATABASE_NAME}\",\n  \"database_user\": \"{DATABASE_USER}\"\n}}\n"
    );
    let _ = fs::write(data_dir().join("install.json"), content);
}

fn process_state_path() -> PathBuf {
    data_dir().join("processes.txt")
}

fn persist_process_state(processes: &Processes) {
    let mut content = String::new();
    if let Some(child) = processes.backend.as_ref() {
        content.push_str(&format!("backend_pid={}\n", child.id()));
    }
    if let Some(child) = processes.ollama.as_ref() {
        content.push_str(&format!("ollama_pid={}\n", child.id()));
    }
    if content.is_empty() {
        let _ = fs::remove_file(process_state_path());
    } else {
        let _ = fs::write(process_state_path(), content);
    }
}

fn kill_pid_if_matches(pid: u32, expected: &str) {
    let output = Command::new("tasklist")
        .args([
            "/FI",
            &format!("PID eq {pid}"),
            "/FO",
            "CSV",
            "/NH",
        ])
        .creation_flags(CREATE_NO_WINDOW)
        .output();
    let Ok(output) = output else {
        return;
    };
    let listing = String::from_utf8_lossy(&output.stdout).to_lowercase();
    if !listing.contains(&expected.to_lowercase()) {
        return;
    }
    let _ = Command::new("taskkill")
        .args(["/PID", &pid.to_string(), "/T", "/F"])
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
}

fn stop_orphan_processes() {
    let Ok(text) = fs::read_to_string(process_state_path()) else {
        return;
    };
    for line in text.lines() {
        let Some((name, value)) = line.split_once('=') else {
            continue;
        };
        let Ok(pid) = value.trim().parse::<u32>() else {
            continue;
        };
        match name.trim() {
            "backend_pid" => kill_pid_if_matches(pid, "backend-server.exe"),
            "ollama_pid" => kill_pid_if_matches(pid, "ollama.exe"),
            _ => {}
        }
    }
    let _ = fs::remove_file(process_state_path());
}

fn ensure_postgres_running(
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

fn ensure_ollama_running(
    runtime: &Path,
    config: &mut HashMap<String, String>,
) -> Result<(u16, Option<Child>), String> {
    let configured = ollama_port(config);
    if wait_tcp(configured, Duration::from_millis(800)) && ollama_models_ready(configured) {
        return Ok((configured, None));
    }

    let port = if port_is_free(configured) {
        configured
    } else {
        find_free_port(OLLAMA_DEFAULT_PORT)
            .ok_or_else(|| "nessuna porta libera per Ollama locale".to_string())?
    };
    if port != configured {
        config.insert("OLLAMA_BASE_URL".into(), ollama_url(port));
    }

    let models = runtime.join("ollama-models");
    if !models.is_dir() {
        return Err("modelli Ollama non trovati nel runtime incluso".into());
    }
    let log_dir = data_dir().join("logs");
    fs::create_dir_all(&log_dir)
        .map_err(|error| format!("cartella log non creata: {error}"))?;
    let stdout = OpenOptions::new()
        .create(true)
        .append(true)
        .open(log_dir.join("ollama.log"))
        .map_err(|error| format!("log Ollama non creato: {error}"))?;
    let stderr = stdout
        .try_clone()
        .map_err(|error| format!("log Ollama non duplicato: {error}"))?;

    let mut child = Command::new(runtime.join("ollama").join("ollama.exe"))
        .arg("serve")
        .env("OLLAMA_HOST", format!("127.0.0.1:{port}"))
        .env("OLLAMA_MODELS", &models)
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(Stdio::from(stdout))
        .stderr(Stdio::from(stderr))
        .spawn()
        .map_err(|error| format!("Ollama non avviato: {error}"))?;

    if !wait_http(
        &format!("{}/api/tags", ollama_url(port)),
        Duration::from_secs(90),
    ) {
        let _ = child.kill();
        return Err(format!(
            "Ollama non ha risposto sulla porta {port} entro 90 secondi"
        ));
    }
    if !ollama_models_ready(port) {
        return Err("Ollama è avviato ma i modelli inclusi non sono disponibili".into());
    }
    Ok((port, Some(child)))
}

fn spawn_backend(config: &HashMap<String, String>, port: u16) -> Result<Child, String> {
    let backend_dir = root().join("backend");
    let static_dir = root().join("frontend").join("out-desktop");
    let upload_dir = config
        .get("UPLOAD_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| data_dir().join("uploads"));
    fs::create_dir_all(&upload_dir)
        .map_err(|error| format!("cartella upload non creata: {error}"))?;

    // In una installazione congelata usiamo l'eseguibile PyInstaller; in
    // sviluppo resta disponibile il normale `python -m uvicorn`.
    let bundled = backend_dir.join("backend-server.exe");
    let configured = config
        .get("BACKEND_EXECUTABLE")
        .map(PathBuf::from)
        .filter(|path| !path.as_os_str().is_empty());
    let (program, args) =
        if let Some(executable) = configured.or_else(|| bundled.is_file().then_some(bundled)) {
            (executable, Vec::new())
        } else {
            let python = config
                .get("BACKEND_PYTHON")
                .map(String::as_str)
                .unwrap_or("python");
            (
                PathBuf::from(python),
                vec![
                    "-m".to_string(),
                    "uvicorn".to_string(),
                    "app.main:app".to_string(),
                    "--host".to_string(),
                    "127.0.0.1".to_string(),
                    "--port".to_string(),
                    port.to_string(),
                ],
            )
        };

    Command::new(program)
        .args(args)
        .current_dir(backend_dir)
        .env("PORT", port.to_string())
        .env(
            "DATABASE_URL",
            config.get("DATABASE_URL").map(String::as_str).unwrap_or(""),
        )
        .env(
            "OLLAMA_BASE_URL",
            config
                .get("OLLAMA_BASE_URL")
                .map(String::as_str)
                .unwrap_or(""),
        )
        .env(
            "JWT_SECRET",
            config.get("JWT_SECRET").map(String::as_str).unwrap_or(""),
        )
        .env(
            "STORAGE_ENCRYPTION_KEY",
            config
                .get("STORAGE_ENCRYPTION_KEY")
                .map(String::as_str)
                .unwrap_or(""),
        )
        .env(
            "APP_MODE",
            config
                .get("APP_MODE")
                .map(String::as_str)
                .unwrap_or("single_user"),
        )
        .env("DESKTOP_STATIC_DIR", static_dir)
        .env("UPLOAD_DIR", upload_dir)
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|error| format!("backend non avviato: {error}"))
}

#[tauri::command]
fn bootstrap(state: State<'_, AppState>) -> Result<BootstrapReport, String> {
    debug_log("bootstrap: inizio");
    let mut config = load_config();
    debug_log("bootstrap: configurazione caricata");
    if let Err(error) = validate_config(&config) {
        debug_log(&format!("bootstrap: configurazione non valida: {error}"));
        return Err(error);
    }
    let port: u16 = config
        .get("PORT")
        .and_then(|value| value.parse().ok())
        .unwrap_or(BACKEND_DEFAULT_PORT);
    let runtime = runtime_root();
    let mut services = Vec::new();
    let mut problems: Vec<String> = Vec::new();

    let configured_database = config
        .get("DATABASE_URL")
        .and_then(|url| parse_database_url(url))
        .map(|settings| settings.port)
        .unwrap_or(5432);
    let configured_ollama = ollama_port(&config);

    let mut database_ready = false;
    if let Some(runtime) = runtime.as_deref() {
        match ensure_postgres_running(runtime, &mut config) {
            Ok(database_port) => {
                database_ready = wait_tcp(database_port, Duration::from_secs(5));
                if let Ok(mut processes) = state.processes.lock() {
                    processes.postgres_started = database_ready;
                }
            }
            Err(error) => {
                debug_log(&format!("bootstrap: PostgreSQL non avviato: {error}"));
                problems.push(error);
            }
        }
    } else {
        database_ready = wait_tcp(configured_database, Duration::from_secs(3));
    }
    let database_port = config
        .get("DATABASE_URL")
        .and_then(|url| parse_database_url(url))
        .map(|settings| settings.port)
        .unwrap_or(configured_database);
    debug_log(&format!(
        "bootstrap: database_ready={database_ready} porta={database_port}"
    ));
    services.push(ServiceStatus {
        label: "Database locale".into(),
        ready: database_ready,
        detail: if database_ready {
            format!("PostgreSQL raggiungibile su 127.0.0.1:{database_port}")
        } else {
            format!("PostgreSQL non raggiungibile su 127.0.0.1:{database_port}")
        },
    });

    let mut ollama_ready = false;
    if let Some(runtime) = runtime.as_deref() {
        match ensure_ollama_running(runtime, &mut config) {
            Ok((ollama_port, child)) => {
                if let Some(child) = child {
                    if let Ok(mut processes) = state.processes.lock() {
                        processes.ollama = Some(child);
                    }
                }
                ollama_ready = wait_tcp(ollama_port, Duration::from_secs(2));
            }
            Err(error) => {
                debug_log(&format!("bootstrap: Ollama non avviato: {error}"));
                problems.push(error);
            }
        }
    } else if wait_tcp(configured_ollama, Duration::from_millis(800)) {
        ollama_ready = true;
    } else {
        match Command::new("ollama")
            .arg("serve")
            .creation_flags(CREATE_NO_WINDOW)
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
        {
            Ok(child) => {
                if let Ok(mut processes) = state.processes.lock() {
                    processes.ollama = Some(child);
                }
                ollama_ready = wait_tcp(configured_ollama, Duration::from_secs(30));
            }
            Err(_) => {}
        }
    }
    let ollama_port = ollama_port(&config);
    debug_log(&format!(
        "bootstrap: ollama_ready={ollama_ready} porta={ollama_port}"
    ));
    services.push(ServiceStatus {
        label: "Ollama".into(),
        ready: ollama_ready,
        detail: if ollama_ready {
            format!("Modelli locali disponibili su 127.0.0.1:{ollama_port}")
        } else {
            "Ollama o i modelli locali non sono disponibili".into()
        },
    });

    if runtime.is_some() {
        let database_url = config
            .get("DATABASE_URL")
            .cloned()
            .unwrap_or_default();
        persist_env_updates(&[
            ("DATABASE_URL", database_url),
            ("OLLAMA_BASE_URL", ollama_url(ollama_port)),
        ]);
        persist_installation_info(database_port, ollama_port, port);
    }

    let (backend_ready, backend_detail) = if wait_tcp(port, Duration::from_millis(400)) {
        (true, "API già in ascolto".into())
    } else {
        match spawn_backend(&config, port) {
            Ok(child) => {
                if let Ok(mut processes) = state.processes.lock() {
                    processes.backend = Some(child);
                }
                let ready = wait_http(
                    &format!("http://127.0.0.1:{port}/api/health"),
                    Duration::from_secs(90),
                );
                let detail = if ready {
                    "API pronta".into()
                } else {
                    "API non ha risposto entro 90 secondi".into()
                };
                (ready, detail)
            }
            Err(error) => (false, error),
        }
    };
    if let Ok(processes) = state.processes.lock() {
        persist_process_state(&processes);
    }
    debug_log(&format!(
        "bootstrap: backend_ready={backend_ready} dettaglio={backend_detail}"
    ));
    services.push(ServiceStatus {
        label: "Backend DocuSense".into(),
        ready: backend_ready,
        detail: backend_detail,
    });

    let ready = database_ready && ollama_ready && backend_ready;
    Ok(BootstrapReport {
        ready,
        services,
        detail: if ready {
            String::new()
        } else if problems.is_empty() {
            "Completa i servizi mancanti e riprova.".into()
        } else {
            problems.join(" ")
        },
        dashboard_url: format!("http://127.0.0.1:{port}/"),
    })
}

fn stop_processes(state: &AppState) {
    let (backend, ollama, postgres_started) = if let Ok(mut processes) = state.processes.lock() {
        let backend = processes.backend.take();
        let ollama = processes.ollama.take();
        let postgres_started = processes.postgres_started;
        processes.postgres_started = false;
        (backend, ollama, postgres_started)
    } else {
        (None, None, false)
    };

    if let Some(mut child) = backend {
        let _ = child.kill();
        let _ = child.wait();
    }
    if let Some(mut child) = ollama {
        let _ = child.kill();
        let _ = child.wait();
    }
    if postgres_started {
        if let Some(runtime) = runtime_root() {
            stop_postgres(&runtime);
        }
    }
    let _ = fs::remove_file(process_state_path());
}

fn stop_services_from_cli() {
    stop_orphan_processes();
    if let Some(runtime) = runtime_root() {
        stop_postgres(&runtime);
    }
}

#[tauri::command]
fn shutdown(state: State<'_, AppState>) -> Result<(), String> {
    stop_processes(&state);
    Ok(())
}

fn main() {
    // Usato dagli hook dell'installer prima di aggiornare o disinstallare.
    if std::env::args().any(|argument| argument == "--stop-services") {
        stop_services_from_cli();
        return;
    }

    tauri::Builder::default()
        .manage(AppState::default())
        .invoke_handler(tauri::generate_handler![bootstrap, shutdown])
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                stop_processes(window.state::<AppState>().inner());
            }
        })
        .run(tauri::generate_context!())
        .expect("errore avvio DocuSense Desktop");
}
