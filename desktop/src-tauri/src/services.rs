//! Orchestrazione dei servizi desktop e comandi Tauri.

use std::collections::HashMap;
use std::fs;
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;

use serde::Serialize;
use tauri::State;

use crate::config::{
    data_dir, load_config, ollama_port, ollama_url, parse_database_url, persist_env_updates,
    persist_installation_info, root, runtime_root, validate_config, BACKEND_DEFAULT_PORT,
};
use crate::ollama::ensure_ollama_running;
use crate::postgres::{ensure_postgres_running, stop_postgres};
use crate::util::{debug_log, wait_http, wait_tcp, CREATE_NO_WINDOW};

#[derive(Default)]
pub struct Processes {
    backend: Option<Child>,
    ollama: Option<Child>,
    postgres_started: bool,
}

#[derive(Default)]
pub struct AppState {
    processes: Mutex<Processes>,
}

#[derive(Serialize)]
pub struct ServiceStatus {
    label: String,
    ready: bool,
    detail: String,
}

#[derive(Serialize)]
pub struct BootstrapReport {
    ready: bool,
    services: Vec<ServiceStatus>,
    detail: String,
    dashboard_url: String,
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
pub fn bootstrap(state: State<'_, AppState>) -> Result<BootstrapReport, String> {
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

pub fn stop_processes(state: &AppState) {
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

pub fn stop_services_from_cli() {
    stop_orphan_processes();
    if let Some(runtime) = runtime_root() {
        stop_postgres(&runtime);
    }
}

#[tauri::command]
pub fn shutdown(state: State<'_, AppState>) -> Result<(), String> {
    stop_processes(&state);
    Ok(())
}
