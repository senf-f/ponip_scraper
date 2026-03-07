import json
import os
import pytest
from configurator import load_config, validate_config


@pytest.fixture
def config_file(tmp_path, monkeypatch):
    """Create a temporary config.json and cd into its directory."""
    config = {
        "directory_base": "/opt/ponip/scraper/",
        "log_files": "/var/log/test.log",
        "csv_url": "https://example.com/csv",
        "max_price": 300000,
        "expected_fields_count": 26,
        "gradovi": ["Split", "Zagreb"],
        "vrsta_nekretnine": ["stan", "kuća"]
    }
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return config


def test_load_config(config_file):
    config = load_config()
    assert config["max_price"] == 300000
    assert "Split" in config["gradovi"]


def test_load_config_missing_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError):
        load_config()


def test_load_config_dev_override(config_file, tmp_path, monkeypatch):
    """On Windows, config.dev.json overrides config.json values."""
    dev_config = {"directory_base": ".", "max_price": 500000}
    (tmp_path / "config.dev.json").write_text(json.dumps(dev_config), encoding="utf-8")

    import platform
    if platform.system() == "Windows":
        config = load_config()
        assert config["directory_base"] == "."
        assert config["max_price"] == 500000
        # Non-overridden values are preserved
        assert config["csv_url"] == "https://example.com/csv"


def test_validate_config_valid(config_file):
    validate_config(config_file)


def test_validate_config_missing_key(config_file):
    del config_file["csv_url"]
    with pytest.raises(KeyError, match="csv_url"):
        validate_config(config_file)


def test_validate_config_all_required_keys(config_file):
    required = ["directory_base", "log_files", "csv_url", "max_price", "expected_fields_count"]
    for key in required:
        broken = dict(config_file)
        del broken[key]
        with pytest.raises(KeyError, match=key):
            validate_config(broken)
