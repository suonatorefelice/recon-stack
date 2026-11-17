# Le viste del pannello "Scansioni": elenco, pagina di una scansione e avvio.

from django.urls import reverse
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views import generic
from horizon import exceptions
from horizon import forms as horizon_forms
from horizon import tables as horizon_tables

from recon_stack.dashboard import api
from recon_stack.dashboard.recon.scans import forms as scans_forms
from recon_stack.dashboard.recon.scans import pagina
from recon_stack.dashboard.recon.scans import progetti
from recon_stack.dashboard.recon.scans import tables as scans_tables


class IndexView(horizon_tables.DataTableView):
    table_class = scans_tables.ScansTable
    template_name = "recon/scans/index.html"
    page_title = _("Scansioni")

    def get_data(self):
        try:
            scans = api.reconclient(self.request).list_scans()
        except Exception:
            exceptions.handle(self.request,
                              _("Impossibile leggere le scansioni dalla API."))
            return []
        nomi = progetti.nomi_progetti(self.request)
        return [api.wrap(pagina.scan_leggibile(s, nomi)) for s in scans]


class DetailView(generic.TemplateView):
    """La pagina di una scansione: avanzamento finché è in corso, poi i
    risultati (la stessa pagina del Riepilogo, pagina.build_scan_page)."""

    template_name = "recon/scans/detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        dati = pagina.build_scan_page(
            api.reconclient(self.request), self.kwargs["scan_id"],
            nomi=progetti.nomi_progetti(self.request),
            cerca=self.request.GET.get("name") or None)
        # Se la scansione non si legge, il template mostra il suo avviso.
        context.update(dati)
        # Ultima briciola del breadcrumb (Horizon usa page_title).
        context["page_title"] = (dati["scan"]["project_name"]
                                 if dati["scan"] else _("Scansione"))
        return context


class StartScanView(horizon_forms.ModalFormView):
    form_class = scans_forms.StartScanForm
    template_name = "recon/scans/start.html"
    submit_url = reverse_lazy("horizon:recon:scans:start")
    success_url = reverse_lazy("horizon:recon:scans:index")
    submit_label = _("Avvia")
    modal_header = _("Avvia scansione")
    page_title = _("Avvia scansione")

    def get_success_url_from_handled(self, handled):
        # Horizon chiama questo metodo col valore restituito da handle() (la
        # scansione creata): andiamo alla sua pagina, che mostra l'avanzamento
        # e poi i risultati. Senza id, l'elenco delle scansioni.
        scan_id = handled.get("id") if isinstance(handled, dict) else None
        if scan_id:
            return reverse("horizon:recon:scans:detail", args=[scan_id])
        return str(self.success_url)
