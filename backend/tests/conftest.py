"""Configurazione condivisa dei test.

Rende importabile il package ``app`` anche quando pytest viene lanciato dalla
root del repository, senza bisogno di attivare un virtualenv dentro ``backend``.
"""

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
