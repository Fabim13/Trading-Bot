"""Schutz für das API-Secret. Windows: DPAPI (nur dein Windows-Benutzer auf diesem PC kann es entschlüsseln).
Andere Systeme: Base64 mit eingeschränkten Dateirechten (kein echter Schutz – nur für Entwicklung/Tests)."""
import base64
import sys


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import POINTER, Structure, byref, c_char, c_void_p, cast, create_string_buffer, windll
    from ctypes.wintypes import DWORD

    class BLOB(Structure):
        _fields_ = [("cbData", DWORD), ("pbData", POINTER(c_char))]

    buf = create_string_buffer(data, len(data))
    src, dst = BLOB(len(data), cast(buf, POINTER(c_char))), BLOB()
    fn = windll.crypt32.CryptProtectData if encrypt else windll.crypt32.CryptUnprotectData
    if not fn(byref(src), None, None, None, None, 0, byref(dst)):
        raise OSError("DPAPI fehlgeschlagen")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        windll.kernel32.LocalFree(cast(dst.pbData, c_void_p))


def protect(text: str) -> str:
    if not text:
        return ""
    raw = text.encode("utf-8")
    if sys.platform == "win32":
        try:
            return "dpapi:" + base64.b64encode(_dpapi(raw, True)).decode()
        except Exception as e:
            from .logutil import warn_once
            import logging
            warn_once(logging.getLogger("secure"), "dpapi", "WARNUNG: Windows-Verschlüsselung (DPAPI) nicht möglich (%s) – das Secret wird nur einfach kodiert gespeichert.", str(e)[:80])
    return "plain:" + base64.b64encode(raw).decode()


def unprotect(blob: str) -> str:
    if not blob:
        return ""
    kind, _, b64 = blob.partition(":")
    raw = base64.b64decode(b64)
    if kind == "dpapi":
        return _dpapi(raw, False).decode("utf-8")
    return raw.decode("utf-8")
