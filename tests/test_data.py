from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from data import Base, Nekretnina


def make_nekretnina(**overrides):
    defaults = dict(
        id=12345,
        nadlezno_tijelo="Sud",
        poslovni_broj="PB-001",
        opis="Stan u Zagrebu",
        vrsta_predmeta="nekretnina",
        opseg_imovine="1/1",
        utvrdjena_vrijednost=100000.0,
        napomena_uz_detalje="",
        broj_drazbe="1",
        datum_odluke=datetime(2026, 1, 1),
        datum_pocetka=datetime(2026, 3, 1, 10, 0, 0),
        datum_pocetka_nadmetanja=datetime(2026, 3, 5, 10, 0, 0),
        datum_zavrsetka_nadmetanja=datetime(2026, 3, 5, 12, 0, 0),
        ostali_uvjeti_prodaje="",
        min_cijena=50000.0,
        pocetna_cijena=50000.0,
        iznos_drazbenog_koraka=1000.0,
        jamcevina=5000.0,
        ostali_uvjeti_za_jamcevinu="",
        razgledavanje="",
        napomena_uz_uvjete_prodaje=""
    )
    defaults.update(overrides)
    return Nekretnina(**defaults)


def test_create_and_query():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    item = make_nekretnina()
    session.add(item)
    session.commit()

    result = session.query(Nekretnina).filter_by(id=12345).first()
    assert result is not None
    assert result.opis == "Stan u Zagrebu"
    assert result.min_cijena == 50000.0
    session.close()


def test_merge_updates_existing():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    item1 = make_nekretnina(pocetna_cijena=50000.0)
    session.merge(item1)
    session.commit()

    item2 = make_nekretnina(pocetna_cijena=75000.0)
    session.merge(item2)
    session.commit()

    results = session.query(Nekretnina).all()
    assert len(results) == 1
    assert results[0].pocetna_cijena == 75000.0
    session.close()


def test_multiple_records():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    session.add(make_nekretnina(id=1, opis="Stan u Splitu"))
    session.add(make_nekretnina(id=2, opis="Kuća u Zagrebu"))
    session.commit()

    assert session.query(Nekretnina).count() == 2
    session.close()
