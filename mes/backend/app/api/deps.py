"""Shared FastAPI dependencies: DB session, current user and role checks."""

from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token
from app.db import get_db
from app.models import User
from app.schemas.common import PageParams

# tokenUrl points to the form endpoint used by the "Authorize" button in /docs.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
Pagination = Annotated[PageParams, Depends(PageParams)]


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    db: DbSession, token: Annotated[str | None, Depends(oauth2_scheme)]
) -> User:
    if not token:
        raise _unauthorized("No autenticado. Inicie sesión.")
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise _unauthorized("La sesión expiró. Inicie sesión de nuevo.") from None
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise _unauthorized("Token inválido.") from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("Usuario no encontrado o inactivo.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: str) -> Callable[[User], User]:
    """Allow the given roles; `admin` is always allowed."""
    allowed = frozenset(roles) | {"admin"}

    def checker(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tiene permisos para realizar esta acción.",
            )
        return user

    return checker


AdminUser = Annotated[User, Depends(require_roles("admin"))]
OperatorUser = Annotated[User, Depends(require_roles("operador"))]
QualityUser = Annotated[User, Depends(require_roles("calidad"))]
