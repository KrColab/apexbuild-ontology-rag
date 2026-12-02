# 📋 Základné informácie o RAG systéme (`basics.md`)

Tento dokument slúži ako stručný technický prehľad (ťahák na obhajobu) pre projekt **ApexBuild Construction Ontology RAG** – lokálny hybridný RAG systém v anglickom jazyku pre ontológiu stavebnej firmy.

---

## 1. Čo systém je a ako funguje (Prehľad)

* **Typ systému:** Hybridný **Ontology-Enhanced RAG** (Retrieval-Augmented Generation) v anglickom jazyku.
* **Princíp:** Spája **formálne logické pravidlá z OWL ontológie** (dedičnosť, obmedzenia, disjunktnosť, ekvivalentné triedy, inverzné vlastnosti) s **faktickými údajmi z 10 technických PDF dokumentov**.
* **Prečo v angličtine:** Všetky identifikátory tried a vlastností v `.owl` súbore sú v angličtine, takže dokumenty aj otázky priamo lícujú s ontológiou bez skreslenia prekladom.

---

## 2. Dátová základňa (Knowledge Base)

### A) OWL Ontológia (`stavebna_firma_ontology - kópia.owl`)
* **Rozsah:** **50 tried** a **12 vlastností** (10 `ObjectProperty`, 2 `DatatypeProperty`: `name`, `year`).
* **Spracovanie (`ontology_parser.py`):**
  * Priamy RDF/XML parser (bez závislosti na externých JVM nástrojoch).
  * Materializuje tranzitívnu dedičnosť (`rdfs:subClassOf`), existenčné/univerzálne/hodnotové reštrikcie (`owl:someValuesFrom`, `owl:allValuesFrom`, `owl:hasValue`), číselné intervaly (`ProjectPeriod`), únie (`ManagementRole`, `ManualWorker`) a disjunktnosť (`owl:disjointWith`).
  * Vygeneruje **62 verbalizovaných ontologických chunkov** a **162 predkompilovaných regex vzorov** s hranicami slov (`\b...\b`), ktoré zabraňujú falošným zhodám podreťazcov (napr. `"firm"` v `"confirm"`).

### B) Kolekcia PDF dokumentov (`./PDF/`)
* **Rozsah:** **10 anglických PDF dokumentov** (spolu **23 strán**), vygenerovaných cez `generate_pdfs.py` (`pymupdf.Story`).
* **Chunking (`rag_engine.py`):**
  * Rozdelené na **76 sémantických chunkov** po stranách (kvôli presným citáciám čísla strany).
  * **`chunk_size = 850` znakov** ($\approx 170-210$ tokenov) – zachováva celé tabuľky a odseky pohromade.
  * **`chunk_overlap = 150` znakov** ($\approx 18\,\%$) – bráni strate kontextu na hraniciach medzi chunkmi.
  * Každý PDF chunk je pri indexovaní automaticky označený nájdenými OWL triedami a ich tranzitívnymi nadtriedami (*Ontology Tagging*).

---

## 3. Vektorizácia (Embedding) a Vyhľadávanie (Retrieval)

* **Typ vektorizácie:** Riedka vektorová reprezentácia (**Dual TF-IDF**) cez `scikit-learn` + **kosínusová podobnosť** (`cosine_similarity`), bez potreby externých GPU embedding serverov:
  1. **`pdf_word_vec`** – slovné 1- až 2-gramy (`ngram_range=(1, 2)`, `sublinear_tf=True`, `stop_words="english"`) pre text PDF + ontologické tagy.
  2. **`pdf_char_vec`** – znakové 3- až 5-gramy (`analyzer="char_wb"`, `ngram_range=(3, 5)`) pre odolnosť voči tvarom slov a technickým kódom (napr. `C60/75`, `EXC-01`, `EuroveaTower`).
  3. **`owl_word_vec`** – slovné 1- až 2-gramy pre 62 verbalizovaných OWL axióm.
* **Grafová expanzia dopytu (`expand_query_with_ontology`):**
  * Deteguje OWL entity v otázke a rozšíri dopyt o nadtriedy, podtriedy, ekvivalentné triedy, domény a obory hodnôt vlastností.
  * Pri krátkych nadväzujúcich otázkach ($\le 10$ slov) automaticky prenáša entity z predchádzajúcej odpovede (*Follow-up Entity Carry-Over*).
* **Dvojstupňové hodnotenie (normalizované skóre v `[0.0, 1.0]`):**
  1. **Stage 1 (Hybrid Recall):** Kombinuje podobnosť pôvodného dopytu, expandovaného dopytu a znakových $n$-gramov cez **Reciprocal Rank Fusion (RRF, `k=60`)** + normalizovaný prekryv s grafom ontológie.
  2. **Stage 2 (Reranking):** Nad top kandidátmi vykoná presné prehodnotenie podľa pokrytia kľúčových slov dopytu.

---

## 4. Použité LLM modely a ochrana proti halucináciám

### Lokálne LLM modely cez Ollama (`http://localhost:11434`)
| Model | Veľkosť | Úloha v systéme |
|---|---|---|
| **`qwen2.5:7b`** | `4.7 GB` | **Predvolený hlavný model** – najpresnejšie logické uvažovanie nad OWL pravidlami a citáciami. |
| **`qwen2.5:3b`** | `1.9 GB` | Rýchly, kompaktný model z rodiny Qwen 2.5 (ideálny na porovnanie rýchlosti). |
| **`llama3.2:3b`** | `2.0 GB` | Kompaktný model od Meta (na krížové porovnanie architektúr v Compare Mode). |

### Ochrana proti halucináciám (4 vrstvy)
1. **Empty-Context Guardrail:** Minimálne prahy relevancie (`min_pdf_score = 0.08`, `min_owl_score = 0.12`). Ak otázka mimo domény (napr. recept na koláč) neprejde prahom (`has_relevant_context = False`), LLM sa **vôbec nevolá** a systém vráti deterministickú odpoveď `NO_CONTEXT_RESPONSE`.
2. **Prísny XML Prompt (`DEFAULT_SYSTEM_PROMPT`):** Kontext je izolovaný v tagoch `<owl_context>`, `<pdf_context>` a `<user_question>` (obrana proti prompt injection) s výslovným zákazom použiť externé predtrénované znalosti modelu.
3. **Nízka teplota (`temperature = 0.1`):** Minimalizuje náhodnosť výstupu a drží odpovede striktne pri faktoch.
4. **Dynamic Token Budgeting (`build_messages`):** Stráži limit `num_ctx` (predvolene `8192` tokenov) – ak konverzácia presiahne rozpočet, najprv oreže najstaršie správy histórie, aby sa nikdy neorezal systémový prompt.

---

## 5. Architektúra webovej aplikácie a funkcie UI

### Architektúra: Samostatný HTML/CSS/JS Frontend + FastAPI (`http://localhost:8000`)
* **Backend (`server.py`):** FastAPI + Uvicorn s REST a **SSE (Server-Sent Events)** streamovaním (`GET /api/config`, `GET /api/pdfs`, `GET /api/ontology`, `POST /api/reindex`, `POST /api/chat`, `POST /api/chat/compare`).
* **Frontend (`frontend/index.html`, `frontend/styles.css`, `frontend/app.js`):** Čistý HTML5 + CSS3 + vanilla JavaScript bez externých CDN knižníc (funguje 100 % offline), s XSS ochranou (`escapeHtml`) a prepínaním Dark/Light režimu.
* **Kľúčové funkcie rozhrania:**
  * **💬 AI Chat Assistant:** Streamovanie v reálnom čase, 6 rýchlych ukážkových otázok a rozbaľovací panel **View Sources & Ontology Context** (záložky *PDF Sources*, *OWL Ontology Rules*, *Reasoning Path*).
  * **⚖️ Compare 2 Models (Side-by-Side):** Pošle identický RAG kontext dvom zvoleným modelom sekvenčne vedľa seba, zobrazí čas generovania, rýchlosť (`~tok/s`), kontrolu citácií (`✓ PDF Cite`, `✓ OWL Cite`) a pomer rýchlosti.
  * **📄 PDF Documents & 🧬 OWL Ontology:** Prehliadač všetkých 10 PDF dokumentov (vrátane chunkov a tagov) a interaktívny filter všetkých 50 OWL tried a 12 vlastností.
  * **Živé nastavenia v bočnom paneli:** Výber modelu, `Temperature`, `Context Size`, `Top-K`, `Min Relevance Threshold`, zapnutie/vypnutie OWL uvažovania, `Chunk Size/Overlap` + re-indexácia za behu.

---

## 6. Kľúčové súbory a spustenie

| Súbor | Úloha |
|---|---|
| `stavebna_firma_ontology - kópia.owl` | Zdrojová OWL ontológia stavebnej firmy (50 tried, 12 vlastností) |
| `PDF/` | Priečinok s 10 vygenerovanými anglickými PDF dokumentmi (23 strán) |
| `ontology_parser.py` | RDF/XML parser, verbalizér OWL axióm a regex detektor entít |
| `rag_engine.py` | Hybridný RAG engine (chunking, TF-IDF, RRF, reranking, Ollama klient) |
| `server.py` | FastAPI backend API + SSE streaming pre single aj side-by-side chat |
| `frontend/` | Samostatný webový frontend (`index.html`, `styles.css`, `app.js`) |
| `generate_pdfs.py` | Skript na generovanie 10 PDF dokumentov cez PyMuPDF |
| `questions.md` | 10 overených testovacích otázok (vrátane guardrail testu) |
| `start.md` | Podrobný návod na spustenie, zastavenie a riešenie portov |

### Rýchle spustenie:
```bash
cd /Users/kristianragancik/Documents/SaSW/RAG
uvicorn server:app --reload --port 8000
```
Následne otvorte **[http://localhost:8000](http://localhost:8000)** (alebo API dokumentáciu na [http://localhost:8000/docs](http://localhost:8000/docs)).
