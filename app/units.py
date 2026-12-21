"""Unit normalization and conversion to CPCB breakpoint units.

Reference temperature/pressure for ppb/ppm conversions is NOT confirmed in
CPCB National AQI Report (2014) (FINAL-REPORT_AQI_.pdf), so ppb and ppm
sensors are rejected with a logged warning rather than guessed.
"""

import logging

logger = logging.getLogger(__name__)

_UNIT_ALIASES = {
    "µg/m³": "µg/m³",
    "μg/m³": "µg/m³",  # Greek mu (U+03BC) vs micro sign (U+00B5)
    "ug/m3": "µg/m³",
    "µg/m3": "µg/m³",
    "μg/m3": "µg/m³",
    "ug/m³": "µg/m³",
    "mg/m³": "mg/m³",
    "mg/m3": "mg/m³",
    "ppb": "ppb",
    "ppm": "ppm",
}


class UnsupportedUnitError(ValueError):
    """Raised when a sensor unit cannot be converted without an unverified assumption."""


def normalize_unit(unit: str | None) -> str:
    if not unit:
        return ""
    return _UNIT_ALIASES.get(unit.strip().lower(), unit.strip().lower())


def convert_to_cpcb_unit(
    value: float,
    from_unit: str | None,
    to_unit: str,
    parameter: str | None = None,
) -> float:
    """Convert `value` from OpenAQ's reported unit to the CPCB target unit.

    - Passes through µg/m³ -> µg/m³ and mg/m³ -> mg/m³ unchanged.
    - Converts µg/m³ -> mg/m³ by dividing by 1000 (e.g., CO from OpenAQ).
    - Converts mg/m³ -> µg/m³ by multiplying by 1000.
    - Rejects ppb and ppm (logs warning and raises UnsupportedUnitError).
    """
    src = normalize_unit(from_unit)
    dst = normalize_unit(to_unit)
    label = parameter or "sensor"

    if not src:
        msg = f"Skipping {label}: missing reported unit (target: {dst})"
        logger.warning(msg)
        raise UnsupportedUnitError(msg)

    if src in ("ppb", "ppm"):
        msg = (
            f"Skipping {label}: unit '{src}' cannot be converted to '{dst}' because "
            "the CPCB reference temperature/pressure is not confirmed in the 2014 report"
        )
        logger.warning(msg)
        raise UnsupportedUnitError(msg)

    if src == dst:
        return float(value)

    if src == "µg/m³" and dst == "mg/m³":
        return float(value) / 1000.0

    if src == "mg/m³" and dst == "µg/m³":
        return float(value) * 1000.0

    msg = f"Skipping {label}: unsupported unit conversion '{src}' -> '{dst}'"
    logger.warning(msg)
    raise UnsupportedUnitError(msg)
