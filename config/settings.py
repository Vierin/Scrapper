import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.yaml"

load_dotenv(ROOT / ".env")


def load_config(path=None):
    config_path = Path(path) if path else CONFIG_PATH
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f) or {}
    except FileNotFoundError:
        config = {}

    config.setdefault("emails_per_day", 300)
    config.setdefault("scraper", {})
    config.setdefault("brevo", {})
    config["brevo_api_key"] = get_brevo_api_key(raise_if_missing=False)
    return config


def get_brevo_api_key(raise_if_missing=True):
    key = os.getenv("BREVO_API_KEY", "").strip()
    if not key and raise_if_missing:
        raise ValueError("BREVO_API_KEY не задан в .env")
    return key


def save_config(config, path=None):
    config_path = Path(path) if path else CONFIG_PATH
    to_save = {k: v for k, v in config.items() if k != "brevo_api_key"}
    with open(config_path, "w", encoding="utf-8") as f:
        yaml.dump(to_save, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
