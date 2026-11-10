# Test dell'esecuzione in-thread della scansione manuale (scanner/runner.py).
# I thread vengono attesi con join(); run_scan e la connessione sono sostituiti
# da finti, così non serve OpenStack.

import types

import pytest

from recon_stack.db import api as db
from recon_stack.db import models
from recon_stack.scanner import runner


@pytest.fixture
def database(clean_database):
    yield


def test_start_scan_esegue_run_scan_nel_thread(database, monkeypatch):
    scan = db.create_scan("p-1", status=models.SCAN_PENDING)
    visti = []
    monkeypatch.setattr(runner.scan_mod, "run_scan",
                        lambda conn, sid: visti.append((conn, sid)))
    sentinella = object()
    runner.start_scan(scan.id, connect=lambda: sentinella).join()
    assert visti == [(sentinella, scan.id)]


def test_errore_in_run_scan_segna_failed_una_volta(database, monkeypatch):
    # run_scan vero: la connessione riesce ma il perimetro esplode. run_scan
    # segna già FAILED e rilancia; _esegui non deve riscrivere FAILED.
    scan = db.create_scan("p-1", status=models.SCAN_PENDING)

    def perimetro_rotto(conn, project_id, floating_ips):
        raise RuntimeError("perimetro rotto")

    monkeypatch.setattr(runner.scan_mod.perimeter_mod, "build", perimetro_rotto)
    # L'inventario precede il perimetro: qui non è oggetto del test.
    monkeypatch.setattr(runner.scan_mod.inventory, "collect",
                        lambda conn, project_id, scan_id: ([], [], [], []))
    originale = db.update_scan
    scritture_failed = []

    def spia(scan_id, **campi):
        if campi.get("status") == models.SCAN_FAILED:
            scritture_failed.append(campi)
        return originale(scan_id, **campi)

    monkeypatch.setattr(db, "update_scan", spia)
    # Il progetto esiste (run_scan lo verifica per primo): la conn finta lo trova.
    conn = types.SimpleNamespace(identity=types.SimpleNamespace(
        find_project=lambda project_id, ignore_missing=True: object()))
    runner.start_scan(scan.id, connect=lambda: conn).join()
    assert len(scritture_failed) == 1
    aggiornata = db.get_scan(scan.id)
    assert aggiornata.status == models.SCAN_FAILED
    assert "perimetro rotto" in aggiornata.fault


def test_connessione_fallita_segna_failed(database, monkeypatch):
    # La connessione fallisce: run_scan non viene raggiunto, FAILED lo scrive _esegui.
    scan = db.create_scan("p-1", status=models.SCAN_PENDING)
    chiamato = []
    monkeypatch.setattr(runner.scan_mod, "run_scan",
                        lambda conn, sid: chiamato.append(sid))

    def no_conn():
        raise RuntimeError("keystone irraggiungibile")

    runner.start_scan(scan.id, connect=no_conn).join()
    assert chiamato == []
    aggiornata = db.get_scan(scan.id)
    assert aggiornata.status == models.SCAN_FAILED
    assert aggiornata.fault == "keystone irraggiungibile"


def test_fail_orphan_scans_chiude_le_running(database):
    viva = db.create_scan("p-1", status=models.SCAN_RUNNING)
    db.update_scan(viva.id, phase=models.PHASE_DISCOVERY)
    fatta = db.create_scan("p-1", status=models.SCAN_DONE)
    assert runner.fail_orphan_scans() == 1
    assert db.get_scan(viva.id).status == models.SCAN_FAILED
    assert "riavvio" in db.get_scan(viva.id).fault
    assert db.get_scan(viva.id).phase is None
    assert db.get_scan(fatta.id).status == models.SCAN_DONE
