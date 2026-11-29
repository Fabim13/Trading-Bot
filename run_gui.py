"""Startpunkt der Windows-App (wird mit PyInstaller zur KryptoAssistent.exe)."""
import sys

from krypto_ui.main import run

if __name__ == "__main__":
    sys.exit(run())
