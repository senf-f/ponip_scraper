#!/usr/bin/python3

import os
import sys
from datetime import datetime
from time import perf_counter

import tempfile

import requests
from dotenv import load_dotenv
from loguru import logger
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import creds

from configurator import load_config, validate_config
from data import Nekretnina, Base  # Updated for SQLAlchemy ORM integration

# Load and validate configuration
CONFIG = load_config()
validate_config(CONFIG)

load_dotenv()
# Detect environment (default to development)
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
# Set database URL based on the environment
if ENVIRONMENT == "production":
    DATABASE_URL = os.getenv("DATABASE_URL")
else:
    DATABASE_URL = f"sqlite:///{os.getcwd()}/test_database.db"
# Database configuration
engine = create_engine(DATABASE_URL)

logger.debug(f"[M] DATABASE_URL={DATABASE_URL}")
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

BASE_DIR = CONFIG["directory_base"]
LOG_FILES = CONFIG["log_files"]
CSV_URL = CONFIG["csv_url"]
MAX_PRICE = CONFIG["max_price"]
EXPECTED_FIELDS_COUNT = CONFIG["expected_fields_count"]
GRADOVI = CONFIG["gradovi"]
VRSTA_NEKRETNINE = CONFIG["vrsta_nekretnine"]

# Configure logging using loguru
logger.add(LOG_FILES, rotation="1 year")
logger.add(sys.stdout, format="{time} {level} {message}", level="INFO")

# CSV column indices
COL_NADLEZNO_TIJELO = 0
COL_POSLOVNI_BROJ = 1
COL_OPIS = 2
COL_VRSTA_PREDMETA = 3
COL_OPSEG_IMOVINE = 4
COL_UTVRDJENA_VRIJEDNOST = 5
COL_NAPOMENA_UZ_DETALJE = 6
COL_ID = 8
COL_BROJ_DRAZBE = 9
COL_DATUM_ODLUKE = 10
COL_DATUM_POCETKA = 11
COL_DATUM_POCETKA_NADMETANJA = 12
COL_DATUM_ZAVRSETKA_NADMETANJA = 13
COL_OSTALI_UVJETI_PRODAJE = 15
COL_MIN_CIJENA = 16
COL_POCETNA_CIJENA = 17
COL_IZNOS_DRAZBENOG_KORAKA = 18
COL_JAMCEVINA = 20
COL_OSTALI_UVJETI_ZA_JAMCEVINU = 21
COL_RAZGLEDAVANJE = 22
COL_NAPOMENA_UZ_UVJETE_PRODAJE = 23


def parsiraj_csv():
    if BASE_DIR and not os.path.exists(BASE_DIR):
        raise FileNotFoundError(f"Base directory does not exist: {BASE_DIR}")

    start = perf_counter()
    errors = ""
    nepotpuni = []
    logger.info(f"[*] Current directory: {os.getcwd()}")

    # Download the CSV file
    r = requests.get(CSV_URL, stream=True, timeout=30)
    r.raise_for_status()
    csv_path = os.path.join(BASE_DIR, 'ponip_ocevidnik.csv').replace("\\", "/")
    with open(csv_path, 'wb') as file:
        file.write(r.content)

    with open(os.path.join(BASE_DIR, 'idevi')) as f:
        id_evi = [line for line in f.read().splitlines() if line]

    # Open a database session
    session = SessionLocal()

    try:
        # Open the CSV file
        with open(csv_path, 'r', encoding='utf-8') as f:
            # Skip first line (header)
            next(f)
            counter = 0
            error_counter = 0
            new_ids = []

            # Iterate over the lines
            for count, line in enumerate(f):
                # Split the line on the comma separator
                fields = line.strip().split(';')

                try:
                    # Nepotpuni podaci
                    if len(fields) != 26 or fields[COL_DATUM_ZAVRSETKA_NADMETANJA] == "":
                        nepotpuni += [fields]
                        ## MM kako hendlati nepotpune
                        continue

                    # Datum i vrijeme početka nadmetanja
                    if datetime.strptime(fields[COL_DATUM_ZAVRSETKA_NADMETANJA][1:-1], "%Y-%m-%d %H:%M:%S") < datetime.today():
                        continue

                    # Je li već korišten
                    if fields[COL_ID] in id_evi:
                        continue

                    # Opis
                    opis = fields[COL_OPIS][1:-1]
                    if not any(grad in opis for grad in GRADOVI):
                        continue

                    if not any(vrsta in opis for vrsta in VRSTA_NEKRETNINE):
                        continue

                    # Minimalna zakonska cijena ispod koje se predmet prodaje ne može prodati
                    if float(fields[COL_MIN_CIJENA][1:-1]) > MAX_PRICE:
                        continue

                    counter += 1

                except ValueError as err:
                    # Debug dio zbog neujednačenog formatiranja
                    errors += f"\nID: {fields[COL_ID]} | Error: {err}"
                    error_counter += 1
                    continue

                # Create a Nekretnina instance
                item = Nekretnina(
                    nadlezno_tijelo=fields[COL_NADLEZNO_TIJELO],
                    poslovni_broj=fields[COL_POSLOVNI_BROJ],
                    opis=opis,
                    vrsta_predmeta=fields[COL_VRSTA_PREDMETA],
                    opseg_imovine=fields[COL_OPSEG_IMOVINE],
                    utvrdjena_vrijednost=float(fields[COL_UTVRDJENA_VRIJEDNOST]),
                    napomena_uz_detalje=fields[COL_NAPOMENA_UZ_DETALJE],
                    id=int(fields[COL_ID]),
                    broj_drazbe=fields[COL_BROJ_DRAZBE],
                    datum_odluke=datetime.strptime(fields[COL_DATUM_ODLUKE][1:-1], "%Y-%m-%d"),
                    datum_pocetka=datetime.strptime(fields[COL_DATUM_POCETKA][1:-1], "%Y-%m-%d %H:%M:%S"),
                    datum_pocetka_nadmetanja=datetime.strptime(fields[COL_DATUM_POCETKA_NADMETANJA][1:-1], "%Y-%m-%d %H:%M:%S"),
                    datum_zavrsetka_nadmetanja=datetime.strptime(fields[COL_DATUM_ZAVRSETKA_NADMETANJA][1:-1], "%Y-%m-%d %H:%M:%S"),
                    ostali_uvjeti_prodaje=fields[COL_OSTALI_UVJETI_PRODAJE],
                    min_cijena=float(fields[COL_MIN_CIJENA][1:-1]),
                    pocetna_cijena=float(fields[COL_POCETNA_CIJENA]),
                    iznos_drazbenog_koraka=float(fields[COL_IZNOS_DRAZBENOG_KORAKA]),
                    jamcevina=float(fields[COL_JAMCEVINA]),
                    ostali_uvjeti_za_jamcevinu=fields[COL_OSTALI_UVJETI_ZA_JAMCEVINU],
                    razgledavanje=fields[COL_RAZGLEDAVANJE],
                    napomena_uz_uvjete_prodaje=fields[COL_NAPOMENA_UZ_UVJETE_PRODAJE]
                )

                # Add to database
                session.merge(item)
                new_ids.append(fields[COL_ID])

                # Notify and log the result
                result = f"ID: {item.id} | Opis: {item.opis} | Cijena: {item.pocetna_cijena}"
                send_to_telegram(content=f"Novo na PONIP scraperu:\n{result}")
                logger.info(result)

            # Commit all changes to the database
            session.commit()
            id_evi.extend(new_ids)

        footer = f"Counter: {counter} | Errors: {error_counter} | Performance: {perf_counter() - start} s\n"
        logger.info(footer)

        # Update processed IDs (atomic write to prevent corruption on crash)
        idevi_path = os.path.join(BASE_DIR, 'idevi')
        fd, tmp_path = tempfile.mkstemp(dir=BASE_DIR, prefix='idevi_')
        try:
            with os.fdopen(fd, 'w') as fi:
                fi.write("\n".join(id_evi))
            os.replace(tmp_path, idevi_path)
        except:
            os.unlink(tmp_path)
            raise

        if error_counter:
            send_to_telegram(content=f"Greške na 'PONIP' scraperu:\n{errors}\n{footer}")

    finally:
        session.close()


def send_to_telegram(content):
    api_token = creds.TELEGRAM_API_TOKEN_PONIP
    chat_id = creds.TELEGRAM_CHAT_ID

    api_url = f"https://api.telegram.org/bot{api_token}/sendMessage"
    ponip_url = "https://ponip.fina.hr/ocevidnik-web/pretrazivanje/nekretnina"

    try:
        response = requests.post(api_url, json={'chat_id': chat_id, 'text': f"{content}\n{ponip_url}"}, timeout=10)
        response.raise_for_status()
        logger.info("Telegram message sent successfully.")
    except requests.RequestException as e:
        logger.error(f"Failed to send Telegram message: {e}")


def initialize_database():
    logger.info("[M] Initializing database...")
    Base.metadata.create_all(engine)
    logger.info("[M] Database initialized.")


if __name__ == '__main__':
    initialize_database()
    parsiraj_csv()
