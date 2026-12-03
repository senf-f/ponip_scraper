"""Tests for CSV parsing and filtering logic in lean.py.

Since lean.py has module-level side effects (DB connection, config loading, creds import),
we mock those and test the parsing logic through parsiraj_csv.
"""
import json
import os
import sys
import types
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from data import Base, Nekretnina


def make_csv_line(
    nadlezno_tijelo="Sud",
    poslovni_broj="PB-001",
    opis="Stan u Zagrebu, stan",
    vrsta_predmeta="nekretnina",
    opseg_imovine="1/1",
    utvrdjena_vrijednost="100000",
    napomena_uz_detalje="",
    field7="",
    id_val="99999",
    broj_drazbe="1",
    datum_odluke=None,
    datum_pocetka=None,
    datum_pocetka_nadmetanja=None,
    datum_zavrsetka_nadmetanja=None,
    field14="",
    ostali_uvjeti_prodaje="",
    min_cijena="50000",
    pocetna_cijena="50000",
    iznos_drazbenog_koraka="1000",
    field19="",
    jamcevina="5000",
    ostali_uvjeti_za_jamcevinu="",
    razgledavanje="",
    napomena_uz_uvjete_prodaje="",
    field24="",
    field25="",
):
    """Build a semicolon-separated CSV line with 26 fields, matching PONIP format."""
    future = datetime.today() + timedelta(days=30)
    if datum_odluke is None:
        datum_odluke = f'"{future.strftime("%Y-%m-%d")}"'
    if datum_pocetka is None:
        datum_pocetka = f'"{future.strftime("%Y-%m-%d %H:%M:%S")}"'
    if datum_pocetka_nadmetanja is None:
        datum_pocetka_nadmetanja = f'"{future.strftime("%Y-%m-%d %H:%M:%S")}"'
    if datum_zavrsetka_nadmetanja is None:
        datum_zavrsetka_nadmetanja = f'"{future.strftime("%Y-%m-%d %H:%M:%S")}"'

    fields = [
        nadlezno_tijelo, poslovni_broj, f'"{opis}"', vrsta_predmeta, opseg_imovine,
        utvrdjena_vrijednost, napomena_uz_detalje, field7, id_val, broj_drazbe,
        datum_odluke, datum_pocetka, datum_pocetka_nadmetanja, datum_zavrsetka_nadmetanja,
        field14, ostali_uvjeti_prodaje, f'"{min_cijena}"', pocetna_cijena,
        iznos_drazbenog_koraka, field19, jamcevina, ostali_uvjeti_za_jamcevinu,
        razgledavanje, napomena_uz_uvjete_prodaje, field24, field25
    ]
    return ";".join(fields)


HEADER = "col1;col2;col3;col4;col5;col6;col7;col8;col9;col10;col11;col12;col13;col14;col15;col16;col17;col18;col19;col20;col21;col22;col23;col24;col25;col26"


@pytest.fixture
def setup_lean(tmp_path, monkeypatch):
    """Set up environment to import lean.py with mocked dependencies."""
    # Create config
    config = {
        "directory_base": str(tmp_path).replace("\\", "/") + "/",
        "log_files": str(tmp_path / "test.log"),
        "csv_url": "https://example.com/csv",
        "max_price": 300000,
        "expected_fields_count": 26,
        "gradovi": ["Zagreb", "Split"],
        "vrsta_nekretnine": ["stan", "kuća", "Stan", "Kuća"]
    }
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")

    # Create empty idevi
    (tmp_path / "idevi").write_text("", encoding="utf-8")

    # Create .env
    (tmp_path / ".env").write_text("ENVIRONMENT=development\n", encoding="utf-8")

    # Mock creds module
    fake_creds = types.ModuleType("creds")
    fake_creds.TELEGRAM_API_TOKEN_PONIP = "fake_token"
    fake_creds.TELEGRAM_CHAT_ID = "fake_chat_id"
    monkeypatch.setitem(sys.modules, "creds", fake_creds)

    monkeypatch.chdir(tmp_path)

    # Remove lean from sys.modules if previously imported so it re-imports fresh
    for mod_name in list(sys.modules):
        if mod_name in ("lean", "configurator"):
            del sys.modules[mod_name]

    return tmp_path


def write_csv(tmp_path, lines):
    """Write CSV content (header + lines) to the expected CSV path."""
    content = HEADER + "\n" + "\n".join(lines) + "\n"
    csv_path = tmp_path / "ponip_ocevidnik.csv"
    csv_path.write_text(content, encoding="utf-8")
    return csv_path


def test_matching_listing_is_saved(setup_lean):
    tmp_path = setup_lean
    line = make_csv_line(opis="Stan u Zagrebu, stan", min_cijena="50000", id_val="11111")
    write_csv(tmp_path, [line])

    import lean

    # Mock the download to avoid network call
    with patch("lean.requests.get") as mock_get, \
         patch("lean.send_to_telegram") as mock_tg:
        mock_response = MagicMock()
        mock_response.content = (tmp_path / "ponip_ocevidnik.csv").read_bytes()
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        lean.initialize_database()
        lean.parsiraj_csv()

    # Check DB
    session = lean.SessionLocal()
    results = session.query(Nekretnina).all()
    assert len(results) == 1
    assert results[0].id == 11111
    assert "Zagreb" in results[0].opis
    session.close()

    # Check idevi was updated
    idevi_content = (tmp_path / "idevi").read_text()
    assert "11111" in idevi_content

    # Check telegram was called
    mock_tg.assert_called_once()


def test_expired_listing_is_skipped(setup_lean):
    tmp_path = setup_lean
    past = datetime.today() - timedelta(days=30)
    past_str = f'"{past.strftime("%Y-%m-%d %H:%M:%S")}"'
    line = make_csv_line(
        datum_zavrsetka_nadmetanja=past_str,
        datum_pocetka=past_str,
        datum_pocetka_nadmetanja=past_str,
    )
    write_csv(tmp_path, [line])

    import lean

    with patch("lean.requests.get") as mock_get, \
         patch("lean.send_to_telegram"):
        mock_response = MagicMock()
        mock_response.content = (tmp_path / "ponip_ocevidnik.csv").read_bytes()
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        lean.initialize_database()
        lean.parsiraj_csv()

    session = lean.SessionLocal()
    assert session.query(Nekretnina).count() == 0
    session.close()


def test_wrong_city_is_skipped(setup_lean):
    tmp_path = setup_lean
    line = make_csv_line(opis="Stan u Rijeci, stan")
    write_csv(tmp_path, [line])

    import lean

    with patch("lean.requests.get") as mock_get, \
         patch("lean.send_to_telegram"):
        mock_response = MagicMock()
        mock_response.content = (tmp_path / "ponip_ocevidnik.csv").read_bytes()
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        lean.initialize_database()
        lean.parsiraj_csv()

    session = lean.SessionLocal()
    assert session.query(Nekretnina).count() == 0
    session.close()


def test_wrong_property_type_is_skipped(setup_lean):
    tmp_path = setup_lean
    line = make_csv_line(opis="Garaža u Zagrebu")
    write_csv(tmp_path, [line])

    import lean

    with patch("lean.requests.get") as mock_get, \
         patch("lean.send_to_telegram"):
        mock_response = MagicMock()
        mock_response.content = (tmp_path / "ponip_ocevidnik.csv").read_bytes()
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        lean.initialize_database()
        lean.parsiraj_csv()

    session = lean.SessionLocal()
    assert session.query(Nekretnina).count() == 0
    session.close()


def test_price_too_high_is_skipped(setup_lean):
    tmp_path = setup_lean
    line = make_csv_line(opis="Stan u Zagrebu, stan", min_cijena="999999")
    write_csv(tmp_path, [line])

    import lean

    with patch("lean.requests.get") as mock_get, \
         patch("lean.send_to_telegram"):
        mock_response = MagicMock()
        mock_response.content = (tmp_path / "ponip_ocevidnik.csv").read_bytes()
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        lean.initialize_database()
        lean.parsiraj_csv()

    session = lean.SessionLocal()
    assert session.query(Nekretnina).count() == 0
    session.close()


def test_duplicate_id_is_skipped(setup_lean):
    tmp_path = setup_lean
    # Pre-populate idevi with an existing ID
    (tmp_path / "idevi").write_text("11111", encoding="utf-8")

    line = make_csv_line(opis="Stan u Zagrebu, stan", id_val="11111")
    write_csv(tmp_path, [line])

    import lean

    with patch("lean.requests.get") as mock_get, \
         patch("lean.send_to_telegram"):
        mock_response = MagicMock()
        mock_response.content = (tmp_path / "ponip_ocevidnik.csv").read_bytes()
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        lean.initialize_database()
        lean.parsiraj_csv()

    session = lean.SessionLocal()
    assert session.query(Nekretnina).count() == 0
    session.close()


def test_incomplete_line_is_skipped(setup_lean):
    tmp_path = setup_lean
    # Line with fewer than 26 fields
    incomplete_line = "field1;field2;field3"
    write_csv(tmp_path, [incomplete_line])

    import lean

    with patch("lean.requests.get") as mock_get, \
         patch("lean.send_to_telegram"):
        mock_response = MagicMock()
        mock_response.content = (tmp_path / "ponip_ocevidnik.csv").read_bytes()
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        lean.initialize_database()
        lean.parsiraj_csv()

    session = lean.SessionLocal()
    assert session.query(Nekretnina).count() == 0
    session.close()


def run_scraper(tmp_path):
    import lean

    with patch("lean.requests.get") as mock_get, \
         patch("lean.send_to_telegram") as mock_tg:
        mock_response = MagicMock()
        mock_response.content = (tmp_path / "ponip_ocevidnik.csv").read_bytes()
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        lean.initialize_database()
        lean.parsiraj_csv()

    session = lean.SessionLocal()
    results = session.query(Nekretnina).order_by(Nekretnina.id).all()
    session.close()
    return results, mock_tg


def test_quoted_description_with_newline_and_semicolon_is_saved(setup_lean):
    """PONIP descriptions can span lines and contain ';' inside quotes (real CSV does)."""
    tmp_path = setup_lean
    opis = "Stan u Zagrebu;\npovršine 56 m2, 2. kat\nzk.ul. 388"
    line = make_csv_line(opis=opis, id_val="22222")
    write_csv(tmp_path, [line])

    results, mock_tg = run_scraper(tmp_path)

    assert [r.id for r in results] == [22222]
    # write_text turns \n into \r\n on Windows; the reader keeps the field as written
    assert results[0].opis.replace("\r\n", "\n") == opis
    mock_tg.assert_called_once()


def test_multiline_row_does_not_hide_following_rows(setup_lean):
    tmp_path = setup_lean
    lines = [
        make_csv_line(opis="Kuća u Splitu,\nkuća s okućnicom", id_val="33333"),
        make_csv_line(opis="Stan u Zagrebu, stan", id_val="44444"),
    ]
    write_csv(tmp_path, lines)

    results, _ = run_scraper(tmp_path)

    assert [r.id for r in results] == [33333, 44444]


def test_stored_values_have_no_csv_quotes(setup_lean):
    tmp_path = setup_lean
    write_csv(tmp_path, [make_csv_line(opis="Stan u Zagrebu, stan", id_val="55555")])

    results, _ = run_scraper(tmp_path)

    assert results[0].opis == "Stan u Zagrebu, stan"
    assert results[0].min_cijena == 50000.0


def test_telegram_rate_limit_is_retried(setup_lean):
    import lean

    limited = MagicMock(status_code=429)
    limited.json.return_value = {"parameters": {"retry_after": 3}}
    ok = MagicMock(status_code=200)
    with patch("lean.requests.post", side_effect=[limited, ok]) as mock_post, \
         patch("lean.sleep") as mock_sleep:
        lean.send_to_telegram("hello")

    assert mock_post.call_count == 2
    mock_sleep.assert_called_once_with(4)


def test_telegram_message_includes_poslovni_broj_spisa(setup_lean):
    tmp_path = setup_lean
    line = make_csv_line(opis="Stan u Zagrebu, stan", id_val="66666", poslovni_broj='"Ovr-123/2026"')
    write_csv(tmp_path, [line])

    _, mock_tg = run_scraper(tmp_path)

    content = mock_tg.call_args.kwargs["content"]
    assert "ID: 66666 | Poslovni broj spisa: Ovr-123/2026 | Opis: Stan u Zagrebu, stan" in content
