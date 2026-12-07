"""Router dei documenti, scomposto per area funzionale.

L'``APIRouter`` pubblico resta ``app.routers.documents.router``: ogni modulo
interno registra i propri endpoint sulla stessa istanza, senza cambiare i path
esposti.
"""

from app.routers.documents.router import router

# L'import dei moduli registra gli endpoint sul router condiviso.
from app.routers.documents import (  # noqa: E402,F401
    acl,
    library,
    preview,
    security,
    upload,
    versions,
)

__all__ = ["router"]
