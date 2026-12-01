"""Fehler, die das Programm abfängt und überbrückt, trotzdem sichtbar machen (Protokoll → Fehlerbericht) – aber nur einmal pro Sitzung und Ursache,
damit die 5-Minuten-Aktualisierung das Protokoll nicht überflutet."""
import logging

_SEEN: set = set()


def warn_once(logger: logging.Logger, key: str, msg: str, *args) -> None:
    if key in _SEEN:
        return
    _SEEN.add(key)
    logger.info(msg, *args)


def reset() -> None:                       # für Tests
    _SEEN.clear()
