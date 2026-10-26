# Architettura

Chi fa cosa, dove passano i confini e in che ordine avvengono le cose.

## Componenti

| Componente | Responsabilità | Non fa |
| --- | --- | --- |
| `recon-api` (il server unico) | un solo processo uwsgi sulla porta 5238, utente di servizio **non privilegiato**: verifica il token con Keystone, serve la API REST `/v1`, esegue le scansioni in un thread in background; se configurato, le ripete con uno scheduler interno (APScheduler, spento di default) | non serve HTML di dashboard; non accetta comandi arbitrari; non entra da sé nelle namespace (lo fa privsep) |
| demone privsep | figlio **privilegiato** del server: esegue come root le sole funzioni dichiarate (entrare nella network namespace e lanciare nmap), su richiesta del server via un socket Unix privato | non è un servizio a sé da avviare; non accetta comandi arbitrari, solo quelle funzioni con argomenti controllati |
| plugin Horizon | la dashboard web: pannelli Django aggiunti a Horizon che chiamano la API `/v1` col token dell'utente; due voci: **Riepilogo**, la pagina d'atterraggio con i risultati dell'ultima scansione, e **Scansioni**, lo storico; i risultati (segnalazioni, host con i loro servizi, confronto con la precedente) sono una pagina sola, uguale nelle due voci, con etichette italiane e badge colorati | non legge il database: i dati arrivano sempre dalla API (da Keystone legge solo l'elenco dei progetti, per il menu "Avvia scansione" e per mostrarne i nomi); la traduzione e l'aggregazione sono solo presentazione (moduli `labels` e `scans/pagina`) |
| database MySQL | archivio privato del server: scansioni (richieste e log), host, servizi e segnalazioni, con lo storico | non è la verità sulle risorse: lo è OpenStack |

```mermaid
flowchart LR
    U(["Admin<br/>(browser)"])

    subgraph NODO["Nodo DevStack"]
        H["Horizon<br/>+ plugin Recon-Stack"]
        subgraph SRV["recon-api :5238 · utente non privilegiato"]
            direction TB
            API["API REST /v1<br/>solo admin · limite di frequenza"]
            T["Scansione in background<br/>inventario → perimetro → discovery<br/>→ salvataggio → vista esterna → segnalazioni"]
            S["Scheduler<br/>(spento di default)"]
            API -->|avvia| T
            S -.->|"se configurato, avvia"| T
        end
        P["Demone privsep · root<br/>solo funzioni dichiarate<br/>input validati"]
        DB[("MySQL<br/>scansioni · host<br/>servizi · segnalazioni")]
    end

    subgraph OS["Servizi OpenStack"]
        K["Keystone<br/>identità e token"]
        NN["Nova e Neutron<br/>VM · porte · subnet<br/>floating IP · security group"]
    end

    subgraph RETE["Reti del progetto"]
        NS["Namespace ovnmeta<br/>(vista interna)"]
        FIP["Floating IP<br/>(vista esterna)"]
        VM["VM del progetto"]
        NS --> VM
        FIP --> VM
    end

    U -->|"1 · login e pagine"| H
    H -->|"2 · chiamate /v1 col token"| API
    API -->|"3 · valida il token"| K
    API -->|"4 · registra la richiesta"| DB
    T -->|"5 · legge (sola lettura)"| NN
    T -->|"6 · chiede nmap"| P
    P -->|"7a · nmap nella namespace"| NS
    P -->|"7b · nmap sui floating IP"| FIP
    T -->|"8 · salva i risultati"| DB
```

Le frecce numerate seguono l'ordine di una scansione; i riquadri indicano dove
gira ogni componente. Il server non ha privilegi: le sole operazioni da root
(entrare nella namespace e lanciare nmap) le esegue il demone privsep.

## Confini

- **Il servizio legge soltanto da OpenStack.** Nova e Neutron vengono interrogati per l'inventario e per il perimetro, mai modificati: nessuna VM, porta o regola di firewall viene creata o cambiata.
- **Si scansiona solo il perimetro.** I bersagli interni sono generati dal perimetro, calcolato dalle subnet del progetto in Neutron; la sua dimensione massima la impone Recon-Stack (`[scanner] max_perimeter_addresses`); l'ultima barriera prima di nmap è nel confine privsep, dove ogni bersaglio viene validato come IP valido e la namespace deve essere `ovnmeta-<uuid>`.
- **I privilegi restano confinati in privsep.** Il server è non privilegiato; le operazioni che richiedono root — entrare in una network namespace di Neutron per la vista interna — le esegue il demone privsep, con un insieme chiuso di funzioni. Dare le sole capability al server (senza privsep) è stato provato dal vivo e scartato: non bastano per `ip netns exec` su OVN. **Limite noto:** su DevStack l'utente `stack` ha `sudo NOPASSWD:ALL`, quindi privsep riduce la superficie d'attacco ma non è un confine rigido contro la compromissione totale del server; il suo valore è tenere i comandi root dietro funzioni tipizzate con input validati. rootwrap è stato valutato e non adottato.
- **L'identità viene da Keystone.** Chi ha chiesto una scansione lo dice il token validato, non un campo della richiesta. Tutto `/v1` è riservato agli admin: un unico hook `before_request` autorizza ogni rotta prima di eseguirla, così un rifiuto (401/403) non scrive nulla nel database; `/health` resta pubblico.

## Sequenza di una scansione

```mermaid
sequenceDiagram
    autonumber
    actor A as Admin (Horizon)
    participant API as recon-api<br/>(non privilegiato)
    participant DB as MySQL
    participant OS as Nova / Neutron
    participant P as privsep<br/>(root)

    rect rgba(59, 130, 246, 0.12)
    Note over A,API: Fase 1 · Richiesta (risposta immediata)
    A->>API: POST /v1/scans {project_id}
    Note right of API: token valido? ruolo admin?<br/>project_id presente? il progetto esiste?<br/>limite di frequenza?
    alt richiesta rifiutata
        API-->>A: 400 / 401 / 403 / 404 / 429 (nulla scritto nel database)
    else richiesta accettata
        API->>DB: scansione PENDING
        API-->>A: 202 Accepted con l'id della scansione
    end
    end

    rect rgba(34, 197, 94, 0.12)
    Note over API,P: Fase 2 · Esecuzione (thread in background)
    API->>DB: stato RUNNING
    API->>OS: inventario e perimetro (sola lettura)
    OS-->>API: VM, porte, subnet, floating IP, regole
    API->>P: nmap nella namespace ovnmeta (vista interna)
    P-->>API: host e servizi
    API->>DB: salva host e servizi interni
    API->>P: nmap sui floating IP (vista esterna)
    P-->>API: servizi esposti
    Note right of API: confronto servizi e<br/>security group: segnalazioni
    alt tutto ok
        API->>DB: servizi esterni, segnalazioni, stato DONE
    else errore in una fase
        API->>DB: stato FAILED con il motivo (fase azzerata)
    end
    end

    rect rgba(249, 115, 22, 0.12)
    Note over A,DB: Fase 3 · Lettura dei risultati (polling)
    loop finché lo stato non è DONE o FAILED
        A->>API: GET /v1/scans/{id}
        API->>DB: legge
        API-->>A: stato, fase corrente, riepilogo
    end
    end
```

Il confronto con la scansione precedente (`GET /v1/scans/{id}/diff`) si calcola quando viene chiesto.

Se attivate in configurazione, le scansioni periodiche seguono la fase 2 del diagramma: è lo scheduler interno (APScheduler) a creare la richiesta, a nome del servizio.

Stati di una scansione: `PENDING` (richiesta registrata), `RUNNING` (in corso), `DONE` (completata), `FAILED` (interrotta da un errore, con il motivo). Una richiesta senza ruolo admin, o troppo ravvicinata, viene fermata prima di scrivere nel database (401/403/429); il log del servizio registra le richieste troppo ravvicinate (429). Il database contiene quindi solo scansioni vere.

## Dati conservati

| Tabella | Contenuto |
| --- | --- |
| `scans` | una riga per scansione: progetto, chi l'ha chiesta, quando, perimetro effettivo, stato, motivo dell'eventuale errore |
| `hosts` | gli host visti in una scansione: IP, rete, VM associata se c'è, classificazione (censito, sconosciuto, assente) |
| `services` | i servizi visti su un host in una scansione: porta, protocollo, nome, prodotto, versione, vista (interna o esterna) |
| `exposure_findings` | le segnalazioni di esposizione di una scansione: tipo, gravità, indirizzo e porta, e la spiegazione in italiano (tipi in `recon_stack/vocab.py`: regola inutile, servizio latente, esposto a chiunque, porta senza port security, host sconosciuto esposto, floating IP sprecato, raggiungibile da fuori, visto solo da fuori) |

Ogni scansione conserva i propri risultati: il catalogo è l'ultima scansione completata, lo storico sono le precedenti, il diff è il confronto fra due scansioni dello stesso progetto.

## Installazione

Il servizio si installa come plugin DevStack:

| Fase di `stack.sh` | Cosa fa il plugin |
| --- | --- |
| `stack install` | installa il pacchetto Python e le dipendenze di sistema (nmap) |
| `stack post-config` | scrive `/etc/recon-stack/recon-stack.conf`, crea il database e lo schema (le tabelle, dai modelli), crea l'utente di servizio, registra il servizio `recon-stack` (tipo `recon`) e l'endpoint in Keystone |
| `stack post-config` (privsep) | configura il comando `helper_command` di privsep e la regola sudoers che permette al servizio di avviarlo come root |
| `stack post-config` (dashboard) | solo se Horizon è attivo: copia il file "enabled" del plugin in Horizon, raccoglie e comprime i file statici (`collectstatic`, `compress`) e riavvia Apache |
| `stack extra` | avvia solo `recon-api` (uwsgi sulla porta 5238); il demone privsep lo avvia da sé alla prima scansione |
| `unstack` | ferma l'unico processo |
| `clean` | rimuove configurazione, dati e il plugin da Horizon |

## Verifiche su DevStack

Prove eseguite su DevStack (Ubuntu 24.04 aarch64 in VMware Fusion su Mac M1 Pro, driver di rete OVN), con il progetto creato da `demo/setup_demo.sh`.

- **Namespace**: con OVN c'è una namespace `ovnmeta-<id rete>` per ogni rete con VM, e da lì la scansione raggiunge le VM del progetto. Verificato.
- **Vista esterna**: dalla namespace radice del nodo il floating IP è raggiungibile e la porta 22 risponde. Verificato.
- **ARP e OVN**: nella stessa rete nmap, di norma, decide se un host è acceso con una richiesta ARP. OVN però risponde alle richieste ARP al posto delle VM, perché ne conosce già gli indirizzi: una VM spenta sembrerebbe accesa. La scoperta degli host usa quindi `--disable-arp-ping` (sonde ICMP e TCP, a cui risponde solo la VM vera). Limite accettato: una VM accesa il cui security group scarta tutte le sonde risulta assente.
- **Security group e vista interna**: il security group filtra anche il traffico che parte dalla namespace. Un servizio di prova sulla 9090, non permessa, risulta `filtered`; con una regola verso il solo indirizzo della namespace (`10.10.10.2/32`) risulta `open`. Lo scanner vede quindi solo ciò che il security group lascia passare: i servizi latenti si vedono solo con la regola dello scanner.
- **Host sconosciuto**: un secondo indirizzo (`10.10.10.250`) aggiunto dentro una VM con la port security disattivata, quindi senza porta Neutron, viene trovato e classificato `unknown`. Verificato.
- **Port security disattivata**: una VM senza port security non ha security group, quindi è esposta a tutta la rete: produce la segnalazione `no_port_security`, non un "servizio latente". Verificato.
- **Test tempest**: `tempest run --regex recon_stack.tests.tempest` passa (scansione chiesta via API, eseguita dal server, host e segnalazioni presenti).

