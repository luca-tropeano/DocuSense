#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::collections::HashMap;
use std::fs;
use std::fs::OpenOptions;
use std::io::Write;
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use rand::{distr::Alphanumeric, Rng};
use serde::Serialize;
use tauri::{Manager, State};

#[derive(Default)]
struct Processes {
    backend: Option<Child>,
    ollama: Option<Child>,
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
    // I file cifrati restano nel profilo utente, mai nella cartella del programma.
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

fn ensure_installed_config() -> Option<PathBuf> {
    let local = local_config_path();
    if local.is_file() {
        return Some(local);
    }
    if let Some(parent) = local.parent() {
        fs::create_dir_all(parent).ok()?;
    }
    let content = format!(
        "# Configurazione locale generata da DocuSense Desktop.\n\
         # Non condividere questo file: contiene le chiavi di cifratura.\n\
         APP_MODE=single_user\n\
         PORT=8765\n\
         DATABASE_URL=postgresql+asyncpg://documentsense:documentsense@127.0.0.1:5432/documentsense\n\
         OLLAMA_BASE_URL=http://127.0.0.1:11434\n\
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
    config.insert("PORT".into(), "8765".into());
    config.insert("BACKEND_PYTHON".into(), "python".into());
    config.insert("BACKEND_EXECUTABLE".into(), String::new());
    // La build desktop è personale: un solo proprietario, admin nascosto e
    // registrazione pubblica chiusa dopo il primo avvio.
    config.insert("APP_MODE".into(), "single_user".into());
    config.insert(
        "DATABASE_URL".into(),
        "postgresql+asyncpg://documentsense:documentsense@127.0.0.1:5432/documentsense".into(),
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

fn wait_http(url: &str, timeout: Duration) -> bool {
    let client = match reqwest::blocking::Client::builder()
        .timeout(Duration::from_secs(2))
        .build()
    {
        Ok(client) => client,
        Err(_) => return false,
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
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|error| format!("backend non avviato: {error}"))
}

#[tauri::command]
fn bootstrap(state: State<'_, AppState>) -> Result<BootstrapReport, String> {
    debug_log("bootstrap: inizio");
    let config = load_config();
    debug_log("bootstrap: configurazione caricata");
    if let Err(error) = validate_config(&config) {
        debug_log(&format!("bootstrap: configurazione non valida: {error}"));
        return Err(error);
    }
    let port: u16 = config
        .get("PORT")
        .and_then(|value| value.parse().ok())
        .unwrap_or(8765);
    let mut services = Vec::new();

    let database_ready = wait_tcp(5432, Duration::from_secs(3));
    debug_log(&format!("bootstrap: database_ready={database_ready}"));
    services.push(ServiceStatus {
        label: "Database locale".into(),
        ready: database_ready,
        detail: if database_ready {
            "PostgreSQL raggiungibile".into()
        } else {
            "PostgreSQL non raggiungibile su 127.0.0.1:5432".into()
        },
    });

    let ollama_ready = if wait_tcp(11434, Duration::from_millis(800)) {
        true
    } else {
        match Command::new("ollama")
            .arg("serve")
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
        {
            Ok(child) => {
                let mut processes = state
                    .processes
                    .lock()
                    .map_err(|_| "stato dei processi non disponibile".to_string())?;
                processes.ollama = Some(child);
                wait_tcp(11434, Duration::from_secs(20))
            }
            Err(_) => false,
        }
    };
    debug_log(&format!("bootstrap: ollama_ready={ollama_ready}"));
    services.push(ServiceStatus {
        label: "Ollama".into(),
        ready: ollama_ready,
        detail: if ollama_ready {
            "modello locale disponibile".into()
        } else {
            "Ollama non disponibile: installalo o avvialo".into()
        },
    });

    let (backend_ready, backend_detail) = if wait_tcp(port, Duration::from_millis(400)) {
        (true, "API già in ascolto".into())
    } else {
        match spawn_backend(&config, port) {
            Ok(child) => {
                let mut processes = state
                    .processes
                    .lock()
                    .map_err(|_| "stato dei processi non disponibile".to_string())?;
                processes.backend = Some(child);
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
        } else {
            "Completa i servizi mancanti e riprova.".into()
        },
        dashboard_url: format!("http://127.0.0.1:{port}/"),
    })
}

fn stop_processes(state: &AppState) {
    if let Ok(mut processes) = state.processes.lock() {
        if let Some(child) = processes.backend.as_mut() {
            let _ = child.kill();
        }
        if let Some(child) = processes.ollama.as_mut() {
            let _ = child.kill();
        }
        processes.backend = None;
        processes.ollama = None;
    }
}

#[tauri::command]
fn shutdown(state: State<'_, AppState>) -> Result<(), String> {
    stop_processes(&state);
    Ok(())
}

fn main() {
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
