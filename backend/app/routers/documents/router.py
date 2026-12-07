"""Router condiviso del package ``documents``.

I sottomoduli registrano gli endpoint su questa singola istanza, così i path
restano identici a quelli del vecchio modulo monolitico (incluso ``""``).
"""

from fastapi import APIRouter

router = APIRouter(prefix="/documents", tags=["documenti"])
