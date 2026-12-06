from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, SettingsDep
from app.core.security import create_access_token, verify_password
from app.models import User
from app.schemas.users import LoginIn, TokenOut, UserOut

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])

_INVALID = "Correo o contraseña incorrectos."


def _authenticate(db, email: str, password: str, expire_minutes: int) -> TokenOut:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_INVALID)
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El usuario está inactivo. Contacte al administrador.",
        )
    token = create_access_token(user.id, user.role)
    return TokenOut(
        access_token=token,
        token_type="bearer",
        expires_in=expire_minutes * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenOut, summary="Iniciar sesión (JSON)")
def login(body: LoginIn, db: DbSession, settings: SettingsDep) -> TokenOut:
    """Recibe `{email, password}` y devuelve un token JWT (Bearer) y los datos del usuario."""
    return _authenticate(db, body.email, body.password, settings.jwt_expire_minutes)


@router.post(
    "/token",
    response_model=TokenOut,
    summary="Iniciar sesión (formulario OAuth2, usado por /docs)",
)
def token(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
    settings: SettingsDep,
) -> TokenOut:
    """Compatible con el botón *Authorize* de Swagger: `username` es el correo."""
    return _authenticate(db, form.username, form.password, settings.jwt_expire_minutes)


@router.get("/me", response_model=UserOut, summary="Usuario autenticado")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
