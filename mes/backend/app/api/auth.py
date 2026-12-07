from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, SettingsDep
from app.core.security import create_access_token, verify_password
from app.models import User
from app.schemas.users import DemoLoginIn, LoginIn, TokenOut, UserOut
from app.seed import DEMO_USERS

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])

_INVALID = "Correo o contraseña incorrectos."


def _token_for(user: User, expire_minutes: int) -> TokenOut:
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


def _authenticate(db, email: str, password: str, expire_minutes: int) -> TokenOut:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_INVALID)
    return _token_for(user, expire_minutes)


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


@router.get("/demo", summary="¿Está activo el acceso de demostración?")
def demo_status(settings: SettingsDep) -> dict:
    """Público. Si `enabled`, el login muestra un botón por rol que entra sin contraseña."""
    return {
        "enabled": settings.demo_access,
        "roles": [{"role": role, "name": name} for role, (_email, name) in DEMO_USERS.items()]
        if settings.demo_access
        else [],
    }


@router.post("/demo-login", response_model=TokenOut, summary="Entrar con un rol de demostración")
def demo_login(body: DemoLoginIn, db: DbSession, settings: SettingsDep) -> TokenOut:
    """Solo con DEMO_ACCESS=true. Entra como el usuario de demostración del rol pedido."""
    if not settings.demo_access:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="El acceso de demostración está desactivado.")
    email = settings.admin_email if body.role == "admin" else DEMO_USERS[body.role][0]
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El usuario de demostración no existe.")
    return _token_for(user, settings.jwt_expire_minutes)
