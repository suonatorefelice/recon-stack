#!/usr/bin/env bash
#
# Modifica il laboratorio per far vedere il CONFRONTO fra due scansioni:
# aggiunge al progetto recon-demo una terza VM, "recon-demo-extra" (cirros, con
# SSH in ascolto), sulla stessa rete e con lo stesso security group delle altre.
#
# Il confronto guarda cosa RISPONDE (host e servizi trovati da nmap), non le
# regole: per questo la modifica è una macchina in più, non una porta del
# security group. Nella scansione successiva il confronto mostra:
#   - un host comparso (l'IP della nuova VM);
#   - un servizio comparso (ssh, 22/tcp) su quell'host.
#
# USO (sul nodo DevStack, dopo aver caricato le credenziali admin e dopo
# setup_demo.sh):
#   source /opt/stack/devstack/openrc admin admin
#   bash demo/diff_demo.sh            # crea la VM (circa 2 minuti su ARM)
#   bash demo/diff_demo.sh rimuovi    # la cancella e torna alla demo base
#
# Anche teardown_demo.sh la cancella, insieme a tutto il progetto.

set -euo pipefail

PROJECT=recon-demo
USER_NAME=recon-demo-user
USER_PASS=recon-demo
NET=recon-demo-net
SECGROUP=recon-demo-sg
EXTRA=recon-demo-extra
IMAGE_HINT=cirros
MIN_RAM_MB=512   # come in setup_demo.sh: su ARM cirros vuole almeno 512 MB

if [[ -z "${OS_AUTH_URL:-}" ]]; then
  echo "ERRORE: carica prima le credenziali admin, es.:" >&2
  echo "  source /opt/stack/devstack/openrc admin admin" >&2
  exit 1
fi

# La VM nasce nel progetto demo: ci autentichiamo come l'utente demo.
AS_DEMO=(--os-auth-url "$OS_AUTH_URL"
         --os-project-name "$PROJECT"
         --os-username "$USER_NAME"
         --os-password "$USER_PASS"
         --os-user-domain-name "${OS_USER_DOMAIN_NAME:-Default}"
         --os-project-domain-name "${OS_PROJECT_DOMAIN_NAME:-Default}")

if [[ "${1:-}" == "rimuovi" ]]; then
  if openstack "${AS_DEMO[@]}" server show "$EXTRA" >/dev/null 2>&1; then
    openstack "${AS_DEMO[@]}" server delete --wait "$EXTRA"
    echo "Cancellata $EXTRA: la prossima scansione la vedrà sparire."
  else
    echo "$EXTRA non esiste: niente da cancellare."
  fi
  exit 0
fi

if openstack "${AS_DEMO[@]}" server show "$EXTRA" >/dev/null 2>&1; then
  echo "$EXTRA esiste già."
else
  # Stessa immagine e stesso flavor scelti da setup_demo.sh.
  IMAGE=$(openstack image list -f value -c Name | grep -i "$IMAGE_HINT" | head -1)
  FLAVOR=$(openstack flavor list -f value -c Name -c RAM \
           | awk -v min="$MIN_RAM_MB" '$2 >= min' | sort -k2 -n | head -1 | awk '{print $1}')
  echo "Creo $EXTRA (immagine $IMAGE, flavor $FLAVOR)..."
  openstack "${AS_DEMO[@]}" server create \
    --image "$IMAGE" --flavor "$FLAVOR" \
    --network "$NET" --security-group "$SECGROUP" \
    --wait "$EXTRA" >/dev/null
fi

IP=$(openstack "${AS_DEMO[@]}" server show "$EXTRA" -f value -c addresses \
     | grep -o -E "[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+" | head -1)
echo "$EXTRA è ACTIVE con IP $IP."
echo "Aspetta circa 2 minuti che cirros finisca l'avvio (SSH in ascolto),"
echo "poi lancia una nuova scansione: il confronto mostrerà $IP comparso con ssh 22/tcp."
