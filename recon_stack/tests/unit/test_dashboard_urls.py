# Controlla che l'indirizzo della pagina di una scansione non catturi i nomi
# dei pannelli né "start".
#
# Il pattern della pagina è /recon/scans/<id>/: con un pattern troppo largo
# ([^/]+), /recon/scans/start/ sarebbe letto come "scansione con id start".
# La pagina deve accettare solo UUID.
#
# Django non è installato sul Mac: leggiamo dal file, come testo, il valore di
# ID senza importare il modulo.

import ast
import pathlib
import re
import uuid

import pytest

URLS = (pathlib.Path(__file__).parents[2] / "dashboard" / "recon" / "scans"
        / "urls.py")


def _id_pattern():
    tree = ast.parse(URLS.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and node.targets[0].id == "ID":
            return node.value.value
    raise AssertionError("ID non definito in scans/urls.py")


def test_la_pagina_della_scansione_accetta_un_uuid():
    assert re.fullmatch(_id_pattern(), str(uuid.uuid4()))


@pytest.mark.parametrize("slug", ["overview", "scans", "start"])
def test_la_pagina_della_scansione_non_cattura_altri_nomi(slug):
    assert re.fullmatch(_id_pattern(), slug) is None
