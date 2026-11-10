# Esecuzione delle scansioni dentro il server API, senza un processo separato.
# POST /v1/scans avvia un thread di sfondo (start_scan) e risponde subito 202;
# il client segue l'avanzamento facendo polling su GET /v1/scans/<id> (stato
# PENDING -> RUNNING -> DONE/FAILED). Le scansioni sono solo manuali.

import logging
import threading

from recon_stack.db import api as db
from recon_stack.db import models
from recon_stack.scanner import cloud
from recon_stack.scanner import scan as scan_mod

LOG = logging.getLogger(__name__)


def _esegui(scan_id, connect):
    """Corpo del thread: connessione a OpenStack e scansione.
    Lo stato FAILED viene scritto in un solo punto per ogni caso. Se la
    connessione fallisce run_scan non parte, quindi lo scriviamo qui; se invece
    parte, è run_scan a segnare FAILED e a rilanciare l'errore, e qui ci
    limitiamo a registrarlo nel log (una volta sola: run_scan non lo scrive).
    """
    try:
        conn = (connect or cloud.connect)()
    except Exception as exc:
        LOG.exception("scansione %s: connessione a OpenStack fallita", scan_id)
        db.update_scan(scan_id, status=models.SCAN_FAILED,
                       finished_at=models.utcnow(), fault=str(exc))
        return
    try:
        scan_mod.run_scan(conn, scan_id)
    except Exception:
        # run_scan ha già segnato FAILED con il motivo (se la riga esiste).
        LOG.exception("scansione %s fallita", scan_id)

# Avvia le scansioni e chiude quelle rimaste a metà
def start_scan(scan_id, connect=None):
    """Avvia la scansione in un thread daemon e restituisce il Thread già
    partito (i test lo attendono con join()). `connect` permette di iniettare
    la connessione; di default si usa cloud.connect."""
    thread = threading.Thread(target=_esegui, args=(scan_id, connect),
                              name=f"scan-{scan_id}", daemon=True)
    thread.start()
    return thread


def fail_orphan_scans():
    """Chiude come FAILED le scansioni rimaste RUNNING/PENDING da un avvio
    precedente. Il thread di scansione muore insieme al processo: se il server
    si riavvia a metà, la riga resta orfana e chi fa polling su
    GET /v1/scans/<id> non vedrebbe mai la fine. Ritorna quante ne ha chiuse."""
    chiuse = 0
    for status in (models.SCAN_RUNNING, models.SCAN_PENDING):
        for scan in db.list_scans(status=status):
            db.update_scan(scan.id, status=models.SCAN_FAILED,
                           fault="interrotta da un riavvio del server",
                           finished_at=models.utcnow(), phase=None)
            chiuse += 1
    return chiuse
