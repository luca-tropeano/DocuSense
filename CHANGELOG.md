# Changelog

Tutte le modifiche rilevanti sono documentate in questo file.

Il formato segue [Keep a Changelog](https://keepachangelog.com/it/1.1.0/) e il
progetto adotta il [versionamento semantico](https://semver.org/lang/it/).

## [0.1.0] - 2026-12-07

Prima release pubblica.

### Aggiunto

- Applicazione desktop Windows single-user con backend FastAPI, frontend e
  database locale inclusi.
- Runtime bundled senza Docker: PostgreSQL 16 con pgvector, Ollama e i modelli
  `llama3.2` e `nomic-embed-text`.
- Installer NSISBI e versione portable generate da sorgente.
- Configurazione e chiavi generate al primo avvio in `%LOCALAPPDATA%\DocuSense`.
- Upload, versioning, anteprime, ACL, audit, ricerca e chat RAG sui documenti.
- Modalità anonima fail-closed con NER italiano e token opachi.
- Cifratura degli originali con AES-256-GCM nella modalità non anonima.
- Backup, ripristino e rimozione dati tramite script PowerShell inclusi.
- Tool AI: confronto, quiz, estrazione, export Excel e analisi di sicurezza.
- API, frontend web e immagini container opzionali (GHCR).
- CI per backend, frontend, Compose, immagini container e build desktop Windows.

### Sicurezza

- Nessun segreto nel repository: `.env` e artefatti di build sono ignorati.
- Chiavi di cifratura e JWT generate casualmente per ogni installazione.
- Servizi desktop vincolati a `127.0.0.1`.

### Limiti noti

- L'installer non è firmato: SmartScreen può mostrare un avviso.
- Nessun aggiornamento automatico: si installa la nuova versione sopra la
  precedente, conservando i dati locali.
- Il runtime Ollama è CPU/Vulkan, senza accelerazione CUDA/ROCm.
- L'installer completo supera i 2 GiB e non può essere caricato come singolo
  asset su GitHub Releases: va suddiviso in parti.
- Le immagini `ghcr.io` sono opzionali; l'esperienza supportata resta
  l'installazione locale da sorgente o tramite installer.

[0.1.0]: https://github.com/luca-tropeano/DocuSense/releases/tag/v0.1.0
