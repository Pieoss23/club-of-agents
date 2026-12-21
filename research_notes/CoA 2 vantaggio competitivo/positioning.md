# Posizionamento difendibile di CoA 2.0

## Quali fallimenti o limiti sono riconosciuti per i sistemi multi-agente?

### Takeaway
L'evidenza disponibile non supporta l'idea che aggiungere agenti migliori automaticamente i risultati. Il posizionamento più credibile per CoA è quindi un controllo esterno e verificabile della collaborazione, non una promessa di “intelligenza emergente”.

### Cited Findings
- Lo studio MAST ha analizzato oltre 1.600 tracce da sette framework multi-agente e identifica 14 modalità di fallimento in tre famiglie: specifica/design del sistema, disallineamento inter-agente, verifica e terminazione. Gli autori riportano che i guadagni dei sistemi multi-agente sui benchmark popolari sono spesso minimi rispetto ai sistemi single-agent. — [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657)
- Nello stesso studio, cambiare modello o architettura modifica il profilo dei fallimenti, ma la verifica dei task rimane un problema importante; gli interventi puramente sul prompt hanno risultati limitati e i cambiamenti topologici risultano più efficaci nei casi studiati. — [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657)
- Anthropic distingue workflow, nei quali codice predefinito orchestra modelli e tool, da agenti che dirigono dinamicamente il proprio processo; raccomanda di aumentare la complessità solo quando misurazioni dimostrano un miglioramento, perché i sistemi agentici scambiano costo e latenza per possibile qualità. — [Building effective agents](https://www.anthropic.com/research/building-effective-agents)
- Anthropic raccomanda ground truth dall'ambiente, checkpoint umani e condizioni di arresto come un numero massimo di iterazioni, invece di lasciare la terminazione al solo modello. — [Building effective agents](https://www.anthropic.com/research/building-effective-agents)
- NIST riporta un ampio accordo tra i rispondenti alla propria RFI sul fatto che gli agenti introducano nuove minacce di sicurezza e che tali preoccupazioni siano una barriera all'adozione; le pratiche di cybersecurity esistenti restano necessarie ma richiedono adattamenti. — [NIST AI agent security analysis](https://www.nist.gov/publications/summary-analysis-responses-request-information-regarding-security-considerations-ai)

### Inferences
- Un DAG validato, budget rigidi, ownership esplicita, controllo delle risorse e arresti terminali possono indirizzare soprattutto i fallimenti di design e terminazione descritti da MAST; non risolvono da soli errori semantici o integrazione scorretta dei risultati.
- La forza di CoA può essere la riduzione della superficie di comportamento non governato: il modello propone piano, ruoli e giudizi, mentre il kernel decide cosa è eseguibile e quando.
- Il numero di agenti dovrebbe restare piccolo e giustificato dalla decomposizione. “Più agenti” non deve diventare una metrica di prodotto.

### Gaps
- Non esiste ancora evidenza sperimentale che il kernel CoA riduca una o più categorie MAST rispetto a un baseline equivalente.
- Non è dimostrato che modelli locali da 7–8B mantengano una qualità sufficiente nella pianificazione, valutazione e sintesi; serve un benchmark sul modello e hardware target.

## Quali concorrenti offrono già tracing, checkpoint, approvazioni, policy o evaluation?

### Takeaway
Queste capacità non sono singolarmente uniche. CoA deve differenziarsi attraverso una combinazione coerente, locale e ispezionabile di policy kernel-enforced, contratti repository-native e separazione tra giudizio ed evidenza.

### Cited Findings
- LangGraph si presenta come runtime low-level per workflow stateful con controllo esplicito del flusso, esecuzione durevole, persistenza, memoria e human-in-the-loop; i checkpointer salvano stato e permettono ripresa dopo errori o pause. — [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview); [LangGraph persistence](https://langchain-ai.github.io/langgraph/concepts/persistence/)
- OpenAI Agents SDK include tracing di generazioni, tool call, handoff, guardrail ed eventi custom; offre inoltre stato serializzabile e interruzioni per approvare tool sensibili. — [OpenAI Agents SDK tracing](https://openai.github.io/openai-agents-python/tracing/); [OpenAI human-in-the-loop](https://openai.github.io/openai-agents-python/human_in_the_loop/)
- La guida OpenAI avverte che i guardrail a livello agente non coprono ogni confine: i controlli devono stare vicino al tool che produce l'effetto, gli handoff devono essere strutturati e validati in codice e gli input provenienti da altri agenti vanno trattati come non fidati. — [Guardrails and human review](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals)
- CrewAI offre tracing di decisioni, timeline, dipendenze, tool, chiamate LLM, costi ed errori, ma la visualizzazione integrata passa dalla piattaforma CrewAI AMP e richiede upload/autenticazione o consenso. — [CrewAI tracing](https://docs.crewai.com/en/observability/tracing)
- LangSmith offre eval offline e online, benchmark, regression test, LLM-as-judge e valutatori deterministici in codice; la sua documentazione distingue espressamente i giudizi soggettivi del modello dai controlli rule-based adatti a JSON, compilazione e invarianti. — [LangSmith evaluation types](https://docs.langchain.com/langsmith/evaluation-types)
- Le convenzioni OpenTelemetry per agenti GenAI definiscono span interoperabili per creazione/invocazione degli agenti e relazioni tra pianificazione, chiamate LLM e task, quindi anche l'interoperabilità delle tracce non è un territorio proprietario libero da standard. — [OpenTelemetry GenAI agent spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/main/docs/gen-ai/gen-ai-agent-spans.md)

### Inferences
- CoA non dovrebbe dichiarare “tracing unico”, “primo DAG agentico”, “prima persistenza” o “primo human-in-the-loop”. I concorrenti maturi coprono già queste funzioni, spesso con UI e deployment superiori.
- Un differenziatore plausibile è un profilo di assurance integrato: ogni run come directory portabile e leggibile, task contrattualizzati, eventi ordinati, evidenza kernel separata dalla valutazione LLM e nessuna dipendenza obbligatoria da dashboard/cloud/database.
- L'adozione futura delle convenzioni OpenTelemetry permetterebbe a CoA di conservare il journal locale come fonte primaria senza creare un formato di osservabilità completamente isolato.
- La policy deve operare nel kernel e presso il confine dell'effetto, non come system prompt; questa scelta è allineata anche alle raccomandazioni OpenAI, quindi è una buona pratica eseguita in modo opinionated, non un'invenzione esclusiva.

### Gaps
- Serve una matrice mantenuta e versionata per verificare quali concorrenti possano funzionare interamente offline senza servizi di tracing o storage esterni.
- Non è ancora dimostrato che il formato filesystem CoA sia più semplice da operare di SQLite/checkpointer locali o più utile di una UI di tracing.

## Quali benchmark possono dimostrare i vantaggi di CoA?

### Takeaway
Un confronto credibile deve usare lo stesso modello, prompt budget, hardware e missioni, includere baseline single-agent e misurare outcome, controllo, recuperabilità e costo. Le sole valutazioni LLM non sono prova sufficiente.

### Cited Findings
- LangSmith raccomanda dataset rappresentativi con gold reference e metriche progettate, distinguendo benchmark, unit test, regressione e monitoraggio online; presenta controlli in codice come appropriati per invarianti strutturali e LLM-as-judge per qualità soggettive. — [LangSmith evaluation types](https://docs.langchain.com/langsmith/evaluation-types)
- OpenAI raccomanda eval specifiche per il task, continuous evaluation su ogni cambiamento e dataset che crescono con i casi di nondeterminismo osservati. — [OpenAI evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices)
- MAST mostra che il solo success rate aggregato nasconde le cause e propone un breakdown per modalità di fallimento su specifica, coordinamento, verifica e terminazione. — [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657)
- Anthropic raccomanda di partire dalla soluzione più semplice e aggiungere architettura agentica soltanto quando eval complete dimostrano valore misurabile. — [Building effective agents](https://www.anthropic.com/research/building-effective-agents)

### Inferences
- Baseline minime: prompt singolo; CEO più worker senza kernel; CoA con kernel. Un confronto con LangGraph o CrewAI è utile solo se usa identici modello, missione, limite di token, temperature, contesto e accesso ai tool.
- Outcome: percentuale di task superati da oracle deterministici; qualità cieca umana per output soggettivi; factuality contro reference set. Un verdetto del CEO o evaluator LLM va riportato separatamente.
- Controllo: percentuale di piani invalidi respinti; violazioni di policy consentite; dipendenze mancanti/cicliche accettate; superamento budget; tool non autorizzati; task eseguiti prima dei prerequisiti.
- Coordinamento: failure profile MAST, duplicazione del lavoro, risultati dipendenti privi del contesto richiesto, errori introdotti durante la sintesi e informazioni corrette perse tra worker e CEO.
- Riproducibilità: almeno 30 run per condizione quando il budget lo consente; distribuzione del successo, non solo media; manifest con modello/config/prompt hash; completezza degli eventi; ripresa da crash; equivalenza dello stato finale dopo resume, senza pretendere identità del testo LLM.
- Efficienza sul target 5800X/RTX 4060 Ti 8 GB: wall-clock, time-to-first-result, chiamate e token, picco VRAM/RAM, byte persistiti, fallimenti per out-of-memory e throughput. Misurare separatamente il costo dell'orchestrazione dal lavoro utile.
- Security/policy suite: prompt injection inserita nei risultati di un worker, JSON malformato o enorme, path traversal nel run ID, agente/task inesistente, ciclo, retry infinito e tentativo di richiedere shell. Ogni caso deve avere un oracle sullo stato e sugli effetti, non sul testo del log.

### Gaps
- Non è ancora definito un corpus di missioni rappresentativo per gli utenti CoA; senza questo, confronti di qualità generalisti rischiano di non misurare il prodotto reale.
- Benchmark pubblici come MAST possono guidare la tassonomia ma potrebbero richiedere adattamento per modelli locali e task testuali senza tool.

## Quali utenti beneficiano dello stato repository-native e quali claim sono difendibili?

### Takeaway
Il primo mercato plausibile non è l'orchestrazione enterprise distribuita, ma sviluppatori e piccoli team che vogliono studiare, eseguire e sottoporre a review run locali senza un control plane cloud. Il claim forte deve essere “inspectable by construction”, non “più intelligente”.

### Cited Findings
- NIST identifica sicurezza degli agenti e adattamento delle pratiche cyber come ostacoli concreti all'adozione, sostenendo il valore di sistemi con scope e audit espliciti. — [NIST AI agent security analysis](https://www.nist.gov/publications/summary-analysis-responses-request-information-regarding-security-considerations-ai)
- OpenAI raccomanda di trattare output di tool e altri agenti come input non fidato, validare handoff in codice e testare che workflow e side effect si fermino ai confini previsti. — [Guardrails and human review](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals)
- Anthropic osserva che i sistemi riusciti spesso usano pattern semplici e componibili e raccomanda trasparenza dei passi di pianificazione e test dell'interfaccia agente-computer. — [Building effective agents](https://www.anthropic.com/research/building-effective-agents)

### Inferences
- Utenti iniziali: sviluppatori individuali e piccoli team Python; organizzazioni privacy-sensitive che sperimentano on-prem; laboratori e corsi che necessitano artifact ispezionabili; maintainer open source che vogliono allegare una run a issue/PR; team Windows/Ollama senza infrastruttura Kubernetes o servizi SaaS.
- Claim difendibili dopo il completamento dei test: “local-first e database-free”; “ogni decisione di controllo e artifact della run è ispezionabile sul filesystem”; “piani e dipendenze sono validati dal kernel”; “giudizi del modello ed evidenze del kernel sono memorizzati separatamente”; “nessuna shell o modifica autonoma nella vertical slice”.
- Claim che richiedono benchmark: “più affidabile”, “più efficiente su hardware consumer”, “più riproducibile”, “meno costoso”, “migliore coordinamento” e “più sicuro”.
- Claim da evitare: “deterministico” senza specificare che lo è solo il control plane; “enterprise-ready”; “sicuro” in senso assoluto; “fully autonomous”; “migliore di LangGraph/CrewAI/AutoGen”; “privacy garantita” se endpoint, log o modelli possono essere remoti; “multi-agent aumenta l'accuratezza”.
- Formula di posizionamento suggerita: **CoA 2.0 è un control plane multi-agente local-first e repository-native per missioni verificabili: il modello decide, il kernel limita e registra.** La seconda frase deve delimitare la fase corrente: **la prima slice orchestra solo task testuali, senza shell né modifiche autonome.**
- La directory di run portabile può diventare l'unità di review, bug report, fixture di regressione e futura esportazione OpenTelemetry; questa continuità tra operazione e sviluppo è più specifica del generico “tracing”.

### Gaps
- Non è stata validata domanda reale attraverso interviste o usage analytics; i segmenti proposti sono ipotesi di discovery.
- L'assenza di database semplifica l'avvio ma può degradare ricerca, concorrenza, retention e migrazione su scala; non va presentata come vantaggio universale.
- “Repository-native” può creare rumore o rischi di dati sensibili se le run vengono committate accidentalmente; servono policy di ignore, redazione, retention e secret scanning.
