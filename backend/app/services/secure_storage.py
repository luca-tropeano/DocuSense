"""Cifratura at-rest degli originali nelle modalità non anonime.

Il formato è ``MAGIC | salt(16) | nonce(12) | AES-GCM(ciphertext+tag)``.
Il magic contiene byte NUL: un file di testo non può iniziarlo per caso e
quindi non può essere scambiato per un cifrato.
La chiave deriva da ``STORAGE_ENCRYPTION_KEY`` tramite scrypt con salt casuale
per ogni file: due file con lo stesso contenuto non sono distinguibili e la
rotazione del salt non richiede la configurazione di ulteriori parametri.

Nessun parser riceve un file plaintext su disco: i byte vengono decrittati in
memoria e passati direttamente a pypdf/PyMuPDF/python-docx/openpyxl.
"""

import os
import secrets
import shutil
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from app.config import settings

MAGIC = b"\x00DCS1\x01\x00"
_SALT_LEN = 16
_NONCE_LEN = 12
_KEY_LEN = 32
_HEADER_LEN = len(MAGIC) + _SALT_LEN + _NONCE_LEN
_MIN_KEY_CHARS = 16
_PLACEHOLDER_KEYS = {
    "cambia-questa-chiave-di-cifratura-lunga-e-casuale",
    "cambia-questa-chiave-in-produzione",
}


class StorageEncryptionError(RuntimeError):
    """Chiave mancante, file non cifrato o authenticate tag non valido."""


def _passphrase() -> bytes:
    value = settings.storage_encryption_key.strip()
    if len(value) < _MIN_KEY_CHARS:
        raise StorageEncryptionError(
            "STORAGE_ENCRYPTION_KEY deve contenere almeno 16 caratteri casuali"
        )
    if value in _PLACEHOLDER_KEYS:
        raise StorageEncryptionError(
            "STORAGE_ENCRYPTION_KEY è ancora il valore predefinito: "
            "generane uno casuale con scripts/setup_local_env.py"
        )
    return value.encode("utf-8")


def _derive_key(passphrase: bytes, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=_KEY_LEN, n=2**14, r=8, p=1).derive(passphrase)


def validate_storage_key() -> None:
    """Fail-closed all'avvio: in non anon senza chiave non si accettano upload."""
    if settings.storage_encryption_required:
        _passphrase()


def is_encrypted(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            return handle.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def encrypt_bytes(data: bytes, aad: bytes | None = None) -> bytes:
    salt = os.urandom(_SALT_LEN)
    nonce = os.urandom(_NONCE_LEN)
    key = _derive_key(_passphrase(), salt)
    return MAGIC + salt + nonce + AESGCM(key).encrypt(nonce, data, aad)


def decrypt_bytes(data: bytes, aad: bytes | None = None) -> bytes:
    if not data.startswith(MAGIC) or len(data) < _HEADER_LEN:
        raise StorageEncryptionError("Il file non è cifrato con il formato DocuSense")
    offset = len(MAGIC)
    salt = data[offset : offset + _SALT_LEN]
    nonce = data[offset + _SALT_LEN : offset + _SALT_LEN + _NONCE_LEN]
    key = _derive_key(_passphrase(), salt)
    try:
        return AESGCM(key).decrypt(nonce, data[_HEADER_LEN:], aad)
    except InvalidTag as exc:
        raise StorageEncryptionError("Impossibile decrittare il documento") from exc


def write_encrypted(path: Path, data: bytes) -> None:
    """Scrive in modo atomico; non sovrascrive un file già cifrato."""
    if is_encrypted(path):
        raise StorageEncryptionError("Il file è già cifrato")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        # Il nome file è AAD: non si può copiare il cifrato di un documento
        # sotto l'identificativo di un altro.
        temporary.write_bytes(encrypt_bytes(data, path.name.encode("utf-8")))
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_decrypted(path: Path) -> bytes:
    """Legge un originale, cifrato o legacy in chiaro, restituendo i byte reali."""
    raw = path.read_bytes()
    if not raw.startswith(MAGIC):
        return raw
    return decrypt_bytes(raw, path.name.encode("utf-8"))


def read_source(source: Path | bytes) -> bytes:
    """Accetta un path (cifrato o legacy) oppure byte già in memoria."""
    if isinstance(source, bytes):
        return source
    return read_decrypted(source)


def migrate_legacy_originals() -> int:
    """Cifra i vecchi originali in chiaro e rimuove le anteprime legacy.

    I percorsi memorizzati nel database restano invariati: la cifratura avviene
    sostituendo il contenuto dello stesso file. Le anteprime vengono rigenerate
    dal nuovo codice e salvate cifrate.
    """
    validate_storage_key()
    root = Path(settings.upload_dir)
    if not root.is_dir():
        return 0
    migrated = 0
    for path in root.iterdir():
        if not path.is_file() or path.name.startswith("."):
            continue
        if is_encrypted(path):
            continue
        write_encrypted(path, path.read_bytes())
        migrated += 1
    preview = root / "preview"
    if preview.is_dir():
        shutil.rmtree(preview, ignore_errors=True)
    return migrated


def new_encryption_key() -> str:
    """Chiave casuale consigliata per STORAGE_ENCRYPTION_KEY."""
    return secrets.token_urlsafe(48)
