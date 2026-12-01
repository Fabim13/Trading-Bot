"""„Beim Windows-Start öffnen“: trägt das Programm im Autostart-Schlüssel des aktuellen Benutzers ein (keine Administratorrechte).
Nur bei der installierten/portablen .exe unter Windows; sonst passiert nichts. Das Programm startet minimiert."""
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "KryptoAssistent"


def _winreg():
    if sys.platform != "win32":
        return None
    try:
        import winreg
        return winreg
    except ImportError:
        return None


def command() -> str | None:
    """Befehl für den Autostart – nur für die gebaute .exe (nicht für Entwickler-Läufe)."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimiert'
    return None


def is_enabled(reg=None) -> bool:
    reg = reg or _winreg()
    if not reg:
        return False
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_READ) as k:
            reg.QueryValueEx(k, NAME)
            return True
    except OSError:
        return False


def apply(enabled: bool, reg=None, cmd: str | None = None) -> bool:
    """Schaltet den Autostart ein/aus. True = Zustand wie gewünscht (oder nicht anwendbar → False)."""
    reg = reg or _winreg()
    cmd = cmd or command()
    if not reg or (enabled and not cmd):
        return False
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as k:
            if enabled:
                reg.SetValueEx(k, NAME, 0, reg.REG_SZ, cmd)
            else:
                try:
                    reg.DeleteValue(k, NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
