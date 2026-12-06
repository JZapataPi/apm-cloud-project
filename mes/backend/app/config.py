"""Configuración del backend de Cremia MES/ERP, leída de variables de entorno (prefijo MES_)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MES_", env_file=".env", extra="ignore")

    # PostgreSQL en el contenedor db; SQLite solo para desarrollo local y pruebas.
    database_url: str = "sqlite:///./mes_dev.db"
    # Clave para firmar la cookie de sesión del frontend.
    secret_key: str = "cambiar-en-produccion"
    # true cuando el sitio se sirve por HTTPS: la cookie de sesión solo viaja cifrada.
    cookie_segura: bool = False
    # Clave con la que Node-RED llama la API de planta (cabecera X-API-Key). Vacía = sin clave: la API
    # de planta solo es accesible dentro de la red privada de Docker y la seguridad se pone en la nube.
    api_key: str = ""
    # Demostración: se entra eligiendo el usuario, sin contraseña, y la firma de calidad es una confirmación.
    # Los roles y permisos siguen aplicando. false = inicio de sesión con contraseña.
    acceso_libre: bool = True
    # Contraseñas iniciales: administrador y usuarios de demostración.
    admin_password: str = "cremia2026"
    demo_password: str = "demo2026"
    # Carga inventario, lotes y pedidos de demostración si la base está vacía.
    seed_demo: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
