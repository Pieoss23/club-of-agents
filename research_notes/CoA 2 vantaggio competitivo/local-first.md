# Alternative local-first e MUXI

## Quali sistemi sono realmente local-first?

### Takeaway
MUXI, OpenHands e Agent Zero possono tutti funzionare su infrastruttura locale, ma con profili diversi: MUXI è un application server multi-tenant, OpenHands è soprattutto un ambiente per agenti software, Agent Zero un assistente autonomo Docker-first. CoA non può quindi usare “local-first” o “Ollama” come unicità; può differenziarsi sul runtime minimale, repository-native e deny-by-default.

### Cited Findings
- MUXI si presenta come application server open source, self-hosted e LLM-agnostic, con agenti dichiarati in YAML, server/runtime separati e SDK; supporta deployment locale e di produzione. — [MUXI Documentation](https://muxi.org/docs)
- Il runtime MUXI è Python/FastAPI distribuito come immagine SIF Linux; su Windows e macOS la documentazione architetturale indica l’esecuzione via Docker. — [MUXI Architecture](https://muxi.org/docs/concepts/architecture)
- I requisiti dichiarati per MUXI sono almeno 2 core, 2 GB RAM e 10 GB disco, con 4+ core, 8 GB RAM e 50 GB SSD raccomandati; questi valori descrivono l’infrastruttura, non la memoria aggiuntiva necessaria al modello locale scelto. — [MUXI Installation](https://muxi.org/docs/installation/)
- OpenHands Agent Canvas permette backend locale diretto, Docker, VM o cloud e accetta provider locali/OpenAI-compatible come Ollama e LM Studio; l’installazione locale normale richiede Node.js 24+, npm e un percorso di accesso al modello, mentre la modalità sandbox usa Docker. — [OpenHands Agent Canvas](https://github.com/OpenHands/docs/blob/main/openhands/usage/agent-canvas/overview.mdx)
- OpenHands avverte che l’istanza locale è pensata per un singolo utente e non offre nativamente autenticazione, isolamento o scalabilità multi-tenant. — [OpenHands README](https://github.com/OpenHands/OpenHands/blob/main/README.md)
- Agent Zero raccomanda un container Docker e può collegare terminale, file e browser locali tramite A0 CLI; supporta MCP e A2A e dispone di memoria ibrida FAISS. — [Agent Zero](https://www.agent-zero.ai/p/a0/)
- Agent Zero documenta Ollama via `host.docker.internal:11434`, raccomanda modelli 1B–7B per la maggior parte degli utenti e avverte che i modelli locali possono essere più lenti e meno adatti a task complessi rispetto alle API cloud. — [Agent Zero Get Started](https://test.agent-zero.ai/p/docs/get-started)
- `orchestmux` è local-first in un senso diverso: usa tmux e CLI agentiche già installate, conserva lo stato in SQLite e rende visibili i terminal pane; non fornisce accesso ai modelli e dipende da Claude Code come coordinatore. — [orchestmux README](https://github.com/layl-labs/orchestmux)

### Inferences
- CoA dovrebbe evitare la promessa generica “i dati restano locali”: è vera solo quando tutti i provider e tool selezionati sono locali. La run deve registrare provider e endpoint effettivi.
- Su Windows 11, un percorso Python + Ollama diretto senza Docker/SIF è una differenza concreta di complessità operativa rispetto a MUXI, OpenHands sandboxed e Agent Zero.
- La forza iniziale di CoA non è l’autonomia generale: è un control plane piccolo e ispezionabile per missioni testuali bounded, eseguibile su hardware consumer senza servizi ausiliari.

### Gaps
- Le fonti ufficiali non pubblicano benchmark comparabili di latenza o qualità sui medesimi modelli 7B/8B e sul medesimo hardware Windows.
- Non è verificabile dalle sole pagine prodotto quanto spesso le modalità locali dei concorrenti raggiungano la qualità dichiarata con 8 GB di VRAM.

## Come persistono stato, memoria, tracce e artefatti?

### Takeaway
Persistenza e osservabilità sono già caratteristiche mature dei concorrenti. La differenza difendibile di CoA è la persistenza esplicita, human-readable e versionabile nel filesystem della repository, non l’esistenza della memoria in sé.

### Cited Findings
- OpenHands salva ogni conversazione in una directory con `base_state.json` ed eventi numerati individualmente; persiste configurazione agente, stato di esecuzione, tool output, metriche, workspace, skill, segreti e stato custom. — [OpenHands Persistence](https://docs.openhands.dev/sdk/guides/convo-persistence)
- Agent Zero conserva configurazioni, progetti, memoria, knowledge base, strumenti, prompt e impostazioni; per sopravvivere alla ricreazione del container raccomanda backup oppure un volume host montato su `/a0/usr`. — [Agent Zero Get Started](https://test.agent-zero.ai/p/docs/get-started)
- MUXI dichiara una memoria event-sourced a strati: buffer, working memory, user synopsis e persistenza; usa SQLite per single-user e PostgreSQL per multi-tenancy, con scope, eventi immutabili, provenance, rebuild e selective forgetting. — [MUXI FAQ](https://muxi.org/docs/faq)
- MUXI dichiara centinaia di eventi tipizzati e export verso sistemi come OpenTelemetry, Datadog, Elastic e Splunk. — [MUXI FAQ](https://muxi.org/docs/faq)
- MUXI conserva artefatti CLI sotto `~/.muxi/cli/artifacts/` e li gestisce per formation. — [MUXI Changelog](https://muxi.org/docs/changelog)
- MUXI usa un file `MUXI.md` come Captain's Log persistente che influenza l’orchestratore e gli agenti nelle richieste successive; il self-tuning è abilitato di default ma configurabile. — [MUXI Self-Tuning](https://muxi.org/docs/concepts/self-tuning)

### Inferences
- CoA deve distinguere chiaramente log append-only, snapshot ricostruibili, memoria agente e risultato finale; un unico `events.jsonl` non basta per recovery robusto.
- File JSON/JSONL/Markdown sotto `.clubs/swarm/runs/<run-id>/` danno un vantaggio di audit locale immediato rispetto a database e servizi, purché siano atomici, versionati e correlati.
- CoA non dovrebbe introdurre vector DB nel primo incremento: aumenterebbe il footprint e replicherebbe MUXI/Agent Zero senza un beneficio dimostrato per run brevi.

### Gaps
- Non è disponibile un confronto indipendente tra completezza delle tracce, possibilità di replay e stabilità dei formati persistiti di MUXI, OpenHands e Agent Zero.
- Le garanzie di compatibilità futura dei formati event-sourced dei concorrenti non sono quantificate nelle fonti consultate.

## “Multiplexity” identifica un concorrente specifico?

### Takeaway
Il candidato quasi certo è MUXI, acronimo di “Multiplexed eXtensible Intelligence”. Nel 2026 non è più solo un whitepaper: è un application server self-hosted con orchestratore Overlord, memoria, MCP/A2A, Ollama e controlli enterprise.

### Cited Findings
- Il whitepaper originale espande MUXI come “Multiplexed eXtensible Intelligence” e descrive routing multi-agente, memoria persistente, MCP, A2A e osservabilità. — [MUXI Whitepaper](https://github.com/ranaroussi/muxi/blob/main/WHITEPAPER.md)
- Il repository originale `ranaroussi/muxi` è stato archiviato il 14 luglio 2026 e rimanda alla nuova organizzazione `muxi-ai` e a muxi.org. — [Archived MUXI repository](https://github.com/ranaroussi/muxi)
- La versione corrente usa un pattern Overlord: analizza richieste, seleziona agenti, coordina workflow multi-step e sintetizza la risposta. — [MUXI Orchestration](https://muxi.org/docs/deep-dives/how-orchestration-works)
- MUXI supporta Ollama, llama.cpp e provider OpenAI-compatible; consente modelli diversi per agenti diversi e fallback gerarchici. — [MUXI LLM Providers](https://muxi.org/docs/concepts/llm-providers)
- La licenza corrente dichiarata è Elastic License 2.0 per server/runtime e Apache 2.0 per CLI, SDK e formations; l’uso self-hosted e commerciale è consentito, ma non la rivendita di MUXI come servizio ospitato. — [MUXI FAQ](https://muxi.org/docs/faq)

### Inferences
- CoA non deve posizionarsi come “MUXI più piccolo” né competere subito su multi-tenancy, registry, SDK multipiattaforma, RAG o centinaia di eventi.
- Il confronto utile è di filosofia: MUXI è infrastruttura applicativa general-purpose; CoA può essere un kernel locale repository-native per lavoro governato, riproducibile e testabile.
- La compatibilità futura MCP/A2A è necessaria per non diventare un’isola, ma non è una differenziazione perché MUXI e Agent Zero la offrono già.

### Gaps
- Il termine digitato dall’utente potrebbe riferirsi genericamente a “multi-agent multiplicity”; non è stata trovata un’altra piattaforma autorevole chiamata esattamente “Multiplexity” con aderenza comparabile.
- Le ampie dichiarazioni prestazionali del whitepaper MUXI non sono state considerate prove indipendenti.

## Quali sono limiti e assunzioni dei modelli locali?

### Takeaway
Tutti i sistemi possono collegarsi a modelli locali, ma nessun framework elimina i limiti di qualità, contesto, RAM/VRAM e tool-calling del modello. CoA deve trattare il modello locale come risorsa fallibile, serializzare l’inferenza su 8 GB e rendere configurabili timeout e budget.

### Cited Findings
- MUXI raccomanda di provare i prompt reali su modelli diversi perché le prestazioni variano significativamente per task; supporta Ollama e llama.cpp ma non promette equivalenza qualitativa fra modelli. — [MUXI LLM Providers](https://muxi.org/docs/concepts/llm-providers)
- Agent Zero avverte che un modello che si carica correttamente deve comunque essere capace di svolgere il task e che memoria e velocità dipendono dall’hardware. — [Agent Zero Installation](https://test.agent-zero.ai/p/docs/get-started)
- OpenHands separa backend di esecuzione e accesso al modello: un modello locale è una delle opzioni, non una garanzia che gli agenti software funzionino bene. — [OpenHands Agent Canvas](https://github.com/OpenHands/docs/blob/main/openhands/usage/agent-canvas/overview.mdx)
- MUXI richiede inoltre un modello di embedding locale o remoto per la memoria semantica; le immagini ufficiali pre-riscaldano un modello Nomic locale e creano storage per dimensioni diverse. — [MUXI Memory](https://muxi.org/docs/reference/memory)

### Inferences
- Per RTX 4060 Ti 8 GB, CoA dovrebbe iniziare con una singola chiamata Ollama alla volta e un solo modello 7B/8B già installato, evitando caricamenti concorrenti e dipendenze da embedding.
- Output JSON strutturato, piani piccoli e contesto selettivo sono più importanti del numero di agenti: moltiplicare agenti moltiplica token, latenza e occasioni di errore.
- Il kernel deve rifiutare piani non validi senza permettere al modello di aggirare policy; un secondo tentativo di riparazione deve essere limitato e tracciato.

### Gaps
- Le documentazioni ufficiali non forniscono profili specifici per RTX 4060 Ti 8 GB con `qwen3:8b`.
- Non sono disponibili misure primarie comparabili sull’affidabilità del JSON strutturato o del planning multi-agente con modelli locali 7B/8B.

## Dove CoA può differenziarsi credibilmente?

### Takeaway
La nicchia difendibile è “governed local orchestration for repositories”: un kernel deterministico piccolo, niente database o daemon, stato leggibile in Git, contratti espliciti, DAG validato, budget hardware e separazione rigorosa tra giudizio LLM ed evidenza. È una promessa più stretta di MUXI/OpenHands/Agent Zero, ma più verificabile.

### Cited Findings
- MUXI copre già orchestrazione dinamica, memoria event-sourced, provenance, multi-tenancy, osservabilità, Ollama, MCP, A2A, circuit breaker, RBAC e deployment; queste caratteristiche non possono essere rivendicate come uniche da CoA. — [What is MUXI?](https://muxi.org/docs/what-is-muxi)
- OpenHands offre già workspace locali, persistenza a eventi, tool terminal/file editor e configurazione MCP. — [OpenHands Persistence](https://docs.openhands.dev/sdk/guides/convo-persistence)
- Agent Zero offre già team multi-agente, memoria, progetti isolati, Git, MCP/A2A e sandbox Docker. — [Agent Zero](https://www.agent-zero.ai/p/a0/)
- `orchestmux` rende già l’esecuzione multi-CLI locale, visibile e interrompibile, con report persistenti e failure espliciti. — [orchestmux README](https://github.com/layl-labs/orchestmux)

### Inferences
- Differenziatori proposti per CoA 2.0:
  - **Repository-native:** missione, piano, task, memoria, valutazioni ed eventi sono file portabili, diffabili e archiviabili insieme al progetto.
  - **Kernel over prompts:** il modello propone; Python valida DAG, transizioni, permessi, budget, timeout e concorrenza.
  - **Evidence boundary:** valutazione LLM e fatti verificati dal kernel sono tipi e file distinti; “approved” non significa “tested”.
  - **Deny by absence:** la prima slice non possiede shell, browser, editor o MCP; nessun prompt può abilitarli.
  - **Consumer-hardware profile:** concorrenza inferenziale 1, modello Ollama unico e contesto dipendente dal DAG per Windows workstation con 8 GB VRAM.
  - **No service tax:** nessun server, container, vector DB, account o registry richiesto per una run locale.
  - **Governance as product:** Master Contract, AGENTS.md, task JSON, ownership e audit sono parte del runtime operativo, non documentazione accessoria.
- Il messaggio commerciale dovrebbe essere “small, inspectable and governed by construction”, non “più autonomo” o “più completo”.
- Una futura integrazione MCP dovrebbe essere introdotta dietro capability e policy esplicite, preservando la modalità tool-less come baseline di sicurezza.

### Gaps
- Il vantaggio deve essere provato con benchmark riproducibili: tasso di piani rifiutati correttamente, recovery, completezza audit, consumo token/tempo e qualità rispetto a single-prompt e almeno un concorrente.
- CoA non ha ancora multi-tenancy, resume completo, UI, registry, RAG, tool sandbox o protocolli interoperabili; presentare questi elementi come presenti sarebbe scorretto.
