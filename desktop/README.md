# DocuSense Desktop (Windows)

Wrapper Tauri che conserva lo stack attuale: FastAPI, PostgreSQL + pgvector,
Ollama e lo stesso motore RAG. Non è una riscrittura nativa: la finestra
carica il frontend Next.js esportato in statico, servito dal backend sullo
stesso indirizzo `127.0.0.1`.

## Stato attuale

Il launcher è verificato in modalità release:

- valida la configurazione prima di avviare qualunque servizio;
- avvia il backend FastAPI sul loopback (porta predefinita `8765`);
- attende database e Ollama su `127.0.0.1`;
- apre la dashboard nella WebView solo quando `/api/health` risponde.

PostgreSQL e Ollama **non sono ancora inclusi nell'eseguibile**: devono essere
già disponibili in locale. Per ora il modo più semplice è Docker Desktop con
`docker compose up -d db ollama`, mantenendo però l'interfaccia desktop come
applicazione Windows separata.

## Prerequisiti

- Windows 10/11 con WebView2 Runtime;
- Docker Desktop (solo per `db` e `ollama`, se non li hai già in locale);
- Node.js 20+;
- Rust con toolchain MSVC (`vcvars64.bat`) e Build Tools 2022;
- Python 3.11 con le dipendenze di `backend/requirements.txt` e PyInstaller.

## Primo avvio dalla sorgente

Dalla radice del repository:

```powershell
python scripts/setup_local_env.py
docker compose up -d db ollama
docker compose exec ollama ollama pull llama3.2:latest
docker compose exec ollama ollama pull nomic-embed-text:latest
```

Crea poi il venv desktop e le dipendenze:

```powershell
py -3.11 -m venv desktop\.venv
desktop\.venv\Scripts\python.exe -m pip install --upgrade pip
desktop\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt pyinstaller
cd desktop
npm install
npm run build
```

Avvia i servizi di supporto e compila l'app:

```powershell
$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
$vc = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
cmd /c "`"$vc`" && npm run tauri -- build"
```

Esegui `desktop\src-tauri\target\release\docusense-desktop.exe`.

## Configurazione

Il launcher legge, in ordine:

1. valori predefiniti sicuri (loopback, porte locali);
2. `.env` della radice del repository;
3. `desktop\.env`, che può sovrascrivere solo le impostazioni desktop.

Le variabili rilevanti sono:

| Variabile | Uso |
| --- | --- |
| `BACKEND_PYTHON` | Python con le dipendenze del backend, nella build sorgente |
| `BACKEND_EXECUTABLE` | Percorso alternativo del backend congelato (opzionale) |
| `PORT` | Porta loopback del backend (predefinita `8765`) |
| `APP_MODE` | `single_user` (predefinito desktop): solo account proprietario e admin nascosto; `web` mantiene la registrazione pubblica |
| `DATABASE_URL` | Deve puntare a PostgreSQL su `127.0.0.1` (il nome Docker `db` viene riscritto) |
| `OLLAMA_BASE_URL` | Deve puntare a Ollama su `127.0.0.1` (il nome Docker `ollama` viene riscritto) |
| `JWT_SECRET` | Obbligatorio, almeno 32 caratteri, non segnaposto |
| `STORAGE_ENCRYPTION_KEY` | Obbligatoria, almeno 32 caratteri, non segnaposto |
| `UPLOAD_DIR` | Cartella dei file cifrati, predefinita `%LOCALAPPDATA%\DocuSense\uploads` |

La validazione è fail-closed: se una chiave manca o è un segnaposto noto,
l'app mostra l'errore e non espone alcuna API. Nessun segreto finisce nel
repository o nei log di diagnostica.

## Primo avvio

In `APP_MODE=single_user` la prima apertura mostra la configurazione guidata:
verifica di database, motore AI, modelli e spazio disponibile, poi creazione
dell'account proprietario. Dopo la
creazione dell'account la registrazione pubblica viene chiusa anche lato
backend, mentre il ruolo admin resta attivo per le autorizzazioni.

L'interfaccia quotidiana non mostra le pagine di amministrazione: diagnostiche,
audit, qualità RAG, sicurezza e gestione utenti sono raggruppate in
**Impostazioni avanzate**, visibili solo al proprietario. I ruoli e le ACL del
backend non sono stati rimossi.

Per abilitare log diagnostici temporanei (solo stati, mai chiavi):

```powershell
$env:DOCUSENSE_DEBUG = '1'
```

Il file risultante è `%TEMP%\docusense-desktop-debug.log`.

## Build distribuibile

Dal prompt **x64 Native Tools for VS 2022**, nella radice del repository:

```powershell
python desktop\scripts\build_release.py
```

Lo script:

1. esporta il frontend in `frontend\out-desktop`;
2. compila l'eseguibile Tauri con `custom-protocol`;
3. congela il backend con PyInstaller;
4. copia tutto in `desktop\release\`.

Layout risultante:

```text
desktop/release/
  DocuSense Desktop.exe
  .env                  <- generato localmente, mai distribuito
  backend/
    backend-server.exe
    _internal/
  frontend/
    out-desktop/
```

Copia in `desktop\release\.env` un file generato localmente con
`python scripts/setup_local_env.py`. Ogni installazione deve avere chiavi
proprie: non condividere né committare quel file.

## Limiti noti

- Il bundle non contiene ancora PostgreSQL, pgvector, Ollama né i modelli:
  vanno installati/avviati separatamente sul PC.
- Non è previsto code signing né aggiornamento automatico.
- La build richiede un prompt con ambiente MSVC inizializzato.
- Il frontend desktop è servito dallo stesso origin del backend: non serve
  configurare CORS o un proxy separato.
