"""Autoriza el Google Sheets con la cuenta de Google del usuario (OAuth).

Se ejecuta UNA VEZ, en la máquina del usuario:

    GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... \
        .venv/bin/python tools/autorizar_sheets.py

También se puede descargar el ``client_secret.json`` de Google Cloud y pasar
``GOOGLE_CLIENT_SECRET_FILE=ruta/al/archivo.json``.

El token queda en ~/.config/bit-house/google_token.json (o GOOGLE_TOKEN_PATH).
Ese archivo es una credencial: NO commitearlo.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

AMBITO = ["https://www.googleapis.com/auth/spreadsheets.readonly"]


def ruta_token() -> Path:
    ruta = os.environ.get(
        "GOOGLE_TOKEN_PATH",
        Path.home() / ".config" / "bit-house" / "google_token.json",
    )
    return Path(ruta).expanduser()


def configuracion_cliente() -> dict:
    cliente_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    secreto = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    if cliente_id and secreto:
        return {
            "installed": {
                "client_id": cliente_id,
                "client_secret": secreto,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost"],
            }
        }
    archivo = Path(os.environ.get("GOOGLE_CLIENT_SECRET_FILE", "client_secret.json")).expanduser()
    if archivo.exists():
        return json.loads(archivo.read_text(encoding="utf-8"))
    raise SystemExit(
        "Faltan credenciales OAuth: configurá GOOGLE_CLIENT_ID y GOOGLE_CLIENT_SECRET, "
        "o descargá client_secret.json de Google Cloud Console."
    )


def main() -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow

    flujo = InstalledAppFlow.from_client_config(configuracion_cliente(), AMBITO)
    try:
        credenciales = flujo.run_local_server(port=0, open_browser=True)
    except Exception as error:
        print(f"No se pudo abrir el navegador ({error}). Usando modo consola.", file=sys.stderr)
        credenciales = flujo.run_console()

    destino = ruta_token()
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(credenciales.to_json(), encoding="utf-8")
    os.chmod(destino, 0o600)
    print(f"Listo. Token guardado en {destino}")
    print("El scraper ya puede leer el Sheets con tu cuenta de Google.")


if __name__ == "__main__":
    main()
