import logging

import pytest

from app.units import UnsupportedUnitError, convert_to_cpcb_unit


def test_co_ug_m3_to_mg_m3():
    assert convert_to_cpcb_unit(1000.0, "µg/m³", "mg/m³", "co") == 1.0
    assert convert_to_cpcb_unit(2500.0, "ug/m3", "mg/m³", "co") == 2.5
    assert convert_to_cpcb_unit(500.0, "μg/m³", "mg/m³", "co") == 0.5


def test_passthrough_same_unit():
    assert convert_to_cpcb_unit(45.5, "µg/m³", "µg/m³", "pm25") == 45.5
    assert convert_to_cpcb_unit(45.5, "ug/m3", "µg/m³", "no2") == 45.5
    assert convert_to_cpcb_unit(1.8, "mg/m³", "mg/m³", "co") == 1.8
    assert convert_to_cpcb_unit(1.8, "mg/m3", "mg/m³", "co") == 1.8


def test_mg_m3_to_ug_m3():
    assert convert_to_cpcb_unit(1.2, "mg/m³", "µg/m³", "o3") == 1200.0


@pytest.mark.parametrize("bad_unit", ["ppb", "ppm", "PPB", "PPM"])
def test_rejects_ppb_and_ppm_with_logged_reason(bad_unit, caplog):
    with caplog.at_level(logging.WARNING, logger="app.units"):
        with pytest.raises(UnsupportedUnitError):
            convert_to_cpcb_unit(50.0, bad_unit, "µg/m³", "no2")
    assert any("reference temperature/pressure" in rec.message for rec in caplog.records)


@pytest.mark.parametrize("bad_unit", [None, "", "particles/cm³"])
def test_rejects_missing_or_unknown_unit(bad_unit, caplog):
    with caplog.at_level(logging.WARNING, logger="app.units"):
        with pytest.raises(UnsupportedUnitError):
            convert_to_cpcb_unit(10.0, bad_unit, "µg/m³", "pm25")
    assert len(caplog.records) >= 1
