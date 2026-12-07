# DocuSense Desktop (Windows)

Wrapper Tauri che conserva lo stack attuale: FastAPI, PostgreSQL + pgvector,
Ollama e lo stesso motore RAG. Non è una riscrittura nativa: la finestra
carica il frontend Next.js esportato in statico, servito dal backend sullo
stesso indirizzo `127.0.0.1`.

L'installer è **all-in-one**: include PostgreSQL 16 con pgvector, Ollama per
Windows e i modelli `llama3.2:latest` e `nomic-embed-text:latest`. Non richiede
Docker, PostgreSQL, pgvector o Ollama già installati sul PC.

## Stato attuale

Il launcher:

- valida la configurazione prima di avviare qualunque servizio;
- inizializza un cluster PostgreSQL privato in
  `%LOCALAPPDATA%\DocuSense\postgres` al primo avvio;
- avvia PostgreSQL e Ollama inclusi su `127.0.0.1`, usando porte dedicate
  (`55432` e `55434`) con fallback automatico su una porta libera;
- avvia il backend FastAPI sul loopback (porta predefinita `8765`);
- apre la dashboard nella WebView solo quando `/api/health` risponde;
- al primo avvio di un'installazione nuova genera in
  `%LOCALAPPDATA%\DocuSense\.env` chiavi casuali e una password PostgreSQL
  casuale, senza includerle nel pacchetto;
- ferma PostgreSQL, Ollama e il backend alla chiusura della finestra.

La build produce una cartella portable e un installer Windows NSIS
(`desktop\release\installer\...-setup.exe`). L'installer non contiene `.env`,
database o dati utente: quelli restano nel profilo locale e non vengono
sovrascritti dagli aggiornamenti.

## Prerequisiti

Sul PC di destinazione:

- Windows 10/11 con WebView2 Runtime (presente di norma su Windows 11).

Per compilare dal repository:

- Node.js 20+;
- Rust con toolchain MSVC (`vcvars64.bat`) e Build Tools 2022;
- Python 3.11 con le dipendenze di `backend/requirements.txt` e PyInstaller;
- connessione a Internet alla prima build, per scaricare runtime e modelli
  nella cache locale.

## Primo avvio dalla sorgente

Crea l'ambiente Python desktop e compila il launcher. Lo script
`build_release.py` prepara anche il runtime incluso:

```powershell
py -3.11 -m venv desktop\.venv
desktop\.venv\Scripts\python.exe -m pip install --upgrade pip
desktop\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt pyinstaller
cd desktop
npm install
python scripts\build_release.py
```

In alternativa, per compilare solo il launcher senza installer, prepara prima
il runtime con `python desktop\scripts\prepare_runtime.py`, poi esegui:

```powershell
$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
$vc = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
cmd /c "`"$vc`" && npm run tauri -- build --no-bundle"
```

Esegui `desktop\src-tauri\target\release\docusense-desktop.exe`.

## Configurazione

Il launcher legge, in ordine:

1. valori predefiniti sicuri (loopback, porte locali);
2. `.env` accanto all'eseguibile o nella radice del repository;
3. `desktop\.env`, che può sovrascrivere solo le impostazioni desktop;
4. `%LOCALAPPDATA%\DocuSense\.env`, creato al primo avvio dell'installer.

Se esiste già un `.env` accanto all'eseguibile, il launcher lo rispetta e non
crea la configurazione in `%LOCALAPPDATA%`: le installazioni portable esistenti
continuano a usare le stesse chiavi e gli stessi documenti.

Le variabili rilevanti sono:

| Variabile | Uso |
| --- | --- |
| `BACKEND_PYTHON` | Python con le dipendenze del backend, nella build sorgente |
| `BACKEND_EXECUTABLE` | Percorso alternativo del backend congelato (opzionale) |
| `PORT` | Porta loopback del backend (predefinita `8765`) |
| `APP_MODE` | `single_user` (predefinito desktop): solo account proprietario e admin nascosto; `web` mantiene la registrazione pubblica |
| `DATABASE_URL` | PostgreSQL locale; nell'installazione contiene la password casuale generata |
| `OLLAMA_BASE_URL` | Deve puntare a Ollama su `127.0.0.1` |
| `JWT_SECRET` | Obbligatorio, almeno 32 caratteri, non segnaposto |
| `STORAGE_ENCRYPTION_KEY` | Obbligatoria, almeno 32 caratteri, non segnaposto |
| `UPLOAD_DIR` | Cartella dei file cifrati, predefinita `%LOCALAPPDATA%\DocuSense\uploads` |

La validazione è fail-closed: se una chiave manca o è un segnaposto noto,
l'app mostra l'errore e non espone alcuna API. Nessun segreto finisce nel
repository o nei log di diagnostica.

Il file `%LOCALAPPDATA%\DocuSense\install.json` contiene solo porta PostgreSQL,
porta Ollama, porta backend e nomi di database/utente; non contiene password.

## Primo avvio

In `APP_MODE=single_user` la prima apertura mostra la configurazione guidata:
verifica di database, motore AI, modelli e spazio disponibile, poi creazione
dell'account proprietario. Dopo la creazione dell'account la registrazione
pubblica viene chiusa anche lato backend, mentre il ruolo admin resta attivo
per le autorizzazioni.

L'interfaccia quotidiana non mostra le pagine di amministrazione: diagnostiche,
audit, qualità RAG, sicurezza e gestione utenti sono raggruppate in
**Impostazioni avanzate**, visibili solo al proprietario. I ruoli e le ACL del
backend non sono stati rimossi.

Per abilitare log diagnostici temporanei (solo stati, mai chiavi):

```powershell
$env:DOCUSENSE_DEBUG = '1'
```

Il file risultante è `%TEMP%\docusense-desktop-debug.log`; i log dei servizi
inclusi sono in `%LOCALAPPDATA%\DocuSense\logs`.

## Installazione da installer

Requisiti: Windows 10/11 e WebView2 Runtime. Non servono Docker, PostgreSQL,
pgvector o Ollama.

1. Esegui `DocuSense Desktop_...-setup.exe`.
2. Avvia DocuSense. Al primo avvio l'app crea
   `%LOCALAPPDATA%\DocuSense\.env`, inizializza il database incluso e mostra la
   configurazione guidata del proprietario.

L'installer non è firmato: Windows SmartScreen può chiedere una conferma
esplicita. La firma del codice richiede un certificato di firma non incluso
nel repository.

Prima di un aggiornamento o della disinstallazione, gli hook NSIS eseguono
`docusense-desktop.exe --stop-services` per fermare i servizi inclusi. Lo
stesso comando è disponibile manualmente.

## Build distribuibile

Dal prompt **x64 Native Tools for VS 2022**, nella radice del repository:

```powershell
python desktop\scripts\build_release.py
```

Lo script:

1. esporta il frontend in `frontend\out-desktop`;
2. congela il backend con PyInstaller;
3. prepara backend, frontend e strumenti come risorse Tauri;
4. scarica o riusa dalla cache PostgreSQL, pgvector, Ollama e i modelli, poi li
   copia in `desktop\release\runtime`;
5. compila l'eseguibile e genera l'installer NSIS;
6. copia la versione portable e l'installer in `desktop\release\`.

La cache è `desktop\.cache\runtime` (gitignored) e può essere spostata con
`DOCUSENSE_RUNTIME_CACHE`. Se i modelli sono già presenti altrove, indica la
cartella con `DOCUSENSE_OLLAMA_MODELS`. Per riusare una toolchain NSISBI già
estratta, imposta `NSIS_PATH` alla cartella che contiene `makensis.exe`.

Poiché il payload supera i 2 GB, la build usa NSISBI (una variante di NSIS
oltre il limite standard). Le versioni correnti di Tauri CLI non leggono
`NSIS_PATH` su Windows: lo script prepara quindi la toolchain locale
`desktop\src-tauri\target\.tauri\NSIS` (abilitata da
`bundle.useLocalToolsDir`) e vi sovrappone NSISBI. La cartella `.tauri` è un
artefatto di build e non viene distribuita.

Layout risultante:

```text
desktop/release/
  DocuSense Desktop.exe          <- versione portable
  .env                           <- solo se creato localmente, mai distribuito
  backend/
    backend-server.exe
    _internal/
  frontend/
    out-desktop/
  runtime/
    postgres/                    <- PostgreSQL 16 + pgvector
    ollama/                      <- Ollama CPU/Vulkan
    ollama-models/               <- llama3.2 e nomic-embed-text
    THIRD_PARTY_NOTICES.txt
  tools/
    backup_data.ps1
    restore_data.ps1
    remove_data.ps1
    docusense_common.ps1
    docker-compose.desktop.yml   <- solo supporto allo sviluppo
  installer/
    DocuSense Desktop_0.1.0_x64-setup.exe
```

Il pacchetto non include `.env`, database o dati utente. Ogni installazione
genera chiavi e database propri al primo avvio. Per una versione portable
personalizzata puoi comunque creare un `.env` accanto all'eseguibile: in quel
caso viene usato al posto della configurazione in `%LOCALAPPDATA%`.

## Backup, ripristino e rimozione dati

Gli script sono in `desktop\release\tools\` (o `desktop\scripts\` nel
repository) e usano PostgreSQL incluso: Docker non è richiesto. DocuSense deve
essere chiuso.

```powershell
# Backup completo in Documenti (database + uploads + configurazione)
powershell -ExecutionPolicy Bypass -File tools\backup_data.ps1

# Ripristino: chiudi prima DocuSense
powershell -ExecutionPolicy Bypass -File tools\restore_data.ps1 -Backup "C:\...\DocuSense Backup ..." -Force
# Per ripristinare anche le chiavi di cifratura del backup:
powershell -ExecutionPolicy Bypass -File tools\restore_data.ps1 -Backup "..." -RestoreConfig -Force

# Rimozione dati locali, con backup di sicurezza automatico
powershell -ExecutionPolicy Bypass -File tools\remove_data.ps1
# Svuota anche il database DocuSense (non tocca i modelli Ollama)
powershell -ExecutionPolicy Bypass -File tools\remove_data.ps1 -ResetDatabase -Force
```

Gli script avviano il PostgreSQL incluso solo per la durata dell'operazione e
leggono credenziali e porta da `.env` e `install.json`. Il backup contiene
`config.env` con le chiavi di cifratura: senza quel file gli originali cifrati
non sono ripristinabili. Conservalo in un luogo protetto.

Per disinstallare il programma usa **Impostazioni > App**. L'installer ferma i
servizi e rimuove i file dell'app e il runtime incluso; database, upload e
configurazione restano in `%LOCALAPPDATA%\DocuSense` finché non li rimuovi con
gli script sopra.

## Release pubblica

La versione del prodotto è `0.1.0` ed è ripetuta in `frontend/package.json`,
`desktop/package.json`, `desktop/src-tauri/Cargo.toml`,
`desktop/src-tauri/tauri.conf.json` e nel backend (`backend/app/main.py`).
Aggiornale insieme, aggiungi la voce in `CHANGELOG.md` e crea il tag `v0.1.0`.

GitHub Releases accetta al massimo **2 GiB per singolo asset** e l'installer
completo è più grande. Va quindi pubblicato in parti, ricomposte dall'utente:

```powershell
# Crea <installer>-parts con .part01, .part02, MANIFEST.txt e join_installer.ps1
python desktop\scripts\split_installer.py "desktop\release\installer\DocuSense Desktop_0.1.0_x64-setup.exe"
```

Procedura:

1. compila la release e verifica `cargo check`/`cargo test`;
2. suddividi l'installer con lo script e controlla `MANIFEST.txt`;
3. crea la release GitHub con le note di `CHANGELOG.md` e allega le parti,
   `MANIFEST.txt` e `join_installer.ps1`;
4. chi scarica esegue `join_installer.ps1`, confronta l'hash SHA-256 con
   `MANIFEST.txt` e solo dopo avvia l'installer.

L'installer completo resta in `desktop\release\` (gitignored) e non va
committato. Poiché non è firmato, SmartScreen può mostrare un avviso.

## Limiti noti

- L'installer non è firmato: SmartScreen può mostrare un avviso.
- Non è previsto aggiornamento automatico: si installa una nuova versione sopra
  la precedente; l'upgrade ferma i servizi e conserva i dati in
  `%LOCALAPPDATA%\DocuSense`.
- Il runtime Ollama è CPU/Vulkan, senza librerie CUDA/ROCm: funziona su PC senza
  GPU NVIDIA o AMD dedicate, con prestazioni proporzionate alla CPU.
- L'installer completo è molto grande (circa 2,2 GB) perché include modelli e
  database. La prima installazione richiede spazio libero sufficiente.
- La build richiede un prompt con ambiente MSVC inizializzato.
- Il frontend desktop è servito dallo stesso origin del backend: non serve
  configurare CORS o un proxy separato.
- Il file `tools\docker-compose.desktop.yml` è mantenuto solo come supporto allo
  sviluppo da sorgente; l'installazione normale non lo usa.
