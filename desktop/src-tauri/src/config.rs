//! Percorsi, costanti e caricamento della configurazione desktop.

use std::collections::HashMap;
use std::fs;
use std::fs::OpenOptions;
use std::io::Write;
use std::path::PathBuf;

use rand::{distr::Alphanumeric, Rng};

use crate::util::find_free_port;

pub const POSTGRES_DEFAULT_PORT: u16 = 55_432;
pub const OLLAMA_DEFAULT_PORT: u16 = 55_434;
pub const BACKEND_DEFAULT_PORT: u16 = 8_765;
pub const DATABASE_NAME: &str = "documentsense";
pub const DATABASE_USER: &str = "documentsense";

#[derive(Clone)]
pub struct DatabaseSettings {
    pub user: String,
    pub password: String,
    pub port: u16,
    pub database: String,
}

pub fn root() -> PathBuf {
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

pub fn data_dir() -> PathBuf {
    // I file cifrati e il database restano nel profilo utente, mai nella
    // cartella del programma.
    if let Ok(base) = std::env::var("LOCALAPPDATA") {
        PathBuf::from(base).join("DocuSense")
    } else {
        root().join("data")
    }
}

pub fn installed_root() -> Option<PathBuf> {
    // Solo un'installazione/portable reale ha backend e frontend accanto all'exe:
    // in sviluppo l'eseguibile resta dentro target/ e usa il repository.
    let exe = std::env::current_exe().ok()?;
    let dir = exe.parent()?.to_path_buf();
    (dir.join("backend").is_dir() && dir.join("frontend").is_dir()).then_some(dir)
}

pub fn runtime_root() -> Option<PathBuf> {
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

pub fn validate_config(config: &HashMap<String, String>) -> Result<(), String> {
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

pub fn load_config() -> HashMap<String, String> {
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

pub fn parse_database_url(url: &str) -> Option<DatabaseSettings> {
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

pub fn database_url(settings: &DatabaseSettings, port: u16) -> String {
    format!(
        "postgresql+asyncpg://{}:{}@127.0.0.1:{port}/{}",
        settings.user, settings.password, settings.database
    )
}

pub fn ollama_port(config: &HashMap<String, String>) -> u16 {
    config
        .get("OLLAMA_BASE_URL")
        .and_then(|url| url.rsplit_once(':'))
        .and_then(|(_, value)| value.trim_end_matches('/').parse().ok())
        .unwrap_or(OLLAMA_DEFAULT_PORT)
}

pub fn ollama_url(port: u16) -> String {
    format!("http://127.0.0.1:{port}")
}

pub fn persist_env_updates(updates: &[(&str, String)]) {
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

pub fn persist_installation_info(postgres_port: u16, ollama_port: u16, backend_port: u16) {
    let content = format!(
        "{{\n  \"postgres_port\": {postgres_port},\n  \"ollama_port\": {ollama_port},\n  \"backend_port\": {backend_port},\n  \"database\": \"{DATABASE_NAME}\",\n  \"database_user\": \"{DATABASE_USER}\"\n}}\n"
    );
    let _ = fs::write(data_dir().join("install.json"), content);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_local_database_url() {
        let parsed = parse_database_url(
            "postgresql+asyncpg://documentsense:secret@127.0.0.1:55432/documentsense",
        )
        .expect("url valida");
        assert_eq!(parsed.user, "documentsense");
        assert_eq!(parsed.password, "secret");
        assert_eq!(parsed.port, 55_432);
        assert_eq!(parsed.database, "documentsense");
    }

    #[test]
    fn rejects_non_postgres_url() {
        assert!(parse_database_url("postgresql://user:pass@localhost/db").is_none());
        assert!(parse_database_url("postgresql+asyncpg://user@127.0.0.1/db").is_none());
    }

    #[test]
    fn reads_ollama_port_with_trailing_slash() {
        let mut config = HashMap::new();
        config.insert(
            "OLLAMA_BASE_URL".to_string(),
            "http://127.0.0.1:55434/".to_string(),
        );
        assert_eq!(ollama_port(&config), 55_434);
    }
}
