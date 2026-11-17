# Vista del pannello "Riepilogo", la pagina d'atterraggio: i risultati
# dell'ultima scansione completata (la stessa pagina del dettaglio di una
# scansione) e, in cima, l'eventuale scansione in corso o fallita. La logica è
# in scans/pagina.py (funzioni pure); qui solo l'aggancio a Horizon.

from django.utils.translation import gettext_lazy as _
from django.views import generic

from recon_stack.dashboard import api
from recon_stack.dashboard.recon.scans import pagina
from recon_stack.dashboard.recon.scans import progetti


class IndexView(generic.TemplateView):
    template_name = "recon/overview/index.html"
    page_title = _("Riepilogo")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(pagina.build_overview(
            api.reconclient(self.request),
            nomi=progetti.nomi_progetti(self.request),
            cerca=self.request.GET.get("name") or None))
        # Breadcrumb: Horizon legge page_title dal contesto, e
        # generic.TemplateView non ce lo mette da sé.
        context["page_title"] = self.page_title
        return context
