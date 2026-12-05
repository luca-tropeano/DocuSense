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
- apre la dashboard nella WebView solo quando `/api/health` risponde;
- al primo avvio di un'installazione nuova genera chiavi locali casuali in
  `%LOCALAPPDATA%\DocuSense\.env`, senza includerle nel pacchetto.

La build produce sia una cartella portable sia un installer Windows NSIS
(`desktop\release\installer\...-setup.exe`). L'installer non contiene `.env`,
database, modelli o dati utente.

PostgreSQL e Ollama **non sono inclusi nell'eseguibile**: devono essere già
disponibili in locale. Il modo più semplice è Docker Desktop con
`docker compose up -d db ollama`, mantenendo l'interfaccia desktop come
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

Avvia i servizi di supporto e compila il launcher senza installer:

```powershell
$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
$vc = 'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat'
cmd /c "`"$vc`" && npm run tauri -- build --no-bundle"
```

Esegui `desktop\src-tauri\target\release\docusense-desktop.exe`.
Per l'installer completo usa `python desktop\scripts\build_release.py`, come
descritto più avanti.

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

## Installazione da installer

Requisiti: Windows 10/11, WebView2 Runtime, Docker Desktop (o PostgreSQL e
Ollama già disponibili su `127.0.0.1`).

1. Esegui `DocuSense Desktop_...-setup.exe`.
2. Avvia i servizi di supporto, se non hai già PostgreSQL e Ollama locali.
   Nella cartella `tools` dell'installazione c'è
   `docker-compose.desktop.yml`:

   ```powershell
   # Dalla cartella tools dell'installazione
   docker compose -f docker-compose.desktop.yml up -d
   docker compose -f docker-compose.desktop.yml exec ollama ollama pull llama3.2:latest
   docker compose -f docker-compose.desktop.yml exec ollama ollama pull nomic-embed-text:latest
   ```

3. Avvia DocuSense. Al primo avvio l'app crea
   `%LOCALAPPDATA%\DocuSense\.env` con chiavi casuali e mostra la
   configurazione guidata del proprietario.

L'installer non è firmato: Windows SmartScreen può chiedere una conferma
esplicita. La firma del codice richiede un certificato di firma non incluso
nel repository.

## Build distribuibile

Dal prompt **x64 Native Tools for VS 2022**, nella radice del repository:

```powershell
python desktop\scripts\build_release.py
```

Lo script:

1. esporta il frontend in `frontend\out-desktop`;
2. congela il backend con PyInstaller;
3. prepara backend, frontend e strumenti come risorse Tauri;
4. compila l'eseguibile e genera l'installer NSIS;
5. copia la versione portable e l'installer in `desktop\release\`.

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
  tools/
    backup_data.ps1
    restore_data.ps1
    remove_data.ps1
    docker-compose.desktop.yml
  installer/
    DocuSense Desktop_0.1.0_x64-setup.exe
```

Il pacchetto non include `.env`, database, modelli Ollama o dati utente. Ogni
installazione genera chiavi proprie al primo avvio. Per una versione portable
personalizzata puoi comunque creare un `.env` accanto all'eseguibile: in quel
caso viene usato al posto della configurazione in `%LOCALAPPDATA%`.

## Backup, ripristino e rimozione dati

Gli script sono in `desktop\release\tools\` (o `desktop\scripts\` nel
repository). Richiedono Docker e il container `documentsense-db` attivo.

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

Il backup contiene `config.env` con le chiavi di cifratura: senza quel file gli
originali cifrati non sono ripristinabili. Conservalo in un luogo protetto.
Per disinstallare il programma usa **Impostazioni > App**; l'installer rimuove
i file dell'app, mentre gli script sopra gestiscono i dati.

## Limiti noti

- Il bundle non contiene PostgreSQL, pgvector, Ollama né i modelli: vanno
  installati/avviati separatamente sul PC. Il file
  `tools\docker-compose.desktop.yml` serve solo a semplificare l'avvio.
- L'installer non è firmato: SmartScreen può mostrare un avviso.
- Non è previsto aggiornamento automatico: si installa una nuova versione sopra
  la precedente e i dati restano invariati.
- La build richiede un prompt con ambiente MSVC inizializzato.
- Il frontend desktop è servito dallo stesso origin del backend: non serve
  configurare CORS o un proxy separato.
