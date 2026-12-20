from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


@lru_cache
def load_thresholds() -> dict:
    return yaml.safe_load((CONFIG_DIR / "thresholds.yaml").read_text(encoding="utf-8"))


@lru_cache
def _load_cities_file() -> dict:
    return yaml.safe_load((CONFIG_DIR / "cities.yaml").read_text(encoding="utf-8"))


def load_cities() -> dict:
    return _load_cities_file()["cities"]


def load_default_city() -> str:
    return _load_cities_file().get("default_city", "ahmedabad")