//! Avvio e verifica di Ollama con i modelli inclusi nel runtime.

use std::collections::HashMap;
use std::fs;
use std::fs::OpenOptions;
use std::os::windows::process::CommandExt;
use std::path::Path;
use std::process::{Child, Command, Stdio};
use std::time::Duration;

use crate::config::{data_dir, ollama_port, ollama_url, OLLAMA_DEFAULT_PORT};
use crate::util::{
    find_free_port, http_client, port_is_free, wait_http, wait_tcp, CREATE_NO_WINDOW,
};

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

pub fn ensure_ollama_running(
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
