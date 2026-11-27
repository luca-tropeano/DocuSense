"""Genera un documento TXT sintetico per demo e dataset di valutazione.

Nessun dato personale, credenziale o informazione riservata: il file contiene
solo moduli inventati con fatti verificabili, adatti a generare domande RAG.

Uso:
    python scripts/generate_synthetic_demo.py [percorso_output]
"""

import sys
from pathlib import Path

TOPICS = (
    "indicizzazione", "ricerca semantica", "ricerca ibrida", "reranking", "citazioni",
    "astensione", "riassunti", "tag automatici", "ACL", "audit", "versioning",
    "progetti", "OCR", "anteprima PDF", "streaming", "job queue", "retry job",
    "sicurezza documenti", "prompt injection", "embedding", "chunking", "full text",
    "facet", "filtri data", "feedback", "qualità RAG", "regression testing",
    "dataset sintetico", "giudice LLM", "fallback lessicale", "admin", "SSO",
    "Google", "GitHub", "OIDC", "PKCE", "JWT", "bcrypt", "CORS", "healthcheck",
    "export CSV", "export Excel", "quiz", "flashcard", "confronto documenti",
    "estrazione strutturata", "analisi Excel", "riassunto mirato", "multi-turn",
    "query rewrite", "support score", "documenti PDF", "documenti DOCX",
    "documenti XLSX", "documenti TXT", "gestione utenti", "ruoli", "member",
    "owner", "firma", "correlazione errori", "osservabilità", "benchmark",
    "latenza", "saved search", "fork chat", "cancellazione job", "idempotenza",
    "fingerprint", "sanitizzazione", "prompt di sistema", "dati non attendibili",
    "multilingua", "italiano", "performance", "indice HNSW", "normalizzazione",
    "pesi ibridi", "top K", "timeout", "parsing JSON", "mascheramento",
    "revisione sicurezza", "upload", "download", "rinomina", "ripristino",
    "permesso lettura", "permesso scrittura", "audit log", "reportistica",
    "dashboard", "health", "deploy",
)


def build_text() -> str:
    lines = [
        "MANUALE OPERATIVO SYNTHETIC DEMO — DocuSense Engineering Edition",
        "Documento interamente sintetico creato per il dataset di valutazione. "
        "Non contiene dati personali, credenziali o informazioni riservate.",
        "",
    ]
    for index, topic in enumerate(TOPICS, start=1):
        code = f"MOD-{index:03d}"
        owner = f"team-{index % 7 + 1}"
        threshold = 0.50 + (index % 5) * 0.05
        lines.extend(
            [
                f"SEZIONE {index:03d} — {topic}",
                f"Il modulo {code} gestisce la funzione «{topic}» all'interno del flusso "
                f"operativo. La responsabilità primaria è assegnata a {owner}; il "
                f"coordinatore del ciclo di qualità revisiona l'esito. La soglia "
                f"operativa prevista è {threshold:.2f} e viene applicata durante ogni "
                f"esecuzione del modulo {code}.",
                f"Il comportamento atteso del modulo {code} è descritto nella sezione "
                f"{index:03d}: il sistema acquisisce il contesto, applica la regola "
                f"associata a «{topic}» e produce un esito verificabile. Se la "
                f"condizione non è soddisfatta, il modulo {code} segnala uno "
                f"scostamento e richiede la revisione da parte di {owner}.",
                f"Il codice di riferimento è {code}; la parola chiave di ricerca è "
                f"'{topic}'. Il team {owner} conserva la documentazione di supporto e "
                f"aggiorna la soglia {threshold:.2f} soltanto dopo una verifica "
                f"documentata. Ogni modifica viene annotata nel registro con data, "
                f"autore e motivo.",
                "",
            ]
        )
    return "\n".join(lines)


def main() -> None:
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("manuale_sintetico_demo.txt")
    destination.write_text(build_text(), encoding="utf-8")
    print(f"Creato {destination} ({destination.stat().st_size} byte)")


if __name__ == "__main__":
    main()
