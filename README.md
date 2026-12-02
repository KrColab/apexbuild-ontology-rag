# 🏗️ ApexBuild — Hybrid Ontology-Enhanced RAG System

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Frontend](https://img.shields.io/badge/Frontend-HTML5%20%2F%20CSS3%20%2F%20JS-F7DF1E.svg)](./frontend/index.html)
[![Ollama](https://img.shields.io/badge/Ollama-qwen2.5%3A7b%20%7C%203b%20%7C%20llama3.2%3A3b-black.svg?logo=ollama&logoColor=white)](https://ollama.ai/)
[![OWL](https://img.shields.io/badge/Ontology-OWL%20%2F%20RDF-green.svg)](https://www.w3.org/OWL/)
[![License](https://img.shields.io/badge/License-Academic-lightgrey.svg)]()

> Lokálny **Hybrid Ontology-Enhanced RAG (Retrieval-Augmented Generation)** systém v anglickom jazyku, ktorý prepája formálnu **OWL ontológiu stavebnej firmy** (50 tried, 12 vlastností) s kolekciou **10 viacstranových technických PDF dokumentov**, oddeleným **FastAPI + HTML/CSS/JS** rozhraním (s **Side-by-Side porovnaním 2 modelov**) a lokálnymi LLM modelmi cez **Ollama** (`qwen2.5:7b`, `qwen2.5:3b`, `llama3.2:3b`).

---

## 📖 Obsah

- [Prehľad projektu](#-prehľad-projektu)
- [Prečo Hybrid Ontology-RAG?](#-prečo-hybrid-ontology-rag)
- [Architektúra systému](#-architektúra-systému)
- [Ako to celé funguje (Pipeline krok za krokom)](#-ako-to-celé-funguje-pipeline-krok-za-krokom)
- [Prehľad 10 PDF dokumentov v `./PDF/`](#-prehľad-10-pdf-dokumentov-v-pdf)
- [Použité technológie a modely](#-použité-technológie-a-modely)
- [Štruktúra repozitára](#-štruktúra-repozitára)
- [Inštalácia a spustenie](#-inštalácia-a-spustenie)
- [Používateľské rozhranie (Web UI)](#-používateľské-rozhranie-web-ui)
- [Ukážkové dopyty a testovanie](#-ukážkové-dopyty-a-testovanie)

---

## 💡 Prehľad projektu

Tradičné RAG systémy indexujú iba voľný text z dokumentov. Pri otázkach vyžadujúcich formálne logické uvažovanie nad hierarchiou, obmedzeniami alebo zákazmi (napr. *„Prečo drevodom nemôže použiť betón?“* alebo *„Aký je rozdiel medzi elektrikárom a inštalatérom?“*) klasický vektorový RAG často zlyháva alebo halucinuje, pretože nepozná štruktúrovanú schému domény.

Tento projekt implementuje **Hybrid Ontology-RAG**, ktorý spája:
1. **Formálnu OWL ontológiu stavebnej firmy** (`stavebna_firma_ontology - kópia.owl`) – **50 tried**, **12 vlastností**, tranzitívnu dedičnosť (`rdfs:subClassOf`), obmedzenia (`owl:Restriction`), disjunktnosť (`owl:disjointWith`), inverzné vlastnosti (`owl:inverseOf`) a ekvivalentné triedy (`owl:equivalentClass`).
2. **Kolekciu 10 technických PDF dokumentov** (`./PDF/`) – **23 strán** detailných špecifikácií, rozpočtov, personálnych matíc, strojového parku, dodávateľských SLA a fáz výstavby.
3. **Lokálne LLM modely cez Ollama (`qwen2.5:7b`, `qwen2.5:3b`, `llama3.2:3b`)** – 100 % privátne, offline generovanie odpovedí s podporou **Side-by-Side porovnania 2 modelov**, citáciou presných zdrojov a viacvrstvovým guardrailom proti halucináciám.

---

## 🧠 Prečo Hybrid Ontology-RAG?

```
┌────────────────────────────────────────┐      ┌────────────────────────────────────────┐
│          Klasický Vektorový RAG        │      │       Náš Hybrid Ontology-RAG          │
├────────────────────────────────────────┤      ├────────────────────────────────────────┤
│ • Vyhľadáva iba textovú podobnosť      │      │ • Spája Dual TF-IDF, RRF a OWL graf    │
│ • Nerozumie logickým zákazom (Disjoint)│      │ • Pozná disjunktnosť (Wood vs Concrete)│
│ • Nerozumie hierarchii podtried        │      │ • Automaticky expanduje nadtriedy      │
│ • Ignoruje formálne obmedzenia (Axioms)│      │ • Verbalizuje OWL axiómy priamo pre LLM│
│ • Halucinuje pri out-of-domain otázkach│      │ • Empty-Context Guardrail + XML prompt │
└────────────────────────────────────────┘      └────────────────────────────────────────┘
```

---

## 🏛️ Architektúra systému

```mermaid
flowchart TD
    subgraph DataSources["1. Dátové zdroje"]
        OWL["OWL Ontológia\n(stavebna_firma_ontology - kópia.owl)\n50 Tried · 12 Vlastností"]
        PDFs["Priečinok ./PDF/\n10 Technických PDF\n(23 strán textu a tabuliek)"]
    end

    subgraph Indexing["2. Spracovanie a indexovanie (ontology_parser.py + rag_engine.py)"]
        Parser["RDF/XML Parser & Verbalizér\n62 OWL axióm · 162 regex vzorov \\b...\\b"]
        Chunker["PDF Chunking (pymupdf)\n76 chunkov (850 znakov, 150 overlap)"]
        Tagging["Ontologické značkovanie (Tagging)\n+ tranzitívna expanzia tried"]
        VecStore[("Dual TF-IDF + Grafový Index\nSlovné 1-2 gramy + Znakové 3-5 gramy")]
    end

    subgraph Retrieval["3. Dvojstupňové vyhľadávanie & Guardrail"]
        Query["Otázka používateľa (EN)\n+ Follow-up Entity Carry-Over"]
        Stage1["Stage 1: RRF (k=60) + OWL Graf Expanzia"]
        Stage2["Stage 2: Keyword Reranking\n+ Prah relevancie (0.08 / 0.12)"]
        Guard{"has_relevant_context?"}
        Refusal["Deterministické odmietnutie\nNO_CONTEXT_RESPONSE (bez LLM)"]
        Prompt["XML Prompt Builder + Token Budget\n(<owl_context>, <pdf_context>)"]
    end

    subgraph Serving["4. Backend (server.py) & Frontend (./frontend/)"]
        API["FastAPI + SSE Streaming\n/api/chat & /api/chat/compare"]
        LLM["Lokálna Ollama (localhost:11434)\nqwen2.5:7b · qwen2.5:3b · llama3.2:3b"]
        UI["HTML5 / CSS3 / Vanilla JS (localhost:8000)\nChat · Side-by-Side · PDFs · OWL Explorer"]
    end

    OWL --> Parser --> VecStore
    PDFs --> Chunker --> Tagging --> VecStore

    Query --> Stage1 --> Stage2 --> Guard
    VecStore --> Stage1
    Guard -- "Nie (Out-of-Domain)" --> Refusal --> API
    Guard -- "Áno" --> Prompt --> LLM --> API --> UI
```

---

## ⚙️ Ako to celé funguje (Pipeline krok za krokom)

### 1. Parsovanie a verbalizácia ontológie (`ontology_parser.py`)
- Načíta súbor `stavebna_firma_ontology - kópia.owl` priamym XML parserom bez závislosti na JVM reasoneroch (HermiT/Pellet).
- Deduplikuje axiómy, používa `collections.deque` na $O(1)$ prechádzanie grafu a materializuje:
  - **Hierarchiu tried:** `EuroveaTower` $\sqsubseteq$ `ApartmentBuilding` $\sqsubseteq$ `ResidentialProject` $\sqsubseteq$ `BuildingProject` $\sqsubseteq$ `Project`.
  - **Existenčné a univerzálne obmedzenia:** `usesMaterial some Concrete`, `usesMaterial only Wood`.
  - **Ekvivalentné triedy:** `ManagementRole ≡ SiteManager ⊔ Architect`, `ManualWorker ≡ Electrician ⊔ Plumber`.
  - **Disjunktnosť:** `Concrete` je disjunktný s `Wood` a `Glass`; `ConstructionPhase` s `Material` a `ConstructionMachine`.
  - **Časové intervaly (`year`):** `HistoricalProject` ($< 1950$), `MidCenturyProject` ($1950 - 2000$), `ModernProject` ($\ge 2000$), `FutureProject` ($\ge 2027$).
- Predkompiluje **162 word-boundary regex vzorov (`\b...\b`)**, ktoré spoľahlivo detegujú entity bez falošných zhôd na podreťazcoch (napr. `"firm"` v `"confirm"`).

### 2. Chunking a ontologické značkovanie PDF (`rag_engine.py`)
- Bezpečne načíta všetkých 10 PDF dokumentov z `./PDF/` cez kontextový manažér `with pymupdf.open(path)`.
- Rozdelí text po stranách (kvôli presnej citácii strany) na **76 chunkov** (`chunk_size=850` znakov $\approx 170-210$ tokenov, `chunk_overlap=150` znakov).
- Každý chunk automaticky otaguje detegovanými OWL triedami a ich tranzitívnymi nadtriedami.

### 3. Dvojstupňové vyhľadávanie, RRF a Guardrail
1. **Ontology Query Expansion + Follow-up Carry-Over:** Rozpozná OWL entity v otázke a rozšíri dopyt o nadtriedy, podtriedy a reštrikcie. Pri krátkych nadväzujúcich otázkach ($\le 10$ slov) prenesie entity z predošlej odpovede.
2. **Stage 1 (Dual TF-IDF + RRF `k=60`):** Skombinuje kosínusovú podobnosť pôvodného dopytu, expandovaného dopytu (1–2 gramy) a znakových 3–5 gramov cez Reciprocal Rank Fusion + normalizovaný prekryv s OWL grafom.
3. **Stage 2 (Reranking & Thresholding):** Top kandidátov prehodnotí podľa pokrytia kľúčových slov dopytu a výsledné skóre normalizuje do `[0.0, 1.0]`.
4. **Empty-Context Guardrail:** Ak žiadny PDF chunk (`min_pdf_score=0.08`) ani OWL axióma (`min_owl_score=0.12`) neprejde prahom relevancie, systém **nevolá LLM** a vráti deterministické odmietnutie (`NO_CONTEXT_RESPONSE`).

### 4. XML Prompting, Token Budgeting a SSE Streaming (`server.py`)
- `build_messages()` zabalí kontext do XML blokov (`<owl_context>`, `<pdf_context>`, `<user_question>`) na ochranu proti prompt injection, zakáže použitie externých predtrénovaných znalostí a stráži rozpočet `num_ctx` (predvolene `8192` tokenov) orezaním najstaršej histórie.
- **FastAPI** streamuje odpovede cez Server-Sent Events (`/api/chat` pre jeden model, `/api/chat/compare` pre sekvenčné porovnanie dvoch modelov nad identickým kontextom).

---

## 📑 Prehľad 10 PDF dokumentov v `./PDF/`

Všetkých 10 dokumentov bolo vygenerovaných skriptom `generate_pdfs.py` pre fiktívnu firmu **ApexBuild Construction Corp.**:

| Súbor | Rozsah | Kľúčové témy | Pokryté triedy z ontológie |
|---|---|---|---|
| `01_company_profile_and_organization.pdf` | 3 strany | Profil firmy, divízie, obraty, register klientov (CUST-101 až 105) a časové obdobia. | `ConstructionCompany`, `Customer`, `Employee`, `ManagementRole`, `ProjectPeriod`, `hasCustomer`, `hasEmployee`, `hasProject` |
| `02_employee_roles_and_safety_manual.pdf` | 3 strany | Kompetenčná matica zamestnancov, rozdiel `Electrician` vs. `Plumber`, BOZP smernice. | `SiteManager`, `Architect`, `Designer`, `ConstructionWorker`, `ManualWorker`, `Electrician`, `Plumber`, `worksOn` |
| `03_residential_projects_catalog.pdf` | 2 strany | Rezidenčné stavby, vila `FamilyHouseExample` (2026) a drevodomy `WoodenHouse`. | `ResidentialProject`, `FamilyHouse`, `FamilyHouseExample`, `WoodenHouse`, `ModernProject`, `year` |
| `04_eurovea_tower_and_apartments.pdf` | 2 strany | Prípadová štúdia `EuroveaTower` (2023, 168 m, 46 poschodí), betón C60/75, žeriavy a rozpočet €115M. | `ApartmentBuilding`, `EuroveaTower`, `FamousProject`, `Concrete`, `Crane`, `usesMaterial`, `usesMachine` |
| `05_commercial_and_office_buildings.pdf` | 2 strany | Komerčné a administratívne budovy, architekti, porovnanie `EmpireStateBuilding` (1931) a moderných stavieb. | `CommercialProject`, `OfficeBuilding`, `EmpireStateBuilding`, `HistoricalProject`, `Architect`, `Steel` |
| `06_industrial_and_reconstruction_projects.pdf` | 2 strany | Priemyselné haly, rekonštrukcie (`MidCenturyProject`) a plánované projekty 2027–2029 (`FutureProject`). | `IndustrialProject`, `Reconstruction`, `MidCenturyProject`, `FutureProject`, `BuildingProject` |
| `07_construction_materials_specification.pdf` | 2 strany | Normy 6 podtried materiálov, pevnosti, laboratórne skúšky a disjunktnosť (`Concrete` vs. `Wood`/`Glass`). | `Material`, `Concrete`, `Brick`, `Steel`, `Wood`, `Insulation`, `Glass`, `usesMaterial`, `owl:disjointWith` |
| `08_suppliers_and_procurement_policy.pdf` | 2 strany | Register 6 schválených dodávateľov (SUP-01 až 06) a 60/90-minútové SLA okno pre čerstvý betón. | `Supplier`, `Material`, `Concrete`, `suppliesMaterial` |
| `09_heavy_machinery_fleet_and_operations.pdf` | 2 strany | Strojový park (EXC-01 až TRK-01), inverzné vlastnosti `usesMachine` $\leftrightarrow$ `belongsToProject`, veterné limity. | `ConstructionMachine`, `Excavator`, `Crane`, `Loader`, `Truck`, `usesMachine`, `belongsToProject` |
| `10_construction_phases_and_workflows.pdf` | 3 strany | 4 fázy výstavby (`Planning`, `Foundation`, `StructuralWork`, `FinishingWork`), kontrolné brány QG-1 až QG-4. | `ConstructionPhase`, `Planning`, `Foundation`, `StructuralWork`, `FinishingWork` |

---

## 🛠️ Použité technológie a modely

- **Lokálne LLM (cez Ollama):** [`qwen2.5:7b`](https://ollama.com/library/qwen2.5:7b) (predvolený), [`qwen2.5:3b`](https://ollama.com/library/qwen2.5:3b), [`llama3.2:3b`](https://ollama.com/library/llama3.2:3b) na `http://localhost:11434`.
- **Backend API:** **FastAPI** + **Uvicorn** + **Pydantic** (REST + SSE streaming).
- **Web Frontend:** Čistý **HTML5 / CSS3 / Vanilla JS** bez externých CDN závislostí (100 % offline, Dark/Light téma, XSS ochrana cez `escapeHtml`).
- **PDF Engine:** **PyMuPDF (`pymupdf`)** s modulom `Story` pre generovanie a extrakciu textu.
- **Ontology Parser:** Vlastný RDF/XML parser pre OWL 2 DL (`xml.etree.ElementTree`, `collections.deque`, `re`).
- **Retrieval & Ranking:** **Scikit-Learn** (Dual TF-IDF matice + kosínusová podobnosť) + RRF (`k=60`) + grafové uvažovanie.

---

## 📁 Štruktúra repozitára

```text
├── PDF/                                         # 10 vygenerovaných PDF dokumentov (23 strán v EN)
│   ├── 01_company_profile_and_organization.pdf
│   ├── ...
│   └── 10_construction_phases_and_workflows.pdf
├── frontend/                                    # Samostatný HTML/CSS/JS frontend (100 % offline)
│   ├── index.html                               # Štruktúra chatu, Compare Mode, PDF & OWL prehliadač
│   ├── styles.css                               # Moderné štýly (Dark/Light mode, responzívny layout)
│   └── app.js                                   # SSE streaming klient, Markdown renderer, stav UI
├── stavebna_firma_ontology - kópia.owl          # Zdrojová OWL ontológia (50 tried, 12 vlastností)
├── server.py                                    # FastAPI backend + SSE endpointy (localhost:8000)
├── rag_engine.py                                # Hybridný RAG engine (TF-IDF, RRF, reranking, guardrail)
├── ontology_parser.py                           # RDF/XML parser, verbalizér a regex matcher (\b...\b)
├── generate_pdfs.py                             # Generátor 10 viacstranových PDF dokumentov
├── requirements.txt                             # Zoznam Python závislostí
├── basics.md                                    # Stručný technický ťahák k RAG systému
├── questions.md                                 # 10 overených testovacích otázok (vrátane guardraila)
├── start.md                                     # Rýchly návod na spustenie, zastavenie a porty
├── zadanie3.md                                  # Dokumentácia návrhu a architektúry zadania
└── README.md                                    # Tento prehľadový dokument pre GitHub
```

---

## 🚀 Inštalácia a spustenie

### 1. Klonovanie repozitára a inštalácia knižníc
```bash
git clone https://github.com/your-username/construction-ontology-rag.git
cd construction-ontology-rag

pip install -r requirements.txt
```

### 2. Stiahnutie lokálnych modelov v Ollame
Nainštalujte [Ollamu](https://ollama.ai/) a stiahnite odporúčané modely (predvolený 7B + dva menšie 3B modely na Side-by-Side porovnanie):
```bash
ollama pull qwen2.5:7b
ollama pull qwen2.5:3b
ollama pull llama3.2:3b
```

### 3. Spustenie webovej aplikácie (FastAPI + HTML UI)
```bash
uvicorn server:app --reload --port 8000
```
Aplikáciu otvorte v prehliadači na:
* **Webové rozhranie:** 👉 **[http://localhost:8000](http://localhost:8000)**
* **Swagger API dokumentácia:** **[http://localhost:8000/docs](http://localhost:8000/docs)**

---

## 🖥️ Používateľské rozhranie (Web UI)

1. **💬 AI Chat Assistant:**
   * Real-time streamovanie odpovedí s tlačidlom **Stop**, prepínačom **Dark / Light Mode** a 6 rýchlymi ukážkovými témami.
   * Živé nastavenia v bočnom paneli: výber modelu, `Temperature` (predvolene `0.1`), `Context Size` (`2k–32k`), `Top-K PDF/OWL`, `Min Relevance Threshold` (`0.08`), prepínač *OWL Ontology Reasoning*, `Chunk Size / Overlap` + tlačidlo **Rebuild Vector Index**.
   * Rozbaľovací panel **📚 View Sources & Ontology Context** so záložkami *PDF Sources*, *OWL Ontology Rules* a *Reasoning Path*.
2. **⚖️ Side-by-Side Compare Mode:**
   * Prepínač **⚖️ Compare 2 Models** odošle identický RAG kontext dvom zvoleným modelom (napr. `qwen2.5:7b` vs. `qwen2.5:3b`), zobrazí odpovede vedľa seba, zmeria čas generovania, `~tok/s`, pomer rýchlosti a overí prítomnosť PDF/OWL citácií.
3. **📄 PDF Documents & 🧬 OWL Ontology Explorer:**
   * Inšpektor všetkých 10 PDF dokumentov (strany, chunky, tagy) a interaktívny filter 50 OWL tried a 12 vlastností.

---

## 🧪 Ukážkové dopyty a testovanie

Kompletnú sadu **10 overených testovacích otázok** nájdete v súbore [`questions.md`](file:///Users/kristianragancik/Documents/SaSW/RAG/questions.md) a stručný technický ťahák v [`basics.md`](file:///Users/kristianragancik/Documents/SaSW/RAG/basics.md).

| Otázka pre systém (EN) | Čo systém overuje a ako uvažuje |
|---|---|
| **"What is the formal OWL difference between Electrician and Plumber?"** | Overí rozdiel medzi `worksOn some BuildingProject` a `worksOn some ResidentialProject`, ekvivalentnú triedu `ManualWorker` a zamestnancov (Jozef Marek vs. Milan Krátky) z PDF `02`. |
| **"Why can a WoodenHouse not use Concrete?"** | Spojí univerzálnu reštrikciu `WoodenHouse` (`usesMaterial only Wood`) s axiómou `Concrete owl:disjointWith Wood` a projektom Tatry CLT z PDF `03`. |
| **"Give me a complete technical overview of EuroveaTower."** | Zjednotí `FamousProject` + `ApartmentBuilding` (`year = 2023` $\rightarrow$ `ModernProject`) s výškou 168 m, 46 poschodiami, 65 000 m³ betónu C60/75, žeriavmi Liebherr a rozpočtom €115M z PDF `04`. |
| **"How do I bake a chocolate cake with strawberries?"** | Overí **Empty-Context Guardrail** – skóre pod prahom `0.08`, LLM sa nevolá a vráti sa bezpečné odmietnutie bez halucinácií. |

---

## 📜 Licencia

Tento projekt vznikol v rámci akademického zadania pre predmet Softvérové a sémantické weby (SaSW). Kód a dokumentácia sú voľne dostupné pre študijné a výskumné účely.
