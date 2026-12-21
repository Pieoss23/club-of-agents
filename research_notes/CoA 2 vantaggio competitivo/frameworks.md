# Panorama dei framework multi agente

Ricerca svolta il 21 dicembre 2026, privilegiando documentazione primaria e mantenuta.

## Quali capacità sono kernel deterministico e quali convenzioni LLM?

### Takeaway
I concorrenti maturi combinano già agenti LLM con control plane deterministici: grafi, checkpoint, guardrail, middleware e limiti non sono una novità difendibile per CoA. La distinzione utile è più stretta: CoA può rendere piano e giudizi proposte non autorevoli, mentre un kernel locale valida DAG, transizioni, budget ed evidenze e conserva gli artefatti in un formato ispezionabile senza servizi esterni.

### Cited Findings
- LangGraph si presenta esplicitamente come runtime low-level per workflow stateful: grafi di stato condiviso, nodi ed edge possono combinare passi deterministici e model-driven; supporta durable execution, streaming, human-in-the-loop, persistence e memory senza imporre una specifica architettura di agenti — [LangGraph overview](https://langchain-ai.github.io/langgraph/).
- La Graph API di LangGraph offre routing statico e dinamico, fan-out con `Send`, resume con `Command`, checkpoint per super-step e task i cui risultati completati possono essere riusati dopo un resume — [LangGraph Graph API](https://langchain-ai.github.io/langgraph/how-tos/multi-agent-network/).
- Microsoft Agent Framework, successore dichiarato di AutoGen e Semantic Kernel, usa workflow tipizzati e graph-based per controllare esplicitamente l'ordine di esecuzione; distingue agenti per lavoro aperto da workflow per processi a passi definiti — [Microsoft Agent Framework overview](https://learn.microsoft.com/en-us/agent-framework/overview/).
- Microsoft documenta checkpoint a fine super-step contenenti stato degli executor, messaggi pendenti, request/response e shared state; offre storage in-memory, filesystem locale e Cosmos DB — [Microsoft workflow checkpoints](https://learn.microsoft.com/en-us/agent-framework/tutorials/workflows/checkpointing-and-resuming).
- Google ADK dichiara che i workflow agent paralleli sono controllati dal runtime, non dal modello; i branch condividono session state ma non la conversation history e l'ordine degli eventi concorrenti non è deterministico — [Google ADK ParallelAgent](https://github.com/google/adk-docs/blob/main/docs/agents/workflow-agents/parallel-agents.md).
- Google ADK offre agenti/workflow sequenziali, paralleli e loop; la documentazione raccomanda un `max_iterations` per evitare loop senza uscita, sebbene queste classi siano in migrazione verso workflow graph-based — [Google ADK multi-agent reference](https://github.com/google/adk-python/blob/main/.agents/skills/adk-agent-builder/references/multi-agent.md).
- CrewAI separa Flows strutturati da Crews autonome: i Flow definiscono state, conditionals, loop e branch, mentre il processo gerarchico affida a un manager LLM pianificazione, delega e validazione — [CrewAI production architecture](https://docs.crewai.com/v1.15.53/en/concepts/production-architecture); [CrewAI processes](https://docs.crewai.com/v1.15.51/en/concepts/processes).
- CrewAI espone limiti `max_iterations` e `max_requests_per_minute`, planning a livello agent o crew e controllo esplicito della delega — [CrewAI hierarchical process](https://docs.crewai.com/v1.10.1/en/learn/hierarchical-process); [CrewAI planning](https://docs.crewai.com/v1.15.53/en/concepts/planning).
- OpenAI Agents SDK fornisce loop agentico, handoff, agents-as-tools, guardrail, session e tracing; i guardrail bloccanti possono impedire l'avvio di un modello costoso, ma i guardrail in parallelo possono scattare dopo che l'inferenza è già iniziata — [OpenAI building agents](https://developers.openai.com/tracks/building-agents); [OpenAI guardrails](https://openai.github.io/openai-agents-python/guardrails/).

### Inferences
- CoA non deve posizionarsi come “il framework con DAG/persistence/guardrail”: LangGraph, Microsoft Agent Framework, Google ADK e CrewAI hanno già primitive più ampie e spesso più mature.
- La vertical slice CoA può differenziarsi con una semantica di autorità molto esplicita: il modello propone piano e valutazione; il kernel accetta solo strutture validate e registra separatamente osservazioni del kernel, output LLM e prove verificabili.
- Un DAG generato dinamicamente ma convalidato prima dell'esecuzione occupa uno spazio intermedio utile tra crew gerarchiche model-driven e grafi definiti dallo sviluppatore.

### Gaps
- La documentazione primaria non offre benchmark comparabili sulla frequenza con cui piani generati dinamicamente violano policy o dipendenze; CoA dovrà produrre propri esperimenti riproducibili.
- Non è emerso uno standard condiviso per distinguere in modo machine-readable “model judgment” da “test evidence”; l'assenza in queste pagine non dimostra che nessun concorrente lo implementi altrove.

## Quali framework supportano esecuzione durable local first e modelli locali?

### Takeaway
Il supporto locale/Ollama è diffuso, quindi non è da solo un vantaggio competitivo. Più rara e difendibile è la combinazione zero-database, artefatti filesystem leggibili, nessun servizio osservability obbligatorio, singolo processo Windows/Ollama e portabilità Git-native.

### Cited Findings
- LangGraph offre checkpointer in memoria, SQLite e PostgreSQL; i pending writes consentono di conservare risultati di nodi riusciti quando altri falliscono. L'Agent Server gestito usa PostgreSQL di default — [LangGraph checkpointing](https://langchain-ai.github.io/langgraph/reference/checkpoints/); [LangSmith Agent Server](https://langchain-ai.github.io/langgraph/tutorials/langgraph-platform/local-server/).
- LangGraph separa checkpointer thread-scoped e store cross-thread, abilitando resume, fault recovery, time travel e memoria a lungo termine — [LangGraph persistence](https://langchain-ai.github.io/langgraph/concepts/persistence/).
- Microsoft Agent Framework include `FileCheckpointStorage` per workflow single-machine/local development e supporta provider multipli; la pagina overview elenca Ollama, mentre la guida di migrazione Python indica il client Ollama come ancora pianificato. Questa è una discrepanza della documentazione da verificare sulla release concreta — [Microsoft checkpoint storage](https://learn.microsoft.com/en-us/agent-framework/tutorials/workflows/checkpointing-and-resuming); [Microsoft overview](https://learn.microsoft.com/en-us/agent-framework/overview/); [migration from AutoGen](https://learn.microsoft.com/agent-framework/migration-guide/from-autogen/).
- CrewAI supporta Ollama tramite LiteLLM e URL locale; i Flow persistono per default in SQLite e possono fare resume o fork da snapshot — [CrewAI local Ollama](https://docs.crewai.com/v1.15.52/en/learn/llm-connections); [CrewAI Flows](https://docs.crewai.com/v1.15.54/en/concepts/flows).
- CrewAI checkpointing salva configurazione, memoria, knowledge sources, avanzamento task, output intermedi, stato interno, input iniziali, event history e lineage ID per resume dopo failure — [CrewAI checkpointing](https://docs.crewai.com/v1.15.52/en/concepts/checkpointing).
- OpenAI Agents SDK può usare endpoint OpenAI-compatible e provider custom per run o agent; documenta che feature come structured output e tool calling possono differire sui backend non OpenAI — [OpenAI non-OpenAI models](https://openai.github.io/openai-agents-python/models/litellm/).
- OpenAI Agents SDK offre sessioni SQLite locali, ma avverte che lo storage non autentica righe e non rileva edit, delete, reorder o replay esterni — [OpenAI sessions](https://openai.github.io/openai-agents-python/sessions/).
- Google ADK può usare modelli non Gemini tramite LiteLLM; i workflow locali possono condividere state e passare output tra agenti, mentre l'offerta gestita estende deployment e osservabilità su Google Cloud — [Google ADK multi-agent reference](https://github.com/google/adk-python/blob/main/.agents/skills/adk-agent-builder/references/multi-agent.md); [Google ADK codelab](https://codelabs.developers.google.com/codelabs/production-ready-ai-with-gc/3-developing-agents/build-a-multi-agent-system-with-adk).

### Inferences
- “Local-first” deve essere definito operativamente: inferenza locale, persistenza locale predefinita, nessun login/cloud necessario, formati leggibili e possibilità di copiare/ispezionare una run. Dire soltanto “supporta Ollama” non differenzia CoA.
- JSON/JSONL filesystem è meno scalabile di PostgreSQL o runtime distribuiti ma offre un vantaggio concreto per singolo sviluppatore, audit offline, debug e backup Git/NVMe.
- CoA dovrebbe dichiarare il confine: local-first e single-machine prima, non “production distributed orchestration”.

### Gaps
- Non è stato eseguito un test pratico Ollama su ogni framework; le conclusioni sul supporto locale derivano dalla documentazione, non da benchmark uniformi.
- Le implicazioni di licenza e telemetria di ogni integrazione LiteLLM non sono state analizzate in questo sotto-studio.

## Quali capacità CoA non deve presentare come uniche?

### Takeaway
Planning/delegation CEO, agenti specialisti, graph orchestration, persistence, memory, observability, guardrail, human approval, provider routing e Ollama sono già disponibili. CoA deve evitare una feature war e concentrarsi su una promessa stretta e verificabile.

### Cited Findings
- CrewAI ha già manager agent che assegna task in base alle capacità e valida gli output, oltre a planning per singolo agent e per crew — [CrewAI processes](https://docs.crewai.com/v1.15.51/en/concepts/processes); [CrewAI planning](https://docs.crewai.com/v1.15.53/en/concepts/planning).
- LangGraph documenta il supervisor pattern con specialisti coordinati da un supervisor e subgraph con memoria isolata o condivisa — [LangGraph supervisor tutorial](https://langchain-ai.github.io/langgraph/tutorials/multi_agent/hierarchical_agent_teams/); [LangGraph subgraphs](https://langchain-ai.github.io/langgraph/concepts/subgraphs/).
- Microsoft Agent Framework combina agent session, context providers, middleware, MCP, workflow graph-based, planning harness, memory e observability — [Microsoft overview](https://learn.microsoft.com/en-us/agent-framework/overview/).
- Microsoft emette trace, log e metriche secondo OpenTelemetry GenAI Semantic Conventions — [Microsoft observability](https://learn.microsoft.com/agent-framework/agents/observability).
- OpenAI tracing registra model call, tool call, handoff, guardrail e custom span; le eval possono controllare tool scelti, argomenti e richieste di approval — [OpenAI observability](https://developers.openai.com/api/docs/guides/agents/integrations-observability); [OpenAI agent evals](https://developers.openai.com/api/docs/guides/agent-evals).
- CrewAI offre state tipizzato Pydantic, flow persistence, tracing raccomandato e structured outputs; Ollama è supportato mediante LiteLLM — [CrewAI production architecture](https://docs.crewai.com/v1.15.53/en/concepts/production-architecture); [CrewAI LLMs](https://docs.crewai.com/v1.15.51/en/concepts/llms).
- Google ADK supporta workflow deterministici sequenziali/paralleli/loop, shared session state, agent hierarchy e passaggio controllato del contesto — [Google ADK ParallelAgent](https://github.com/google/adk-docs/blob/main/docs/agents/workflow-agents/parallel-agents.md); [Google multi-agent codelab](https://codelabs.developers.google.com/codelabs/production-ready-ai-with-gc/3-developing-agents/build-a-multi-agent-system-with-adk).

### Inferences
- Non usare claim come “primo CEO agent”, “primo swarm dinamico”, “unico con Ollama”, “unico con persistenza”, “unico con DAG” o “unico con audit”.
- Un claim più solido è: “control plane locale, repository-native e inspectable che tratta output e giudizi LLM come proposte subordinate a contratti, policy e prove”. Deve comunque essere accompagnato da esempi e test comparativi.
- La compatibilità con il workflow Git/contract di CoA v1 è un asset di prodotto più specifico delle primitive agentiche generiche.

### Gaps
- Non è possibile dimostrare unicità assoluta con una ricognizione limitata; il report finale deve parlare di differenziazione, non di unicità globale.

## Quali gap restano su audit evidence policy e stato repository native?

### Takeaway
I concorrenti hanno ottima observability e persistence, ma spesso ottimizzate per trace dashboard, database o runtime applicativi. CoA può rendere ogni run un dossier locale portabile: missione, piano validato, DAG, policy decision, contesto ricevuto, risultato, valutazione e prove, con formati stabili e diffabili.

### Cited Findings
- OpenAI tracing è abilitato di default nel normale percorso server-side e usa la dashboard Traces; per backend non OpenAI senza API key, la documentazione consiglia di disabilitarlo o fornire un trace processor alternativo — [OpenAI tracing](https://openai.github.io/openai-agents-python/tracing/); [OpenAI model providers](https://openai.github.io/openai-agents-python/models/litellm/).
- LangGraph offre persistence locale, ma la piattaforma Agent Server gestisce persistence e task queue con PostgreSQL e integra LangSmith per observability/evaluation — [LangSmith Agent Server](https://langchain-ai.github.io/langgraph/tutorials/langgraph-platform/local-server/); [LangGraph overview](https://langchain-ai.github.io/langgraph/).
- CrewAI usa SQLite per la persistenza Flow predefinita e raccomanda `crewai login` per il tracing dettagliato — [CrewAI Flows](https://docs.crewai.com/v1.15.54/en/concepts/flows); [CrewAI production architecture](https://docs.crewai.com/v1.15.53/en/concepts/production-architecture).
- Microsoft supporta storage checkpoint su file locale e OpenTelemetry, offrendo quindi basi forti anche senza dashboard proprietaria — [Microsoft checkpoints](https://learn.microsoft.com/en-us/agent-framework/tutorials/workflows/checkpointing-and-resuming); [Microsoft observability](https://learn.microsoft.com/agent-framework/agents/observability).
- OpenAI distingue trace inspection da evaluation ripetibile e suggerisce test su azioni intermedie, non soltanto output finale — [OpenAI agent evals](https://developers.openai.com/api/docs/guides/agent-evals).

### Inferences
- Il vantaggio repository-native non è il semplice uso di file, ma la possibilità di capire e confrontare una run con strumenti ordinari, senza ricostruire il significato da log testuali o una dashboard remota.
- CoA dovrebbe introdurre versioni di schema, ID/correlation, hash degli artefatti e una tassonomia esplicita (`kernel_observation`, `model_assessment`, `test_evidence`). Senza integrità/hash, i file locali restano editabili e non costituiscono prova forte.
- Policy e audit vanno verificati da test avversariali: piano ciclico, agent count fuori limite, retry infinito, output malformato, task che tenta tool non concessi, valutatore che dichiara successo senza evidenza.
- Il posizionamento migliore è complementare: CoA come reference control plane local-first e contract-driven, non come sostituto immediato dei runtime distribuiti general-purpose.

### Gaps
- Questa ricerca non ha verificato firme crittografiche, tamper-evident logging o SBOM delle run nei concorrenti; CoA non dovrebbe promettere “audit immutabile” finché non implementa tali proprietà.
- Mancano benchmark pubblici omogenei su costo, latenza, recovery e qualità tra i framework; la roadmap dovrebbe includere un harness neutrale.
