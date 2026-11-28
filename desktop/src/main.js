import { invoke } from "@tauri-apps/api/core";
import "./styles.css";

const services = document.getElementById("services");
const message = document.getElementById("message");
const retry = document.getElementById("retry");

document.title = "DocuSense Desktop — avvio";

function render(report) {
  services.replaceChildren();
  for (const service of report.services) {
    const item = document.createElement("li");
    item.className = service.ready ? "ready" : "waiting";
    item.textContent = `${service.ready ? "✓" : "…"} ${service.label}: ${service.detail}`;
    services.append(item);
  }
  message.textContent = report.ready
    ? "Ambiente pronto. Apro DocuSense…"
    : report.detail || "Alcuni servizi non sono ancora disponibili.";
  retry.hidden = report.ready;
}

async function bootstrap() {
  message.textContent = "Verifica dei servizi in corso…";
  retry.hidden = true;
  try {
    const report = await invoke("bootstrap");
    render(report);
    if (report.ready) {
      window.location.href = report.dashboard_url;
    }
  } catch (error) {
    document.title = `Errore: ${error}`;
    services.replaceChildren();
    message.textContent = `Avvio non riuscito: ${error}`;
    retry.hidden = false;
  }
}

retry.addEventListener("click", bootstrap);
bootstrap();
