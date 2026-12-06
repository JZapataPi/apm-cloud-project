"""Servidor de desarrollo sin Docker: backend y frontend en el mismo puerto.

En la nube cada uno corre en su contenedor (nginx reenvía /api al backend); aquí
se monta la carpeta del frontend sobre la misma aplicación para probar rápido.

Uso, desde la carpeta mes/:
    python dev.py            # http://127.0.0.1:8000  (base SQLite local)
"""
import os
import sys
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI / "backend"))
os.environ.setdefault("MES_DATABASE_URL", f"sqlite:///{AQUI / 'backend' / 'mes_dev.db'}")
os.environ.setdefault("MES_API_KEY", "clave-desarrollo")

from app.main import app  # noqa: E402

@app.middleware("http")
async def misma_politica_que_nginx(request, call_next):
    """La misma política de seguridad de contenido de frontend/nginx.conf, para ver en local lo que bloquearía."""
    respuesta = await call_next(request)
    respuesta.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'")
    return respuesta


app.mount("/", StaticFiles(directory=AQUI / "frontend" / "public", html=True), name="frontend")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PUERTO", "8000")))
