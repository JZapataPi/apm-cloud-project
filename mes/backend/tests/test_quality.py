import pytest

from app.services.quality import reference_ranges, suggest_result


@pytest.mark.parametrize(
    ("ph", "fat", "expected"),
    [
        (4.5, 2.8, "CONFORME"),
        (4.4, 2.6, "CONFORME"),  # range bounds are inclusive
        (4.6, 3.1, "CONFORME"),
        (4.3, 2.8, "NO_CONFORME"),
        (4.7, 2.8, "NO_CONFORME"),
        (4.5, 2.5, "NO_CONFORME"),
        (4.5, 3.2, "NO_CONFORME"),
        (4.5, None, "CONFORME"),
        (None, 3.5, "NO_CONFORME"),
        (None, None, None),
    ],
)
def test_suggest_result(ph, fat, expected):
    assert suggest_result(ph, fat) == expected


def test_reference_ranges():
    ref = reference_ranges()
    assert ref["ph"]["min"] == 4.4 and ref["ph"]["max"] == 4.6
    assert ref["fat_pct"]["min"] == 2.6 and ref["fat_pct"]["max"] == 3.1
