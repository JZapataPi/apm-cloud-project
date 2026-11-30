"""Usuarios, contraseñas y permisos por rol."""
import bcrypt

ROLES = {
    "admin": "Administrador",
    "gerencia": "Gerencia",
    "jefe_produccion": "Jefe de producción",
    "calidad": "Calidad",
    "operador": "Operador",
    "compras": "Compras y bodega",
}

# Qué roles pueden hacer cada acción. El administrador puede todo.
PERMISOS = {
    "ver": set(ROLES),
    "recetas_editar": {"jefe_produccion", "calidad"},
    "recetas_aprobar": {"calidad"},
    "recetas_liberar": {"jefe_produccion", "calidad"},
    "ordenes_programar": {"jefe_produccion"},
    "ordenes_operar": {"jefe_produccion", "operador"},
    "lote_medir": {"jefe_produccion", "operador", "calidad"},
    "lote_liberar": {"calidad"},
    "instrumentos_calibrar": {"calidad"},
    "inventario_recibir": {"compras", "operador"},
    "pedidos": {"gerencia", "compras"},
    "compras": {"compras", "gerencia"},
    "auditoria": {"gerencia", "calidad"},
}


def hash_clave(clave: str) -> str:
    return bcrypt.hashpw(clave.encode(), bcrypt.gensalt()).decode()


def verificar_clave(clave: str, hash_guardado: str) -> bool:
    try:
        return bcrypt.checkpw(clave.encode(), hash_guardado.encode())
    except ValueError:
        return False


def puede(rol: str, permiso: str) -> bool:
    return rol == "admin" or rol in PERMISOS.get(permiso, set())
