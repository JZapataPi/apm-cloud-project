import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.services.csv_export import UTF8_BOM, build_csv, csv_response, safe_filename

BOGOTA = ZoneInfo("America/Bogota")


def test_build_csv_has_bom_and_headers():
    out = build_csv(["Fecha", "Producción (u)"], [[date(2025, 1, 2), 3079]], BOGOTA)
    assert out.startswith(UTF8_BOM)
    rows = list(csv.reader(io.StringIO(out[len(UTF8_BOM):])))
    assert rows[0] == ["Fecha", "Producción (u)"]
    assert rows[1] == ["2025-01-02", "3079"]


def test_timestamps_rendered_in_bogota():
    ts = datetime(2025, 1, 2, 12, 0, tzinfo=timezone.utc)  # 07:00 in Bogota (UTC-5)
    out = build_csv(["Creada"], [[ts]], BOGOTA)
    assert "2025-01-02 07:00:00" in out


def test_cell_formatting():
    out = build_csv(
        ["a", "b", "c", "d", "e"],
        [[None, 95.4567, Decimal("0.2060"), True, "texto, con coma"]],
        BOGOTA,
    )
    rows = list(csv.reader(io.StringIO(out[len(UTF8_BOM):])))
    assert rows[1] == ["", "95.46", "0.206", "Sí", "texto, con coma"]


def test_csv_response_headers():
    resp = csv_response("reporte oee/día", ["x"], [[1]], BOGOTA)
    assert resp.media_type.startswith("text/csv")
    disposition = resp.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert 'filename="reporte_oee_d_a.csv"' in disposition
    assert resp.body.startswith(UTF8_BOM.encode("utf-8"))


def test_safe_filename():
    assert safe_filename("ok_name.csv") == "ok_name.csv"
    assert safe_filename("../../etc/passwd") == "etc_passwd.csv"
    assert safe_filename("") == "export.csv"
