# La pagina dei risultati di una scansione: segnalazioni, host con i loro
# servizi, confronto con la precedente. È la stessa nel Riepilogo (l'ultima
# scansione completata) e nel dettaglio di una scansione, così l'utente impara
# una pagina sola.
#
# Funzioni pure (niente Horizon/Django): ricevono un client /v1 e restituiscono
# dizionari pronti per il template, provati dai test con un client finto. Se una
# parte non arriva dalla API, quella parte vale None e il resto si mostra lo stesso.

import ipaddress

from recon_stack import vocab
from recon_stack.dashboard.recon import labels

# Ordine degli host in tabella: prima gli sconosciuti, che sono da guardare.
_ORDINE_CLASSIFICAZIONE = {"unknown": 0, "known": 1, "absent": 2}


def _ip_key(ip):
    """Ordine numerico degli IP (10.0.0.9 prima di 10.0.0.10)."""
    try:
        return (0, ipaddress.ip_address(ip))
    except ValueError:
        return (1, str(ip))


def _conteggi(findings):
    """Badge per gravità, dalla più grave, anche quelle a zero."""
    return [{"label": labels.severity_label(sev),
             "css": labels.severity_css(sev),
             "value": sum(1 for f in findings if f.get("severity") == sev)}
            for sev in labels.SEVERITIES]


def _righe_host(hosts, services):
    """Una riga per host, con i suoi servizi già scritti in una riga ciascuno.

    I servizi visti dal floating IP (vista esterna) sono marcati come tali.
    """
    per_host = {}
    for s in sorted(services, key=lambda s: s.get("port_number") or 0):
        per_host.setdefault(s.get("host_id"), []).append({
            "text": labels.service_text(s),
            "esterno": s.get("view") == "external",
        })
    righe = []
    for h in hosts:
        classe = h.get("classification")
        righe.append({
            "ip_address": h.get("ip_address"),
            "server_name": h.get("server_name"),
            "classification_it": labels.classification_label(classe),
            "classification_css": labels.classification_css(classe),
            "services": per_host.get(h.get("id"), []),
            "_ordine": (_ORDINE_CLASSIFICAZIONE.get(classe, 9),
                        _ip_key(h.get("ip_address"))),
        })
    righe.sort(key=lambda r: r.pop("_ordine"))
    return righe


def _diff(diff):
    """Il confronto, con i flag "prima scansione" e "ci sono novità"."""
    if diff is None:
        return None
    diff = dict(diff)
    # Prima scansione del progetto: non c'è niente con cui confrontarla.
    diff["prima"] = diff.get("previous_scan_id") is None
    diff["ha_novita"] = any(diff.get(k) for k in (
        "hosts_appeared", "hosts_disappeared",
        "services_appeared", "services_disappeared"))
    return diff


def nome_progetto(project_id, nomi):
    """Il nome del progetto se lo conosciamo, altrimenti l'id accorciato."""
    return (nomi or {}).get(project_id) or labels.short_uuid(project_id)


def scan_leggibile(scan, nomi=None):
    """La scansione con i campi leggibili e il nome del progetto."""
    scan = labels.enrich_scan(scan)
    scan["project_name"] = nome_progetto(scan.get("project_id"), nomi)
    return scan


def build_scan_page(client, scan_id, nomi=None, cerca=None):
    """I dati della pagina di una scansione.

    Ritorna un dizionario con:
      - scan: la scansione leggibile, o None se la API non l'ha data;
      - counts, findings: badge per gravità e tutte le segnalazioni;
      - hosts: righe host+servizi (filtrate per nome servizio se c'è `cerca`);
      - diff: il confronto con la precedente (None se non disponibile).
    Segnalazioni, host e confronto si chiedono solo per le scansioni completate.
    """
    try:
        scan = scan_leggibile(client.get_scan(scan_id), nomi)
    except Exception:
        return {"scan": None}
    pagina = {"scan": scan, "counts": None, "findings": None,
              "hosts": None, "diff": None, "cerca": cerca or ""}
    if scan.get("status") != vocab.SCAN_DONE:
        return pagina

    try:
        findings = client.get_scan_exposure(scan_id)
        pagina["findings"] = [labels.enrich_finding(f) for f in findings]
        pagina["counts"] = _conteggi(findings)
    except Exception:
        pass
    try:
        hosts = client.list_hosts(scan_id=scan_id)
        services = client.list_services(scan_id=scan_id, name=cerca or None)
        righe = _righe_host(hosts, services)
        if cerca:
            # Con una ricerca restano solo gli host che hanno quel servizio.
            righe = [r for r in righe if r["services"]]
        pagina["hosts"] = righe
    except Exception:
        pass
    try:
        pagina["diff"] = _diff(client.get_scan_diff(scan_id))
    except Exception:
        pass
    return pagina


def build_overview(client, nomi=None, cerca=None):
    """I dati del Riepilogo: l'ultima scansione completata e, se c'è, quella
    più recente ancora in corso o fallita (da segnalare in cima).

    Ritorna {"pagina", "in_corso", "fallita", "error"}; pagina è None se non
    c'è ancora nessuna scansione completata.
    """
    vuoto = {"pagina": None, "in_corso": None, "fallita": None,
             "error": False}
    try:
        scans = client.list_scans()   # dalla più recente
    except Exception:
        return dict(vuoto, error=True)
    risultato = dict(vuoto)
    for scan in scans:
        stato = scan.get("status")
        if stato == vocab.SCAN_DONE:
            pagina = build_scan_page(client, scan["id"], nomi, cerca)
            # Se la API non dà la scansione, è un errore di lettura: non si
            # deve dire "nessuna scansione completata".
            if pagina["scan"] is None:
                risultato["error"] = True
            else:
                risultato["pagina"] = pagina
            break
        # Più recenti dell'ultima completata: interessa solo la prima di ogni tipo.
        if stato in (vocab.SCAN_PENDING, vocab.SCAN_RUNNING):
            risultato["in_corso"] = (risultato["in_corso"]
                                     or scan_leggibile(scan, nomi))
        elif stato == vocab.SCAN_FAILED and not risultato["in_corso"]:
            risultato["fallita"] = (risultato["fallita"]
                                    or scan_leggibile(scan, nomi))
    return risultato
