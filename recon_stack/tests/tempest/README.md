# Test tempest di Recon-Stack

Questi test provano il servizio su un DevStack vero, dall'esterno, via API REST.
**Non girano sul Mac**: hanno bisogno di tempest e di OpenStack. I test
unitari, che non richiedono OpenStack, stanno invece in `recon_stack/tests/unit`
e si eseguono con `tox -e py3`.

## Come si eseguono (sul nodo DevStack)

1. Installa il plugin Recon-Stack con DevStack (`enable_plugin recon-stack ...`)
   e crea il progetto demo:

   ```
   source /opt/stack/devstack/openrc admin admin
   bash demo/setup_demo.sh
   ```

2. Usa il tempest dell'ambiente Python di DevStack, `/opt/stack/data/venv`:
   lì il plugin ha installato `recon_stack`, quindi tempest lo scopre da solo
   (entry point `tempest.test_plugins` in `setup.cfg`). Il comando `tempest`
   non è nel PATH dell'utente `stack`, e il tempest in
   `/opt/stack/tempest/.tox/tempest` è un ambiente separato che non vede il
   plugin: serve il percorso completo. Verifica:

   ```
   cd /opt/stack/tempest
   /opt/stack/data/venv/bin/tempest list-plugins   # deve comparire "recon_tests"
   ```

3. Esegui i test di Recon-Stack:

   ```
   /opt/stack/data/venv/bin/tempest run --regex recon_stack.tests.tempest
   ```

## Opzioni

Nella sezione `[recon]` di `tempest.conf`:

- `enabled` (default `true`): se eseguire i test.
- `demo_project` (default `recon-demo`): il progetto da scansionare.
- `scan_timeout` (default `300`): secondi massimi di attesa perché una scansione
  finisca.

## Cosa prova

`test_scansione_completa_del_progetto_demo` ripercorre tutto il flusso: chiede
una scansione del progetto demo via `POST /v1/scans`, aspetta che lo scanner la
porti a `DONE`, poi controlla che ci siano host e almeno una segnalazione di
esposizione (il progetto demo contiene regole volutamente sbagliate, che devono
essere segnalate).
