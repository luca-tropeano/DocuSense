//! Utility di runtime condivise: log diagnostico, porte e attese HTTP/TCP.

use std::fs::OpenOptions;
use std::io::Write;
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::PathBuf;
use std::thread;
use std::time::{Duration, Instant};

pub const CREATE_NO_WINDOW: u32 = 0x0800_0000;

pub fn debug_log(message: &str) {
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

pub fn port_is_free(port: u16) -> bool {
    TcpListener::bind(("127.0.0.1", port)).is_ok()
}

pub fn find_free_port(preferred: u16) -> Option<u16> {
    (preferred..preferred.saturating_add(100)).find(|port| port_is_free(*port))
}

pub fn wait_tcp(port: u16, timeout: Duration) -> bool {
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

pub fn http_client() -> Option<reqwest::blocking::Client> {
    reqwest::blocking::Client::builder()
        .timeout(Duration::from_secs(3))
        .build()
        .ok()
}

pub fn wait_http(url: &str, timeout: Duration) -> bool {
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
