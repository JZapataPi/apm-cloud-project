"""Dependencias comunes: sesión de base de datos, usuario autenticado y permisos."""
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import Usuario
from .seguridad import puede


def usuario_actual(request: Request, db: Session = Depends(get_db)) -> Usuario:
    uid = request.session.get("uid")
    u = db.get(Usuario, uid) if uid else None
    if u is None or not u.activo:
        raise HTTPException(status_code=401, detail="Inicie sesión")
    return u


def requiere(permiso: str):
    def _verificar(u: Usuario = Depends(usuario_actual)) -> Usuario:
        if not puede(u.rol, permiso):
            raise HTTPException(status_code=403, detail="Su rol no tiene permiso para esta acción")
        return u

    return _verificar


def clave_planta(x_api_key: str = Header(default="")) -> None:
    """Autentica a Node-RED en la API de planta, solo si se configuró MES_API_KEY."""
    clave = get_settings().api_key
    if clave and x_api_key != clave:
        raise HTTPException(status_code=401, detail="Clave de API inválida")
