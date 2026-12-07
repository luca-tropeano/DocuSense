#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod config;
mod ollama;
mod postgres;
mod services;
mod util;

use services::{bootstrap, shutdown, stop_processes, stop_services_from_cli, AppState};
use tauri::Manager;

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
