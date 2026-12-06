from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import AdminUser, DbSession, Pagination
from app.core.security import hash_password
from app.models import User
from app.schemas.common import Page
from app.schemas.users import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/api/users", tags=["Usuarios"])


@router.get("", response_model=Page[UserOut], summary="Listar usuarios (admin)")
def list_users(db: DbSession, page: Pagination, _admin: AdminUser) -> Page[UserOut]:
    total = db.scalar(select(func.count()).select_from(User)) or 0
    users = db.scalars(
        select(User).order_by(User.email).offset(page.offset).limit(page.page_size)
    ).all()
    return Page[UserOut](
        items=[UserOut.model_validate(u) for u in users],
        total=total,
        page=page.page,
        page_size=page.page_size,
    )


@router.post(
    "",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear usuario (admin)",
)
def create_user(body: UserCreate, db: DbSession, _admin: AdminUser) -> UserOut:
    if db.scalar(select(User.id).where(func.lower(User.email) == body.email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Ya existe un usuario con el correo {body.email}.")
    user = User(
        email=body.email,
        name=body.name,
        role=body.role,
        password_hash=hash_password(body.password),
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Ya existe un usuario con el correo {body.email}."
        ) from None
    return UserOut.model_validate(user)


@router.put("/{user_id}", response_model=UserOut, summary="Editar usuario (admin)")
def update_user(user_id: int, body: UserUpdate, db: DbSession, admin: AdminUser) -> UserOut:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuario no encontrado.")
    fields = body.model_dump(exclude_unset=True)
    for key in ("name", "role", "is_active"):
        if key in fields and fields[key] is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"El campo {key} no puede ser nulo.")
    if user.id == admin.id:
        if fields.get("is_active") is False:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "No puede desactivar su propio usuario.")
        if "role" in fields and fields["role"] != "admin":
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "No puede quitarse a sí mismo el rol de administrador."
            )
    password = fields.pop("password", None)
    if password:
        user.password_hash = hash_password(password)
    for key, value in fields.items():
        setattr(user, key, value)
    db.commit()
    return UserOut.model_validate(user)
