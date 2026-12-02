# Zadanie 3: Návrh a implementácia RAG systému pre ontológiu stavebnej firmy

Tento dokument popisuje návrh a kompletnú implementáciu **Hybrid Ontology-Enhanced RAG (Retrieval-Augmented Generation)** systému v **anglickom jazyku**, postaveného nad OWL ontológiou stavebnej firmy (`stavebna_firma_ontology - kópia.owl`) a kolekciou **10 viacstranových doménových PDF dokumentov** v priečinku `./PDF/`, s lokálnymi LLM modelmi cez **Ollama** (`qwen2.5:7b`, `qwen2.5:3b`, `llama3.2:3b`), oddeleným **FastAPI** backendom (`server.py`) a samostatným **HTML/CSS/JS** rozhraním bežiacim na `http://localhost:8000`.

---

## 1. Prečo je RAG v anglickom jazyku?

Voľba anglického jazyka pre PDF dokumenty, dopyty aj odpovede prináša v tomto projekte tri zásadné výhody:
1. **100 % zhoda s identifikátormi v OWL ontológii:** Súbor `stavebna_firma_ontology - kópia.owl` definuje všetkých **50 tried** (`ConstructionCompany`, `SiteManager`, `ResidentialProject`, `EuroveaTower`, `EmpireStateBuilding`, `Excavator`, `Concrete` atď.) a **12 vlastností** (`usesMaterial`, `usesMachine`, `worksOn`, `suppliesMaterial`, `hasSiteManager`, `belongsToProject`, `year` atď.) v angličtine. Odpadá tak chybovosť pri preklade medzi slovenčinou a URI identifikátormi v ontológii.
2. **Presnejšie sémantické a lexikálne vyhľadávanie:** Priame prepojenie anglických odborných pojmov v PDF s názvami OWL tried umožňuje presné word-boundary (`\b...\b`) ontologické značkovanie každého chunku textu.
3. **Vysoká kvalita logického uvažovania (Reasoning) v lokálnych LLM:** Modely **Qwen 2.5 (7B / 3B)** a **Llama 3.2 (3B)** v angličtine spoľahlivo prepájajú formálne OWL axiómy (dedičnosť, disjunktnosť, existenčné a univerzálne obmedzenia) s faktickými údajmi z PDF tabuliek.

---

## 2. Kolekcia 10 PDF dokumentov v priečinku `./PDF/`

Pomocou generátora `generate_pdfs.py` bolo v priečinku `./PDF/` vytvorených **10 plnohodnotných, viacstranových PDF dokumentov v angličtine** (spolu **23 strán / 76 sémantických chunkov**), ktoré tvoria ucelenú technickú a prevádzkovú dokumentáciu fiktívnej stavebnej spoločnosti **ApexBuild Construction Corp.** a pokrývajú každú triedu a obmedzenie z OWL ontológie:

| # | Názov súboru v `./PDF/` | Rozsah | Téma dokumentu (EN) | Prepojené triedy a vlastnosti z OWL ontológie |
|---|---|---|---|---|
| **1** | `01_company_profile_and_organization.pdf` | 3 strany | Profil firmy ApexBuild Construction Corp., divízie, obraty, register klientov (CUST-101 až CUST-105) a časové obdobia projektov. | `ConstructionCompany`, `Customer`, `Employee`, `ManagementRole`, `ProjectPeriod`, `hasCustomer`, `hasEmployee`, `hasProject` |
| **2** | `02_employee_roles_and_safety_manual.pdf` | 3 strany | Kompetenčná matica zamestnancov, rozdiel medzi `Electrician` a `Plumber`, certifikáty a smernica BOZP (HSE). | `SiteManager`, `Architect`, `Designer`, `ConstructionWorker`, `ManualWorker`, `Electrician`, `Plumber`, `worksOn` |
| **3** | `03_residential_projects_catalog.pdf` | 2 strany | Katalóg rezidenčných stavieb, špecifikácia vily `FamilyHouseExample` (2026) a CLT drevodomov `WoodenHouse`. | `ResidentialProject`, `FamilyHouse`, `FamilyHouseExample`, `WoodenHouse`, `ModernProject`, `year` |
| **4** | `04_eurovea_tower_and_apartments.pdf` | 2 strany | Prípadová štúdia mrakodrapu `EuroveaTower` (2023, 168 m, 46 podlaží), monolitický betón C60/75 a nasadenie žeriavov. | `ApartmentBuilding`, `EuroveaTower`, `FamousProject`, `Concrete`, `Crane`, `usesMaterial`, `usesMachine` |
| **5** | `05_commercial_and_office_buildings.pdf` | 2 strany | Komerčné a administratívne budovy, úloha architektov a porovnanie `EmpireStateBuilding` (1931) s `EuroveaTower` (2023). | `CommercialProject`, `OfficeBuilding`, `EmpireStateBuilding`, `HistoricalProject`, `Architect`, `Steel` |
| **6** | `06_industrial_and_reconstruction_projects.pdf` | 2 strany | Priemyselné haly (Trnava Smart Hall), rekonštrukcie stavieb z 20. storočia a pripravované projekty po roku 2027. | `IndustrialProject`, `Reconstruction`, `MidCenturyProject`, `FutureProject`, `BuildingProject` |
| **7** | `07_construction_materials_specification.pdf` | 2 strany | Technické normy 6 podtried materiálov, pevnostné triedy, laboratórne skúšky a pravidlá disjunktnosti (`Concrete` vs. `Wood`/`Glass`). | `Material`, `Concrete`, `Brick`, `Steel`, `Wood`, `Insulation`, `Glass`, `usesMaterial`, `owl:disjointWith` |
| **8** | `08_suppliers_and_procurement_policy.pdf` | 2 strany | Register 6 certifikovaných dodávateľov (SUP-01 až SUP-06), SLA limity pre čerstvý betón a odberateľské zmluvy. | `Supplier`, `Material`, `Concrete`, `suppliesMaterial` |
| **9** | `09_heavy_machinery_fleet_and_operations.pdf` | 2 strany | Katalóg stavebnej techniky (EXC-01 až TRK-01), inverzné vlastnosti `usesMachine` / `belongsToProject` a veterné limity žeriavov. | `ConstructionMachine`, `Excavator`, `Crane`, `Loader`, `Truck`, `usesMachine`, `belongsToProject` |
| **10** | `10_construction_phases_and_workflows.pdf` | 3 strany | Štyri etapy výstavby, priradenie profesií, strojov, materiálov a kontrolné brány kvality (Quality Gates QG-1 až QG-4). | `ConstructionPhase`, `Planning`, `Foundation`, `StructuralWork`, `FinishingWork` |

---

## 3. Použité modely a technologický stack

* **Lokálne LLM modely (cez Ollama na `http://localhost:11434`):**
  * **`qwen2.5:7b`** (`4.7 GB`, predvolený hlavný model) – najpresnejšie logické uvažovanie nad OWL pravidlami a prísne citovanie zdrojov.
  * **`qwen2.5:3b`** (`1.9 GB`) a **`llama3.2:3b`** (`2.0 GB`) – menšie, rýchle modely určené na testovanie a živé porovnanie v **Side-by-Side Compare Mode**.
* **Spracovanie OWL ontológie (`ontology_parser.py`):** Priamy RDF/XML parser a verbalizér (`collections.deque`, deduplikácia axióm, **162** predkompilovaných regex vzorov `\b...\b`), ktorý zo súboru `stavebna_firma_ontology - kópia.owl` extrahuje **50 tried** a **12 vlastností** a prevádza ich na **62 verbalizovaných ontologických chunkov**.
* **Dvojstupňový Hybridný Retrieval & Guardrail (`rag_engine.py`):**
  * Riedke vektory (**Dual TF-IDF**: slovné 1–2 gramy + znakové 3–5 gramy cez `scikit-learn`) + kosínusová podobnosť + **Reciprocal Rank Fusion (`k=60`)** + **OWL grafová expanzia** + **Stage-2 keyword reranking** (skóre normalizované do `[0.0, 1.0]`).
  * **Empty-Context Guardrail:** Prah relevancie (`min_pdf_score=0.08`, `min_owl_score=0.12`) – ak otázka mimo domény neprejde prahom, LLM sa nevolá a vráti sa `NO_CONTEXT_RESPONSE`.
  * **XML Prompting & Token Budgeting:** Kontext izolovaný v `<owl_context>`, `<pdf_context>` a `<user_question>`, zákaz externých predtrénovaných vedomostí a ochrana limitu `num_ctx`.
* **Backend a Webové UI (`server.py` + `frontend/`):** **FastAPI + Uvicorn** REST/SSE backend a čistý **HTML5 / CSS3 / Vanilla JS** frontend na `http://localhost:8000` (Swagger API na `/docs`).

---

## 4. Architektúra systému: Hybrid Ontology-RAG

```mermaid
flowchart TD
    subgraph DataSources["Zdroje dát v priečinku projektu"]
        OWL["OWL Ontológia\n(stavebna_firma_ontology - kópia.owl\n50 tried, 12 vlastností)"]
        PDFs["Priečinok ./PDF/\n(10 PDF dokumentov v EN, 23 strán)"]
    end

    subgraph Indexing["Spracovanie a Indexovanie (ontology_parser.py + rag_engine.py)"]
        ParserOWL["Extrakcia OWL hierarchie, obmedzení,\ndisjunktnosti + 162 regex vzorov"]
        OntoChunks["62 verbalizovaných OWL axióm"]
        ParserPDF["PyMuPDF (pymupdf)\nChunking po stranách (76 chunkov, 850/150)"]
        MetaTag["Automatický Ontology Tagging\n(+ expanzia nadtried)"]
        VecIndex[("Dual TF-IDF + OWL Grafový Index")]
    end

    subgraph Runtime["Beh aplikácie na http://localhost:8000 (server.py + ./frontend/)"]
        User["Používateľ (Otázka v EN)"]
        UI["HTML / CSS / JS Modern UI\n(Single & Side-by-Side Compare Mode)"]
        Retriever["2-Stage Hybrid Retriever\n(RRF k=60 + Reranking + Guardrail)"]
        Guard{"has_relevant_context?"}
        Refusal["NO_CONTEXT_RESPONSE (bez LLM)"]
        LLM["Ollama LLM: qwen2.5:7b / 3b / llama3.2:3b\n(SSE Streaming + XML Prompt)"]
    end

    OWL --> ParserOWL --> OntoChunks --> VecIndex
    PDFs --> ParserPDF --> MetaTag --> VecIndex

    User --> UI --> Retriever
    VecIndex --> Retriever --> Guard
    Guard -- "Nie" --> Refusal --> UI
    Guard -- "Áno" --> LLM --> UI
```

---

## 5. Funkcie webového rozhrania (`http://localhost:8000`)

Hlavná webová aplikácia (`server.py` + `frontend/`) ponúka:
1. **Ľavý panel nastavení (Sidebar):**
   * Prepínač **⚖️ Compare 2 Models** a výber modelov zo živého Ollama servera (`qwen2.5:7b`, `qwen2.5:3b`, `llama3.2:3b`).
   * **Temperature** (`0.0 – 1.2`, predvolene `0.1`), **Context Size (`num_ctx`)** (`2048 – 32768`, predvolene `8192`), prepínač *OWL Ontology Reasoning*, počty **PDF Chunks** (`5`) a **OWL Axioms** (`6`).
   * **⚙️ Advanced Parameters:** `Max Output Tokens` (`1024`), `Top-P` (`0.9`), `Min Relevance Threshold` (`0.08`), `Chunk Size` (`850`), `Chunk Overlap` (`150`), úprava **System Promptu** a **🔄 Rebuild Vector Index**.
   * Prepínač **Dark / Light Mode** a tlačidlo **✨ New Chat Conversation**.
2. **Tri hlavné pohľady (Views):**
   * **💬 AI Chat Assistant:** Streamovanie odpovedí cez SSE, 6 ukážkových otázok na jedno kliknutie, tlačidlo **Stop**, podpora **Side-by-Side Compare Mode** (porovnanie 2 modelov nad identickým kontextom vrátane času, `~tok/s` a kontroly PDF/OWL citácií) a rozbaľovací panel **📚 View Sources & Ontology Context** (*PDF Sources*, *OWL Ontology Rules*, *Reasoning Path*).
   * **📄 PDF Documents:** Prehľad všetkých 10 PDF dokumentov a čítačka zaindexovaných chunkov s ontologickými značkami.
   * **🧬 OWL Ontology:** Interaktívny prehliadač všetkých 50 tried a 12 vlastností s okamžitým filtrovaním.

---

## 6. Štruktúra súborov projektu a návod na spustenie

```text
RAG/
├── PDF/                                         # 10 vygenerovaných viacstranových PDF dokumentov (v EN)
│   ├── 01_company_profile_and_organization.pdf
│   ├── ...
│   └── 10_construction_phases_and_workflows.pdf
├── frontend/                                    # Samostatný HTML/CSS/JS frontend (100 % offline)
│   ├── index.html                               # Rozhranie chatu, Compare Mode, PDF & OWL prehliadač
│   ├── styles.css                               # Responzívny dizajn (Dark/Light téma)
│   └── app.js                                   # SSE klient, bezpečný Markdown renderer, stav UI
├── stavebna_firma_ontology - kópia.owl          # Zdrojová OWL ontológia stavebnej firmy
├── server.py                                    # FastAPI backend + SSE streaming (localhost:8000)
├── rag_engine.py                                # Hybridný RAG engine (TF-IDF, RRF, reranking, guardrail)
├── ontology_parser.py                           # RDF/XML parser, verbalizér a regex detektor
├── generate_pdfs.py                             # Skript na generovanie 10 PDF dokumentov (PyMuPDF Story)
├── requirements.txt                             # Zoznam závislostí
├── basics.md                                    # Stručný technický ťahák k RAG systému
├── questions.md                                 # 10 overených testovacích otázok (vrátane guardraila)
├── start.md                                     # Návod na spustenie, zastavenie a riešenie portov
├── README.md                                    # Dokumentácia projektu pre GitHub
└── zadanie3.md                                  # Tento dokument s návrhom a implementáciou
```

### Postup spustenia:
```bash
# 1. Stiahnutie lokálnych modelov v Ollame
ollama pull qwen2.5:7b
ollama pull qwen2.5:3b
ollama pull llama3.2:3b

# 2. (Voliteľné) Opätovné vygenerovanie 10 PDF dokumentov v ./PDF/
python3 generate_pdfs.py

# 3. Spustenie hlavného webového rozhrania na http://localhost:8000
uvicorn server:app --reload --port 8000
```
