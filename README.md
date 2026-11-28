# DocuSense

Applicazione RAG (Retrieval-Augmented Generation) per analizzare documenti **PDF, Word, Excel e testo**, cercarli in modalità semantica o ibrida e ottenere risposte generate **esclusivamente dal contenuto dei documenti caricati**, con citazioni di pagine, paragrafi, fogli e righe.

Oltre alla chat, DocuSense include workspace condivisi, versioning, OCR, analisi Excel, confronto documenti, quiz con verifica, estrazione strutturata con export e uno scanner di sicurezza che blocca l'indicizzazione di documenti con dati sensibili fino alla revisione.

L'interfaccia è pensata anche per studenti delle scuole superiori e dell'università: si caricano dispense, libri e appunti, li si organizza per materia e si chiede al sistema di spiegare, riassumere o generare quiz, sempre con citazioni puntuali al materiale di studio.

## Stack

| Livello | Tecnologia |
| --- | --- |
| Backend | Python 3.11, FastAPI, SQLAlchemy async, Pydantic v2 |
| Database | PostgreSQL 16 o 18 + pgvector (HNSW + indice Full Text); verificato su Neon PostgreSQL 18.7 |
| LLM / Embeddings | Ollama locale (`llama3.2` + `nomic-embed-text`, 768 dimensioni) |
| OCR | PyMuPDF + Tesseract (`ita+eng`) nel container backend |
| Anteprima visiva | PDF/TXT originali, DOCX/XLSX convertiti in PDF con LibreOffice nel container backend |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS |
| Infrastruttura | Docker Compose |

## Funzionalità

### Documenti e ricerca
- Caricamento di `.pdf`, `.docx`, `.xlsx`, `.txt` (max 50 MB) con drag & drop
- Estrazione del testo con metadati di posizione (pagina/paragrafo, foglio/riga, tabella)
- **OCR automatico** delle pagine PDF senza testo selezionabile
- Chunking con overlap, embedding in batch e indicizzazione in pgvector
- **Ricerca semantica** (similarità coseno) e **ricerca ibrida** (vettoriale + PostgreSQL Full Text, pesi 65/35) con punteggi separati
- Filtri per documento, progetto, tag e intervallo di date, con conteggi facet; la ricerca restituisce anche summary/tag del documento
- Chat AI con risposte basate solo sui documenti accessibili, con citazioni cliccabili che aprono un'**anteprima visiva reale** (PDF/TXT originali, DOCX/XLSX convertiti in PDF con LibreOffice) affiancata da una chat limitata al documento
- **Streaming SSE** delle risposte: il testo appare progressivamente mentre il modello genera
- **Riassunto automatico e tag** in italiano generati durante l'indicizzazione (fallback deterministico dal nome file)
- **Riassunto mirato**: al upload puoi indicare un focus (es. “scadenze e penali”); il riassunto viene rigenerato su richiesta con lo stesso focus o con uno nuovo
- **Chat multi-turn**: i follow-up (“E il budget?”) vengono riscritti in domande autonome usando lo storico, con fallback deterministico se il modello non risponde in JSON
- **Reranking LLM** opzionale e **verifica delle citazioni**: ogni fonte mostra il punteggio di supporto lessicale rispetto alla frase citata
- **Feedback** positivo/negativo sulle risposte

### Autenticazione e utenti
- Login con **email/password** (bcrypt + JWT) affiancato da **SSO OAuth/OIDC**
- Provider supportati: **Google**, **GitHub** e **OIDC generico** (Keycloak, Authentik, Microsoft Entra ID, Google Workspace…)
- Autorizzazione tramite **Authorization Code + PKCE**, stato protetto da cookie httpOnly e firma JWT
- Collegamento automatico per email verificata: documenti, progetti e chat dell'utente restano invariati
- Il primo account creato (via registrazione o SSO) diventa amministratore
- Profilo utente con cambio/impostazione password, identità SSO collegate e disconnessione
- Area admin con creazione utenti, ruoli, stato attivo/disattivo e statistiche

### Collaborazione e ciclo di vita
- **Coda job persistente** in PostgreSQL: upload e riassunti mirati sopravvivono al riavvio del backend, con retry automatico, progresso visibile, **annullamento** e ripetizione manuale dei job falliti
- **Indicizzazione idempotente**: un fingerprint deterministico di file + configurazione evita di ricalcolare gli embedding quando il contenuto non è cambiato
- **Ricerche frequenti salvate** e **fork delle chat** da un messaggio specifico, con copia dello storico fino al punto di diramazione
- **Progetti/workspace condivisi**: creazione, membri con ruolo `member`/`admin`, accesso ai documenti del progetto
- **Versioning**:upload con lo stesso nome crea una nuova versione; cronologia e ripristino di una versione precedente
- Ruoli globali `user` / `admin`; il primo utente registrato diventa automaticamente amministratore

### Qualità, audit e permessi
- **ACL per documento**: condivisione diretta con un altro utente con permesso di `lettura` o `scrittura`; la scrittura abilita rinomina ed eliminazione
- **Audit log**: registrazione di accessi, upload/lettura/download/rinomina/eliminazione documenti, modifiche ACL, messaggi chat e azioni admin; gli utenti vedono solo i propri eventi, gli admin tutti
- **Dashboard Qualità RAG**: tasso di citazioni, tasso di "nessuna risposta", supporto medio delle fonti, feedback medio e andamento giornaliero
- **RAG Regression Testing**: dataset di domande con chunk attesi (generabile dai documenti indicizzati), benchmark con configurazione snapshot e confronto tra versioni della pipeline
  - Metriche: **Recall@K**, **MRR**, **NDCG@K**, **Citation Precision**, **Faithfulness**, **Answer Relevancy**, **Abstention Accuracy**
  - I giudici LLM usano un prompt separato dal contenuto documentale (dati non attendibili) e hanno un fallback lessicale deterministico; per valutazioni rigorose il dataset va curato manualmente

### Engineering Edition
- **Prompt injection**: il contesto recuperato è racchiuso in `<documenti_non_attendibili>` e il sistema prompt vieta esplicitamente di seguire istruzioni presenti nei documenti; uno scanner euristico e una suite adversarial sono disponibili nella dashboard *Engineering*
- **Osservabilità**: correlation ID `X-Request-ID` su ogni risposta, log strutturati JSON, contatori di richieste/errori e registro dei 5xx consultabile solo dagli admin
- **Performance**: benchmark della latenza per fase (embedding, ricerca vettoriale, Full Text, rerank, generazione) con ripetizioni configurabili
- **Chat veloce**: hybrid senza rerank LLM, modello di embedding scaricato dopo l'uso e LLM precaricato con `keep_alive`; rewrite LLM solo per follow-up reali e `num_predict` limitato. Su CPU locale la risposta streaming passa da ~128 s a ~7-10 s (primo token), senza modificare la qualità dei benchmark/eval
- **Isolamento**: retrieval, ACL, progetti e chat filtrati per utente; gli admin possono leggere tutti i documenti ma non le chat altrui
- **CI/CD**: GitHub Actions esegue compilazione, unit test, typecheck, lint e build Docker; su `main` o `master` pubblica le immagini su GHCR

### Strumenti AI
- **Confronto documenti** (2-4 file) con tabella degli aspetti e fonti verificabili
- **Quiz e flashcard** generate dai documenti (miste, a scelta multipla, aperte), con risposta, spiegazione, fonte e verifica della risposta utente
- **Estrazione strutturata** secondo un prompt dell'utente, con export **CSV** e **Excel**
- **Analisi Excel**: media, somma, massimo, minimo e conteggio calcolati in modo deterministico dalle celle, con fallback LLM e citazioni del foglio/riga
- **Document Security Analyzer**: rilevamento di chiavi private, token, credenziali, carte di credito, codici fiscali, IBAN, email e telefoni, sempre con valore mascherato

## Installazione locale

Serve solo **Docker** (Docker Desktop su Windows/macOS) e circa 3 GB di spazio per i modelli. Non servono dominio, HTTPS, account cloud o chiavi API: database, backend, frontend e Ollama vengono avviati insieme sul proprio computer. Le porte sono legate a `127.0.0.1`, quindi i servizi non sono raggiungibili dalla rete.

> **Windows:** Docker Desktop richiede WSL2. Se non è già attivo, esegui da PowerShell con privilegi di amministratore:
> `dism /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart`,
> `dism /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart`,
> poi `wsl --install --no-distribution` e riavvia il computer.

```bash
git clone https://github.com/luca-tropeano/DocuSense.git
cd DocuSense
python scripts/setup_local_env.py
docker compose up -d --build
```

`setup_local_env.py` copia `.env.example` in `.env` e genera `JWT_SECRET` e `STORAGE_ENCRYPTION_KEY` casuali, senza stamparli. Se `.env` esiste già non lo tocca: le credenziali e i documenti cifrati restano invariati. Il file `.env` non viene mai committato.

Apri **http://localhost:3000** e registrati: il primo account registrato diventa amministratore.

Servizi disponibili in locale:

- Frontend: http://localhost:3000
- API + Swagger: http://localhost:8000 / http://localhost:8000/docs
- Ollama: http://localhost:11434
- PostgreSQL: localhost:5432

Al primo avvio il backend scarica automaticamente i modelli Ollama in background (`nomic-embed-text` e `llama3.2`, circa 2 GB). Puoi controllare lo stato con:

```bash
docker compose logs -f backend
curl http://localhost:11434/api/tags
```

Se preferisci scaricarli manualmente:

```bash
docker compose exec ollama ollama pull nomic-embed-text
docker compose exec ollama ollama pull llama3.2
```

Registrati dalla UI: il primo account creato riceve il ruolo di amministratore.

### Configurare OAuth/SSO

I pulsanti SSO compaiono in login e registrazione solo per i provider configurati. Per attivarne uno, imposta le variabili in `.env` e ricrea il backend (`docker compose up -d --build backend`); il frontend non deve essere ricostruito perché legge i provider attivi dall'API.

| Provider | Variabili | Redirect URI da registrare presso il provider |
| --- | --- | --- |
| Google | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | `http://localhost:8000/api/auth/oauth/google/callback` |
| GitHub | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | `http://localhost:8000/api/auth/oauth/github/callback` |
| OIDC generico | `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` e `OIDC_ISSUER` (oppure i tre URL espliciti) | `http://localhost:8000/api/auth/oauth/oidc/callback` |

Note importanti:

- `OAUTH_REDIRECT_BASE_URL` deve essere l'URL pubblico del backend (in produzione, dietro HTTPS). Se cambia, aggiorna anche i redirect URI presso i provider.
- `FRONTEND_URL` è la pagina a cui torna l'utente dopo il login (`/auth/callback`).
- L'email restituita dal provider deve essere **verificata** (`email_verified` per OIDC/Google; GitHub usa la prima email verificata). Per provider che non espongono il claim, imposta `OAUTH_REQUIRE_VERIFIED_EMAIL=false` solo se ti fidi del provider.
- Se esiste già un account locale con la stessa email, l'identità SSO viene collegata a quell'account senza creare un duplicato.
- Un account creato via SSO non ha password locale: l'utente può impostarla da **Profilo e accesso** e poi usare anche il login classico.

Lo schema del database viene creato e migrato automaticamente all'avvio del backend: le nuove colonne e le nuove tabelle vengono aggiunte anche a un volume esistente, senza perdere i dati.

## Configurazione

Le variabili principali sono in `.env`:

| Variabile | Default | Descrizione |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+asyncpg://...@db:5432/...` | Connessione async a PostgreSQL |
| `JWT_SECRET` | valore di esempio | **Da cambiare in produzione** |
| `STORAGE_ENCRYPTION_KEY` | vuoto | Chiave AES-256-GCM per gli originali in modalità non anonima: obbligatoria, almeno 16 caratteri casuali |
| `OLLAMA_BASE_URL` | `http://ollama:11434` | Endpoint Ollama |
| `OLLAMA_LLM_MODEL` | `llama3.2` | Modello di generazione |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Modello di embedding |
| `EMBEDDING_DIM` | `768` | Dimensione dei vettori (deve corrispondere al modello) |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1000` / `150` | Parametri di chunking |
| `TOP_K` | `6` | Numero di brani recuperati per risposta |
| `RAG_RERANK` | `true` | Abilita il reranking LLM nei benchmark/eval |
| `RAG_CHAT_MODE` / `RAG_RERANK_CHAT` | `hybrid` / `false` | Chat veloce senza rerank LLM; impostare `rerank` per riattivarlo |
| `OLLAMA_EMBED_KEEP_ALIVE` / `OLLAMA_LLM_KEEP_ALIVE` | `0s` / `10m` | Scarica l'embedding dopo l'uso e mantiene carico solo il LLM |
| `OLLAMA_MAX_TOKENS` / `OLLAMA_AUX_TOKENS` | `256` / `256` | Limite token per risposta e per rewrite/rerank |
| `RAG_VECTOR_WEIGHT` / `RAG_TEXT_WEIGHT` | `0.65` / `0.35` | Pesi della ricerca ibrida (snapshot nei benchmark) |
| `RAG_CHUNKING_VERSION` | `v1` | Etichetta della strategia di chunking nei confronti |
| `JOB_MAX_ATTEMPTS` / `JOB_POLL_SECONDS` | `3` / `1.0` | Tentativi automatici e intervallo del worker job |
| `MAX_UPLOAD_MB` | `50` | Limite file |
| `CORS_ORIGINS` | `http://localhost:3000` | Origini consentite |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | URL API iniettato nel build del frontend (vuoto in produzione con Caddy) |
| `PRIVACY_MODE` | `off` | `anon` attiva la sanificazione fail-closed prima di DB, log e Ollama |
| `PRIVACY_KEEP_ORIGINAL` | `false` | In anon è sempre ignorato: il grezzo resta solo in staging e viene eliminato |
| `PRIVACY_PREVIEW` | `full` | `disabled` blocca file/render/pagine originali; in anon è sempre disabilitato |
| `OAUTH_REDIRECT_BASE_URL` | `http://localhost:8000` | URL pubblico del backend per i callback SSO |
| `FRONTEND_URL` | `http://localhost:3000` | Destinazione finale dopo il login SSO |
| `OAUTH_REQUIRE_VERIFIED_EMAIL` | `true` | Richiedi email verificata dal provider |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | vuoti | Credenziali Google OAuth |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | vuoti | Credenziali GitHub OAuth |
| `OIDC_CLIENT_ID` / `OIDC_CLIENT_SECRET` | vuoti | Credenziali OIDC generico |
| `OIDC_ISSUER` | vuoto | Issuer per la scoperta automatica degli endpoint |
| `OIDC_AUTHORIZATION_URL` / `OIDC_TOKEN_URL` / `OIDC_USERINFO_URL` | vuoti | Alternativa alla scoperta automatica |
| `OIDC_SCOPES` / `OIDC_NAME` | `openid email profile` / `SSO OIDC` | Scope ed etichetta del provider |

> Se cambi modello di embedding, aggiorna `EMBEDDING_DIM` e ricrea il volume `postgres_data`, perché la colonna `vector(N)` è creata con una dimensione fissa.

## Modalità anonima

Con `PRIVACY_MODE=anon` DocuSense **non scrive dati identificabili nel database, nei log né li invia a Ollama**. Il comportamento RAG resta invariato: cambia solo il percorso dei dati.

| Aspetto | Modalità anonima (`PRIVACY_MODE=anon`) | Modalità non anonima (`PRIVACY_MODE` diverso da `anon`) |
| --- | --- | --- |
| Originali | Non conservati: solo staging temporaneo sanificato ed eliminato | Conservati ma cifrati AES-256-GCM con `STORAGE_ENCRYPTION_KEY` |
| Anteprime | Disabilitate lato API | Cifrate anch'esse; rendering su byte decrittati in memoria |
| Dati persistiti | Sanificati prima di DB, log, job e Ollama; fail-closed se la redaction non è affidabile | Originali e metadati accessibili solo agli utenti autorizzati |
| Account | Identificativi opachi `anon-…` | Email e SSO abituali |

- **Database nuovo obbligatorio**: all'avvio il backend blocca se trova utenti o identità SSO con email reale. Non attivare `anon` su un database esistente.
- **NER italiano obbligatorio**: `spacy` e `it_core_news_sm` sono nei requirements. Se il modello non è disponibile, upload, chat, eval e riassunti vengono bloccati con un messaggio chiaro invece di salvare testo non verificato.
- **Sanificazione prima di ogni scrittura**: nome file, focus, chunk, riassunti, tag, domande, risposte, citazioni, feedback, audit, job, errori e casi di eval sono sanificati; ogni risultato viene riverificato prima di essere accettato.
- **Originali**: il file grezzo resta solo in `/app/uploads/staging` per il tempo del job e viene eliminato subito dopo la sanificazione, in caso di errore, annullamento o riavvio. All'avvio vengono rimossi gli orfani, preservando però i grezzi dei job `queued`/`running` ripristinati. Un cleanup periodico rimuove i file più vecchi di `STAGING_CLEANUP_MAX_AGE_SECONDS` (impostare una soglia maggiore della durata massima di un job), preservando comunque i file dei job `queued`/`running`. La copia persistente contiene solo testo sanificato. Anteprime di file/render/pagine sono disabilitate lato API.
- **Account opachi**: email, subject SSO e nominativo sono trasformati in identificativi `anon-…` con HMAC basato su `JWT_SECRET`, che in anon non può essere quello predefinito. Ruotando `JWT_SECRET` gli account anonimi vanno ricreati: l'email mostrata all'utente è quella opaca da usare per il login.
- **Audit e osservabilità**: IP e `X-Request-ID` forniti dal client non vengono memorizzati; i dettagli liberi sono sanificati anche nei valori annidati.
- **Streaming**: in anon il testo del modello viene sanificato come un blocco unico prima di essere inviato al client e salvato, evitando fughe dovute a identificativi spezzati tra frammenti SSE.

Verifica automatica:

```bash
cd backend && python -m unittest discover -s tests -v
```

Il test `test_privacy.py` verifica la rimozione dei pattern noti, la sanificazione condivisa usata da audit/job/chat/eval, i nomi file opachi, la pulizia dello staging e il fail-closed senza NER.

`test_privacy_adversarial.py` copre casi non banali: separatori insoliti e zero-width space, obfuscazioni `(at)`/`(dot)`, date di nascita riconosciute dal contesto, tabelle/intestazioni/piè di pagina DOCX, nomi di foglio e celle XLSX, testo OCR, payload inviati a Ollama e redaction inaffidabile (il documento viene bloccato). `test_staging_recovery.py` copre crash durante upload/OCR, job falliti o annullati, errore di sanificazione, fingerprint stabile dopo riavvio e cleanup periodico.

La modalità anonima elimina gli identificativi rilevabili dai pattern implementati e dal modello NER italiano. Non costituisce una garanzia matematica assoluta contro identificativi non convenzionali non riconosciuti dal modello: per questo ogni output viene riverificato e, se resta un dato rilevabile, l'elaborazione si ferma invece di indicizzare parzialmente.

## Cifratura degli originali (modalità non anonima)

Fuori da `PRIVACY_MODE=anon` gli originali restano necessari per anteprime e rilettura, ma non vengono memorizzati in chiaro:

- `STORAGE_ENCRYPTION_KEY` è obbligatoria: senza una chiave di almeno 16 caratteri il backend non si avvia e gli upload vengono rifiutati. Generarne una con `python -c "import secrets; print(secrets.token_urlsafe(48))"` e conservarla fuori dal volume dei dati.
- Ogni file usa un salt casuale e AES-256-GCM con il nome file come *associated data*: non è possibile scambiare il cifrato di un documento con quello di un altro. I file già presenti in chiaro vengono cifrati all'avvio **in place**, senza cambiare i percorsi salvati nel database.
- I parser (PDF, DOCX, XLSX, TXT) e l'analisi Excel ricevono i byte decrittati in memoria: non viene scritto nessun file plaintext temporaneo. Anche le anteprime PDF/PNG sono salvate cifrate; LibreOffice usa una cartella temporanea eliminata al termine della conversione.
- `test_encrypted_storage.py` verifica roundtrip, salt casuale, manomissione, chiave errata o mancante, binding al nome file, migrazione dei file legacy e identità dei risultati di estrazione rispetto al chiaro. La logica RAG, i prompt e i modelli non cambiano.

## Deploy HTTPS con database remoto (Neon)

`docker-compose.prod.yml` avvia solo Caddy, backend e frontend: il database non è più un container locale e Ollama resta su un host separato (il profilo `local-ollama` serve solo per test).

1. Crea su Neon un progetto **PostgreSQL 16 o 18** con l'estensione `pgvector`. La configurazione di test è stata verificata su PostgreSQL 18.7 con `pgvector` 0.8.7.
2. Verifica che l'utente usato da DocuSense possa eseguire `CREATE EXTENSION IF NOT EXISTS vector` e creare un indice HNSW: `init_db()` lo fa all'avvio. Se il piano non lo consente, crea l'estensione e l'indice con un ruolo amministrativo prima di avviare il backend.
3. Copia l'URL di connessione in `DATABASE_URL`. Neon fornisce `sslmode=require&channel_binding=require`: il backend li converte automaticamente in `ssl=require` per il dialetto asyncpg di SQLAlchemy, quindi puoi incollare l'URL così com'è. Non esporre la porta 5432: usa IP allowlist/accesso privato del provider.
4. Imposta `SITE_ADDRESS` (es. `app.tuodominio.it`) e `ADMIN_EMAIL`. Caddy emette il certificato e manda `/api/*`, `/docs` e `/openapi.json` al backend, tutto il resto al frontend.
5. Lascia `NEXT_PUBLIC_API_URL` **vuoto**: il frontend chiama lo stesso origin, quindi non servono CORS tra domini diversi.
6. Aggiorna i redirect OAuth presso i provider a `https://<SITE_ADDRESS>/api/auth/oauth/<provider>/callback` e imposta `OAUTH_REDIRECT_BASE_URL` e `FRONTEND_URL` con lo stesso URL pubblico: con SSO attivo il backend si rifiuta di partire se usa HTTP su un host pubblico.
7. Avvia con `docker compose -f docker-compose.prod.yml --env-file .env up -d --build`.

### Checkpoint `release-candidate`

Prima di pubblicare il servizio, esegui il gate di preflight sull'ambiente di produzione:

```bash
python scripts/release_preflight.py /percorso/.env.di.produzione
```

Lo script controlla solo forma e coerenza (non stampa segreti): database remoto con TLS, dominio pubblico, API same-origin, chiave di cifratura, Ollama non pubblico, CI abilitata sul branch attivo e remote Git presente. Segnala inoltre le azioni che non possono essere automatizzate senza accesso esterno: rotazione della password Neon se è stata condivisa, conoscenza dell'IP di uscita del backend per l'allowlist, verifica HTTPS end-to-end e publishing GHCR. Il checkpoint è pronto solo quando non restano voci `KO` o `MANUALE`.

Se la password del ruolo Neon è stata condivisa, ruotala con una chiave API temporanea senza incollare segreti in chat:

```bash
export NEON_API_KEY=<chiave_temporanea>
python scripts/rotate_neon_password.py --password-file neon-password.txt
```

Lo script individua organizzazione, progetto, branch e ruolo (`neondb_owner`), attende la fine delle operazioni, non stampa la password e la scrive solo nel file indicato. Se l'account ha più organizzazioni, imposta anche `NEON_ORG_ID`. Aggiorna `DATABASE_URL` con il nuovo valore, poi elimina il file: i file `neon-password*` sono esclusi da Git.

La chiave API è temporanea: **revocala subito** da **Account settings → API keys** dopo la rotazione, soprattutto se è stata incollata in una chat o in un ticket. Se la rotazione riesce ma il polling dell'operazione fallisce, la password corrente si può recuperare con `GET /projects/{project_id}/branches/{branch_id}/roles/{role_name}/reveal_password`, senza avviare una seconda rotazione.

Verifica manuale consigliata su un database Neon di test (converti l'URL `postgresql+asyncpg://` in `postgresql://` per `psql`):

```bash
psql "$NEON_PSQL_URL?sslmode=require" -c "SELECT version();"
psql "$NEON_PSQL_URL?sslmode=require" -c "SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';"
psql "$NEON_PSQL_URL?sslmode=require" -c "SELECT indexname, indexdef FROM pg_indexes WHERE indexname IN ('ix_chunks_embedding_hnsw', 'ix_chunks_content_fts');"
psql "$NEON_PSQL_URL?sslmode=require" -c "SELECT has_schema_privilege(current_user, current_schema(), 'CREATE'), has_table_privilege(current_user, 'public.chunks', 'SELECT, INSERT, UPDATE, DELETE');"
```

`SHOW ssl` e `pg_stat_ssl` non sono attendibili come verifica della singola connessione Neon: il TLS termina al proxy del provider. La verifica corretta è lato client: `sslmode=require` deve riuscire e `sslmode=disable` deve essere rifiutato; in alternativa usare `sslmode=verify-full` con i CA di sistema.

```bash
curl -fsS https://<SITE_ADDRESS>/api/health
docker compose -f docker-compose.prod.yml logs -f backend
```

Prima di considerare conclusa la migrazione, esegui una **prova di restore** del backup Neon in un database di test e verificare che `init_db()`, una ricerca e una chat funzionino lì. Il backup configurato ma mai ripristinato non è una verifica.

Verifica eseguita il 2026-11-28 su un progetto Neon di test in `eu-central-1`: connessione TLS lato client OK, `pgvector` 0.8.7 presente, indici HNSW e FTS corretti, ruolo applicativo con `CREATEDB` e permessi di scrittura. Restore drill completato con `pg_dump`/`psql` 18 su un secondo database: marker di prova, estensione, indici e 19 tabelle ripristinati; `init_db()` ripetuto sul database ripristinato non ha prodotto modifiche. Restano da verificare in fase di deploy reale la ricerca/chat end-to-end e l'IP allowlist.

## Architettura

```
frontend (Next.js)  ──HTTP/JWT──>  backend (FastAPI)
                                       │
                     ┌─────────────────┼──────────────────┬──────────────┐
                     ▼                 ▼                  ▼              ▼
              PostgreSQL+pgvector   Ollama LLM      file uploads   Tesseract OCR
              (chunk + vettori)     (embed/chat)    (/app/uploads)  (PDF scansionati)
```

### Flusso di indicizzazione

1. Upload del file → riga `documents` con stato `pending`; se esiste già un documento con lo stesso nome nello stesso progetto, viene creata una nuova versione
2. Viene creato un **job** nella tabella `jobs`; il worker in-process lo esegue e aggiorna progresso/messaggio (`processing`)
3. Estrazione dei segmenti una sola volta, con metadati di posizione:
   - **PDF**: `pypdf` per il testo selezionabile; le pagine con meno di 40 caratteri vengono renderizzate con PyMuPDF e lette con Tesseract (`ita+eng`)
   - **DOCX**: `python-docx`, paragrafi e tabelle
   - **XLSX**: `openpyxl`, righe con nomi colonna dall'intestazione
   - **TXT**: decodifica UTF-8/latin-1 con paragrafi separati da righe vuote
4. **Security scan** sui segmenti estratti: i valori rilevati vengono salvati mascherati in `security_findings`
   - Se ci sono rilevamenti `high`, il documento passa a `needs_review` e **non viene indicizzato**
   - Dopo la conferma dell'utente (`POST /documents/{id}/security/acknowledge`) l'indicizzazione prosegue senza ripetere lo scan
5. Chunking con overlap e costruzione della stringa `location` (es. `Pagina 3 · Paragrafo 2`)
6. Embedding in batch con prefissi `search_document:` / `search_query:` (nomic-embed-text)
7. Salvataggio dei chunk in `chunks` con vettore `vector(768)` → stato `ready`

### Flusso RAG

1. Domanda utente → se ci sono messaggi precedenti, viene riscritta in forma autonoma → embedding con prefisso `search_query:`
2. Filtro SQL sui documenti `ready` e correnti accessibili all'utente (proprietario, progetto, ACL o admin)
3. Recupero vettoriale (`1 - cosine_distance`) e, in modalità ibrida, recupero Full Text con `ts_rank_cd`
4. Punteggio combinato `RAG_VECTOR_WEIGHT × vettoriale + RAG_TEXT_WEIGHT × testo` (default `0.65`/`0.35`, normalizzato); se `RAG_RERANK=true` (o modalità `rerank`), un secondo passaggio LLM riordina i candidati con punteggio 50/50
5. Costruzione del contesto numerato `[1] ... [n]` e generazione con `llama3.2`, anche in streaming SSE, con regole rigorose di citazione
6. Estrazione dei marcatori `[n]` dalla risposta → citazioni strutturate con `support_score` calcolato sui termini della frase citata presenti nel brano; se il modello non cita alcun brano, la risposta viene sostituita da `Non trovo la risposta nei documenti caricati.`
7. Registrazione della valutazione (risposta, citazioni, supporto, feedback) per le metriche della dashboard

## API (base `/api`)

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| POST | `/auth/register` | Registrazione |
| POST | `/auth/login` | Login → JWT |
| GET | `/auth/me` | Utente corrente |
| GET | `/auth/oauth/providers` | Provider SSO disponibili |
| GET | `/auth/oauth/{provider}/start` | Avvia il flusso SSO (redirect al provider) |
| GET | `/auth/oauth/{provider}/callback` | Callback del provider (redirect al frontend con token) |
| POST | `/auth/password` | Imposta/cambia la password locale |
| GET | `/auth/identities` | Identità SSO collegate |
| DELETE | `/auth/identities/{provider}` | Rimuove un'identità SSO |
| POST | `/projects` | Crea progetto |
| GET | `/projects` | Elenco progetti accessibili |
| GET | `/projects/{id}` | Dettaglio progetto |
| GET | `/projects/{id}/members` | Membri del progetto |
| POST | `/projects/{id}/members` | Aggiungi membro via email |
| DELETE | `/projects/{id}/members/{user_id}` | Rimuovi membro |
| DELETE | `/projects/{id}` | Elimina progetto |
| POST | `/documents/upload` | Upload documento (multipart `file`, opzionali `project_id` e `focus`) |
| GET | `/documents` | Elenco documenti accessibili |
| GET | `/documents/{id}` | Dettaglio documento |
| GET | `/documents/{id}/versions` | Cronologia versioni |
| POST | `/documents/{id}/restore` | Ripristina una versione |
| GET | `/documents/{id}/security` | Rilevamenti del documento |
| POST | `/documents/{id}/security/acknowledge` | Conferma revisione e avvia indicizzazione |
| GET | `/documents/{id}/file` | File originale (per le citazioni) |
| GET | `/documents/{id}/render` | Documento originale inline (PDF/TXT; DOCX/XLSX convertiti). Per gli iframe accetta anche `?token=<JWT>` |
| GET | `/documents/{id}/pages/{page}` | Singola pagina renderizzata come PNG per l'anteprima visiva (indipendente dal plugin PDF del browser) |
| GET | `/documents/{id}/preview` | Metadati, riassunto e brani indicizzati del documento |
| POST | `/documents/{id}/summary/regenerate` | Rigenera il riassunto mirato (`focus`) |
| GET | `/documents/{id}/jobs` | Job del documento |
| GET | `/jobs/{id}` | Stato e progresso di un job |
| POST | `/jobs/{id}/retry` | Ripete un job fallito |
| PATCH | `/documents/{id}` | Rinomina documento |
| DELETE | `/documents/{id}` | Eliminazione |
| POST | `/search` | Ricerca (`mode`: `vector`, `hybrid` o `rerank`; filtri `project_id`, `tags`, date) |
| GET | `/search/facets` | Conteggi per tag, progetto e tipo file |
| POST | `/chat/sessions` | Nuova chat |
| GET | `/chat/sessions` | Elenco chat |
| DELETE | `/chat/sessions/{id}` | Elimina chat |
| GET | `/chat/sessions/{id}/messages` | Messaggi (include il tuo feedback) |
| POST | `/chat/sessions/{id}/messages` | Invia messaggio → risposta RAG |
| POST | `/chat/sessions/{id}/messages/stream` | Invia messaggio → risposta RAG in streaming SSE (`delta`, `done`, `error`) |
| POST | `/chat/messages/{id}/feedback` | Feedback `rating: -1 \| 1` |
| GET | `/documents/{id}/acl` | Permessi diretti del documento |
| POST | `/documents/{id}/acl` | Concedi permesso (`email`, `permission`: `read` \| `write`) |
| DELETE | `/documents/{id}/acl/{user_id}` | Revoca permesso |
| GET | `/audit/events` | Eventi di audit (filtrabili per azione/tipo) |
| GET | `/audit/document/{id}` | Eventi relativi a un documento |
| GET | `/eval/metrics` | Metriche aggregate di qualità RAG |
| GET | `/eval/events` | Ultime risposte valutate |
| DELETE | `/eval/events/{id}` | Elimina una valutazione |
| GET | `/eval/cases` | Casi di test del dataset (filtrabili per `group_name`) |
| POST | `/eval/cases` | Crea un caso manuale (domanda, risposta attesa, chunk attesi) |
| DELETE | `/eval/cases/{id}` | Elimina un caso |
| POST | `/eval/cases/generate` | Genera un dataset sintetico da un documento indicizzato (job) |
| POST | `/eval/runs` | Avvia un benchmark con configurazione etichettata (job) |
| GET | `/eval/runs` | Elenco dei benchmark con metriche e snapshot |
| GET | `/eval/runs/{id}` | Dettaglio di un benchmark (risultati per caso) |
| GET | `/eval/runs/compare?baseline=&candidate=` | Delta delle metriche tra due configurazioni |
| POST | `/performance/benchmark` | Latenza media delle fasi RAG |
| POST | `/security/injection/scan` | Rileva pattern di prompt injection in un testo |
| POST | `/security/injection/suite` | Suite adversarial sulla pipeline RAG |
| GET/POST/DELETE | `/search/saved` | Ricerche frequenti salvate |
| POST | `/chat/sessions/{id}/branch` | Dirama una chat da un messaggio |
| POST | `/jobs/{id}/cancel` | Annulla un job in coda o in esecuzione |
| GET | `/observability/metrics` | Contatori e uptime (admin) |
| GET | `/observability/errors` | Ultimi errori 5xx (admin) |
| POST | `/intelligence/compare` | Confronto tra documenti |
| POST | `/intelligence/quiz` | Genera quiz/flashcard |
| POST | `/intelligence/quiz/check` | Verifica risposta |
| POST | `/intelligence/extract` | Estrazione strutturata + CSV |
| POST | `/intelligence/excel` | Analisi foglio Excel |
| GET | `/security/findings` | Rilevamenti di sicurezza accessibili |
| GET | `/admin/users` | Utenti con provider SSO (admin) |
| POST | `/admin/users` | Crea un utente locale (admin) |
| PATCH | `/admin/users/{id}` | Cambia ruolo/stato/nome (admin) |
| DELETE | `/admin/users/{id}` | Elimina utente (admin) |
| GET | `/admin/stats` | Statistiche (admin) |
| GET | `/health` | Stato API e Ollama |

Documentazione interattiva: http://localhost:8000/docs

## Sviluppo locale (senza Docker)

> Per lo sviluppo locale usa **Python 3.11 o 3.12**: alcune dipendenze compilate (asyncpg, pydantic-core) non hanno ancora wheel per Python 3.14.

```bash
# 1. PostgreSQL con estensione pgvector + Ollama in esecuzione
cd backend
python -m venv .venv && . .venv/Scripts/activate   # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 2. Frontend
cd ../frontend
npm install
npm run dev
```

Impostare `DATABASE_URL` e `OLLAMA_BASE_URL` per l'ambiente locale (es. `http://localhost:11434`).
Per l'OCR locale installa Tesseract con i pacchetti lingua italiana e inglese (`tesseract-ocr`, `tesseract-ocr-ita`, `tesseract-ocr-eng` su Debian/Ubuntu).

Test automatici locali:

```bash
cd backend && python -m unittest discover -s tests -v
cd ../frontend && npx tsc --noEmit && npm run lint && npm run build
```

Il workflow `.github/workflows/ci.yml` replica questi controlli in GitHub Actions e, sui branch `main` e `master`, pubblica le immagini `ghcr.io/<owner>/<repo-minuscolo>/backend` e `/frontend` con tag `latest` e SHA del commit (per questo repository: `ghcr.io/luca-tropeano/docusense/backend` e `/frontend`).

Per creare un documento di demo senza dati personali:

```bash
python scripts/generate_synthetic_demo.py
# carica manuale_sintetico_demo.txt dalla UI, poi genera 50 casi in "Qualità RAG"
```

## Note e limitazioni

- La coda job è persistita in PostgreSQL ma eseguita da un worker nel processo API: per carichi di produzione o più repliche è preferibile una coda esterna (Celery/RQ)
- L'OCR dipende dalla qualità della scansione; i PDF con testo selezionabile non vengono mai rielaborati con OCR
- Confronto, quiz, estrazione e verifica sono generati dal modello: riportano sempre le fonti, ma vanno valutati criticamente
- Le chat sono private al proprietario; gli admin vedono tutti i documenti ma non le chat altrui
- I ruoli dei progetti controllano l'accesso ai documenti condivisi; la gestione degli utenti globali resta riservata agli admin

## Comandi utili

```bash
docker compose ps
docker compose logs -f backend frontend ollama
docker compose restart backend
docker compose down          # mantieni i dati
docker compose down -v       # elimina anche i volumi
```
