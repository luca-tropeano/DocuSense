# Sicurezza

DocuSense tratta documenti potenzialmente sensibili: segnalazioni di sicurezza
sono benvenute e vengono prese sul serio.

## Versioni supportate

| Versione | Supportata |
| --- | --- |
| `0.1.x` | Sì |

Le versioni precedenti non ricevono correzioni di sicurezza. Il progetto è in
fase iniziale: finché non esiste una release `1.0`, le correzioni vengono
applicate all'ultima versione pubblicata.

## Segnalare una vulnerabilità

**Non aprire una issue pubblica** per una vulnerabilità.

Usa il canale privato di GitHub:

1. apri <https://github.com/luca-tropeano/DocuSense/security/advisories/new>;
2. descrivi il problema, l'impatto e i passi per riprodurlo;
3. allega solo dati sintetici: **non includere documenti reali, credenziali,
   chiavi `.env`, database o backup**.

Se non riesci a usare il canale privato, apri una issue senza dettagli tecnici
chiedendo un contatto privato.

## Cosa aspettarsi

- Conferma di ricezione appena possibile.
- Valutazione dell'impatto e proposta di correzione.
- Coordinamento della divulgazione: chiediamo di non pubblicare i dettagli prima
  che sia disponibile una correzione o una mitigazione.

## Ambito

Rientrano nelle segnalazioni, tra gli altri:

- bypass della modalità anonima (`PRIVACY_MODE=anon`) o fuga di dati non
  sanificati verso database, log, job o Ollama;
- accesso non autorizzato a documenti, anteprime, versioni o ACL;
- problemi di cifratura degli originali (`AES-256-GCM`) o gestione delle chiavi;
- autenticazione, sessioni, OAuth/SSO e gestione dei ruoli;
- path traversal, upload arbitrari, esecuzione di codice o injection;
- esposizione di servizi su interfacce diverse da `127.0.0.1` nella
  configurazione desktop.

## Igiene per chi distribuisce

- Non committare né condividere `.env`, `desktop/.env`, backup o database.
- Generare chiavi casuali per ogni installazione: non riusare quelle di esempio.
- Verificare l'hash SHA-256 dell'installer pubblicato.
- Tenere presente che l'installer non è firmato: SmartScreen può mostrare un
  avviso. La firma del codice è un requisito per una distribuzione pubblica su
  larga scala.
