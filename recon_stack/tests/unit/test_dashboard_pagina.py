# Test della pagina dei risultati (dashboard/recon/scans/pagina.py), usata sia
# dal Riepilogo sia dalla pagina di una scansione.
#
# Le viste Django si verificano su DevStack; qui proviamo le funzioni pure con
# un client /v1 finto (niente Horizon). Verifichiamo anche il "degrado con
# grazia": se una parte della API non risponde, la pagina mostra il resto.

from recon_stack.dashboard.recon import labels
from recon_stack.dashboard.recon.scans import pagina

DONE = {"id": "s2", "project_id": "p1", "status": "DONE", "trigger": "manual",
        "finished_at": "2026-11-16T14:32:00.123456"}


class _Client:
    def __init__(self, scans=(), findings=(), hosts=(), services=(),
                 diff=None, rotto=()):
        self.scans, self.findings = list(scans), list(findings)
        self.hosts, self.services = list(hosts), list(services)
        self.diff, self.rotto = diff, set(rotto)
        self.cercato = "non chiamato"

    def _forse_rotto(self, nome):
        if nome in self.rotto:
            raise RuntimeError("api giù")

    def list_scans(self, status=None):
        self._forse_rotto("list_scans")
        return self.scans

    def get_scan(self, scan_id):
        self._forse_rotto("get_scan")
        return next(s for s in self.scans if s["id"] == scan_id)

    def get_scan_exposure(self, scan_id):
        self._forse_rotto("exposure")
        return self.findings

    def list_hosts(self, scan_id=None):
        return self.hosts

    def list_services(self, scan_id=None, name=None):
        self.cercato = name
        return [s for s in self.services if not name or s["name"] == name]

    def get_scan_diff(self, scan_id):
        self._forse_rotto("diff")
        return self.diff


# --- build_scan_page ---------------------------------------------------------

def test_la_scansione_porta_i_campi_leggibili_e_il_nome_del_progetto():
    p = pagina.build_scan_page(_Client(scans=[DONE]), "s2", nomi={"p1": "recon-demo"})
    scan = p["scan"]
    assert scan["project_name"] == "recon-demo"
    assert scan["status_it"] == "Completata" and scan["status_css"] == "success"
    assert scan["finished_h"] == "2026-11-16 14:32"
    assert scan["in_corso"] is False


def test_senza_nome_del_progetto_si_mostra_l_id_accorciato():
    scan = dict(DONE, project_id="fedcba9876543210")
    p = pagina.build_scan_page(_Client(scans=[scan]), "s2")
    assert p["scan"]["project_name"] == "fedcba98…"


def test_conteggi_per_gravita_anche_a_zero_e_tutte_le_segnalazioni():
    findings = [{"severity": "high"}, {"severity": "high"}, {"severity": "low"}]
    p = pagina.build_scan_page(_Client(scans=[DONE], findings=findings), "s2")
    assert [c["value"] for c in p["counts"]] == [2, 0, 1, 0]   # grave→info
    assert [c["label"] for c in p["counts"]][0] == "Grave"
    assert len(p["findings"]) == 3          # tutte, non solo le prime


def test_host_con_i_loro_servizi_sconosciuti_in_cima_e_ip_in_ordine_numerico():
    hosts = [{"id": "h1", "ip_address": "10.0.0.10", "classification": "known",
              "server_name": "web"},
             {"id": "h2", "ip_address": "10.0.0.9", "classification": "known"},
             {"id": "h3", "ip_address": "10.0.0.250", "classification": "unknown"}]
    services = [
        {"host_id": "h1", "port_number": 9090, "protocol": "tcp", "name": None},
        {"host_id": "h1", "port_number": 22, "protocol": "tcp", "name": "ssh",
         "product": "OpenSSH", "version": "9.6", "view": "internal"},
        {"host_id": "h1", "port_number": 22, "protocol": "tcp", "name": "ssh",
         "view": "external"},
    ]
    p = pagina.build_scan_page(
        _Client(scans=[DONE], hosts=hosts, services=services), "s2")
    assert [h["ip_address"] for h in p["hosts"]] == [
        "10.0.0.250", "10.0.0.9", "10.0.0.10"]
    assert p["hosts"][0]["classification_css"] == "danger"
    web = p["hosts"][2]
    assert [s["text"] for s in web["services"]] == [
        "22/tcp ssh OpenSSH 9.6", "22/tcp ssh", "9090/tcp"]
    assert [s["esterno"] for s in web["services"]] == [False, True, False]


def test_la_ricerca_va_alla_api_e_tiene_solo_gli_host_col_servizio():
    hosts = [{"id": "h1", "ip_address": "10.0.0.1", "classification": "known"},
             {"id": "h2", "ip_address": "10.0.0.2", "classification": "known"}]
    services = [{"host_id": "h1", "port_number": 22, "protocol": "tcp",
                 "name": "ssh"}]
    client = _Client(scans=[DONE], hosts=hosts, services=services)
    p = pagina.build_scan_page(client, "s2", cerca="ssh")
    assert client.cercato == "ssh"
    assert [h["ip_address"] for h in p["hosts"]] == ["10.0.0.1"]
    assert p["cerca"] == "ssh"


def test_confronto_prima_scansione_e_novita():
    vuoto = {"hosts_appeared": [], "hosts_disappeared": [],
             "services_appeared": [], "services_disappeared": []}
    prima = pagina.build_scan_page(
        _Client(scans=[DONE], diff=dict(vuoto, previous_scan_id=None)), "s2")
    assert prima["diff"]["prima"] is True
    uguale = pagina.build_scan_page(
        _Client(scans=[DONE], diff=dict(vuoto, previous_scan_id="s1")), "s2")
    assert uguale["diff"]["prima"] is False
    assert uguale["diff"]["ha_novita"] is False
    nuovo = pagina.build_scan_page(_Client(scans=[DONE], diff=dict(
        vuoto, previous_scan_id="s1", hosts_appeared=["10.0.0.5"])), "s2")
    assert nuovo["diff"]["ha_novita"] is True


def test_scansione_in_corso_niente_risultati_da_chiedere():
    corso = dict(DONE, status="RUNNING", phase="discovery")
    p = pagina.build_scan_page(_Client(scans=[corso]), "s2")
    assert p["scan"]["in_corso"] is True
    assert p["scan"]["phase_text"] == "Scoperta host e servizi (3 di 6)"
    assert p["findings"] is None and p["hosts"] is None


def test_una_parte_della_api_giu_non_rompe_il_resto():
    hosts = [{"id": "h1", "ip_address": "10.0.0.1", "classification": "known"}]
    p = pagina.build_scan_page(
        _Client(scans=[DONE], hosts=hosts, rotto={"exposure", "diff"}), "s2")
    assert p["findings"] is None and p["counts"] is None and p["diff"] is None
    assert len(p["hosts"]) == 1


def test_scansione_non_leggibile():
    p = pagina.build_scan_page(_Client(scans=[DONE], rotto={"get_scan"}), "s2")
    assert p == {"scan": None}


# --- build_overview ----------------------------------------------------------

def test_riepilogo_nessuna_scansione():
    r = pagina.build_overview(_Client(scans=[]))
    assert r == {"pagina": None, "in_corso": None, "fallita": None,
                 "error": False}


def test_riepilogo_api_giu():
    r = pagina.build_overview(_Client(rotto={"list_scans"}))
    assert r["error"] is True and r["pagina"] is None


def test_riepilogo_completata_non_leggibile_e_un_errore():
    # C'è una scansione completata ma la API non la restituisce: è un errore di
    # lettura, non "nessuna scansione completata".
    r = pagina.build_overview(_Client(scans=[DONE], rotto={"get_scan"}))
    assert r["error"] is True and r["pagina"] is None


def test_riepilogo_mostra_l_ultima_completata_e_quella_in_corso():
    corso = {"id": "s3", "project_id": "p1", "status": "RUNNING"}
    vecchia = dict(DONE, id="s1")
    r = pagina.build_overview(_Client(scans=[corso, DONE, vecchia]),
                              nomi={"p1": "recon-demo"})
    assert r["pagina"]["scan"]["id"] == "s2"
    assert r["in_corso"]["id"] == "s3"
    assert r["in_corso"]["project_name"] == "recon-demo"
    assert r["fallita"] is None


def test_riepilogo_segnala_l_ultima_fallita():
    fallita = {"id": "s3", "project_id": "p1", "status": "FAILED"}
    r = pagina.build_overview(_Client(scans=[fallita, DONE]))
    assert r["fallita"]["id"] == "s3"
    assert r["pagina"]["scan"]["id"] == "s2"


def test_una_fallita_piu_vecchia_dell_ultima_completata_non_si_segnala():
    fallita = {"id": "s1", "project_id": "p1", "status": "FAILED"}
    r = pagina.build_overview(_Client(scans=[DONE, fallita]))
    assert r["fallita"] is None


# --- labels usate dalla pagina ------------------------------------------------

def test_servizio_in_una_riga_senza_campi_vuoti():
    assert labels.service_text({"port_number": 80, "protocol": "tcp",
                                "name": "http", "product": None,
                                "version": ""}) == "80/tcp http"
