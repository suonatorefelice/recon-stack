# La dashboard "Recon-Stack" dentro Horizon: una voce di menu che
# raggruppa i pannelli, riservata agli admin come la API /v1.

import horizon
from django.utils.translation import gettext_lazy as _


class Recon(horizon.Dashboard):
    name = _("Recon-Stack")
    slug = "recon"
    # Pannelli nell'ordine del menu (ogni nome è una sottocartella con panel.py):
    # due sole voci. "overview" (Riepilogo) è la pagina d'atterraggio e mostra i
    # risultati dell'ultima scansione; "scans" è lo storico. Host e servizi
    # stanno dentro la pagina dei risultati, non in pannelli a parte.
    panels = ("overview", "scans")
    default_panel = "overview"
    permissions = ("openstack.roles.admin",)  # solo admin


horizon.register(Recon)
