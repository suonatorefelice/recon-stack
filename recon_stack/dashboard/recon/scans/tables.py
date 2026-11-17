# La tabella delle scansioni (storico) e l'azione "Avvia scansione". Le righe
# arrivano già leggibili (pagina.scan_leggibile): nome del progetto, stato e
# date in italiano.

from django.utils.translation import gettext_lazy as _
from horizon import tables

from recon_stack.dashboard import api
from recon_stack.dashboard.recon import labels
from recon_stack.dashboard.recon.scans import pagina
from recon_stack.dashboard.recon.scans import progetti


# Stato grezzo -> etichetta italiana (per la colonna Stato).
STATUS_DISPLAY = tuple(labels.STATUS_LABELS.items())
# Stati finali per Horizon (confronta in minuscolo): True = riuscito, False =
# finito con errore. Gli stati NON elencati (PENDING, RUNNING) sono "in
# transito": Horizon ri-sonda da sola la riga finché non diventano finali,
# aggiornando stato e fase senza ricaricare:
# lo fa la tabella con status=True e la UpdateRow (Meta.row_class), che a ogni
# giro rilegge la scansione da GET /v1/scans/<id>.
STATUS_CHOICES = (
    ("done", True),
    ("failed", False),
)


class StartScan(tables.LinkAction):
    """Pulsante che apre il modulo per avviare una nuova scansione."""

    name = "start"
    verbose_name = _("Avvia scansione")
    url = "horizon:recon:scans:start"
    classes = ("ajax-modal", "btn-primary")   # modale, pulsante in evidenza
    icon = "plus"
    # Niente policy_rules: l'intera dashboard è riservata agli admin
    # (permissions in dashboard.py) e la API ricontrolla il ruolo.


class UpdateRow(tables.Row):
    """Rilegge una scansione dalla API: con ajax=True Horizon ri-sonda da sola le
    righe non finali, così stato e fase avanzano senza ricaricare la pagina."""

    ajax = True

    def get_data(self, request, scan_id):
        scan = api.reconclient(request).get_scan(scan_id)
        return api.wrap(pagina.scan_leggibile(
            scan, progetti.nomi_progetti(request)))


class ScansTable(tables.DataTable):
    # Il nome del progetto è il collegamento alla pagina della scansione.
    project_name = tables.Column("project_name", verbose_name=_("Progetto"),
                                 link="horizon:recon:scans:detail")
    # Valore grezzo per lo stato (serve all'auto-refresh e all'icona), mostrato
    # in italiano con display_choices.
    status = tables.Column("status", verbose_name=_("Stato"),
                           status=True,
                           status_choices=STATUS_CHOICES,
                           display_choices=STATUS_DISPLAY)
    phase = tables.Column("phase_text", verbose_name=_("Avanzamento"),
                          empty_value="")
    created = tables.Column("created_h", verbose_name=_("Data"))
    trigger = tables.Column("trigger_it", verbose_name=_("Origine"))

    class Meta(object):
        name = "scans"
        verbose_name = _("Scansioni")
        table_actions = (StartScan,)
        row_class = UpdateRow
        status_columns = ("status",)
