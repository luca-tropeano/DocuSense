"""Entry point per il backend congelato nella build desktop.

Non avvia alcun servizio aggiuntivo: espone soltanto l'app FastAPI esistente
sul loopback, con la configurazione gia' letta da `app.config`.
"""

import os

import uvicorn

from app.main import app


def main() -> None:
    port = int(os.getenv("PORT", "8765"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
