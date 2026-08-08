"""Loads config/sites.yaml for domain -> display_name/banned_terms mapping."""
import yaml


def load_sites_config(path: str = "config/sites.yaml") -> list[dict]:
    with open(path) as f:
        config = yaml.safe_load(f)
    return config["sites"]
