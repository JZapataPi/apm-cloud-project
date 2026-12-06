from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared declarative base.

    SCADA tables (app.models.scada) are mapped on this Base only so that foreign
    keys of the MES tables resolve; they are never created/altered by the MES
    (see app.db.init_schema, which limits create_all to MES_TABLES).
    """
