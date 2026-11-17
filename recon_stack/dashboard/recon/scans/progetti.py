# Scelta dei progetti da mostrare nel menu "Avvia scansione": le scansioni
# girano solo sul progetto demo, quindi filtriamo l'elenco di Keystone tenendo i
# soli progetti "scansionabili". Logica pura (niente Horizon/Django): il form
# la richiama con l'elenco e i nomi consentiti.

# Progetti scansionabili di default, sovrascrivibili da RECON_SCANNABLE_PROJECTS.
PROGETTI_SCANSIONABILI_DEFAULT = ("recon-demo",)


def scelte_menu(progetti, consentiti=PROGETTI_SCANSIONABILI_DEFAULT):
    """Dai progetti di Keystone ricava le voci (id, nome) del menu.

    Tiene solo quelli col nome fra i `consentiti`; se nessuno combacia ripiega su
    tutti (meglio un menu completo che vuoto). `progetti` hanno `.id` e `.name`.
    """
    consentiti = set(consentiti)
    tutte = [(p.id, getattr(p, "name", p.id)) for p in progetti]
    filtrate = [voce for voce in tutte if voce[1] in consentiti]
    return filtrate or tutte


def nomi_progetti(request):
    """{id progetto: nome} da Keystone, per mostrare "recon-demo" invece di un
    UUID. Import pigro (Horizon non c'è sul Mac); se Keystone non risponde
    restituisce {} e le pagine mostrano l'id accorciato."""
    try:
        from openstack_dashboard.api import keystone
        progetti, _altri = keystone.tenant_list(request)
        return {p.id: getattr(p, "name", p.id) for p in progetti}
    except Exception:
        return {}
