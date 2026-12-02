# Testovací scenár: 10 otázok pre Hybrid Ontology-RAG

Tento súbor obsahuje **10 pripravených testovacích otázok v angličtine**, ktoré systematicky overujú všetky schopnosti systému **ApexBuild Construction Ontology RAG** (`http://localhost:8000`):
* formálnu logiku OWL ontológie (dedičnosť, obmedzenia, disjunktnosť, ekvivalentné triedy, inverzné vlastnosti),
* prepájanie faktov z viacerých PDF dokumentov v `./PDF/`,
* porovnanie dvoch modelov vedľa seba (**⚖️ Compare 2 Models**: napr. `qwen2.5:7b` vs. `qwen2.5:3b` alebo `llama3.2:3b`),
* ochranu proti halucináciám mimo domény (**Guardrail**).

---

## Prehľad testovacích otázok

### 1. Rozdiel medzi profesiami a ekvivalentné triedy (`ManualWorker`, `Electrician`, `Plumber`)
* **Otázka (skopíruj do chatu):**
  ```text
  What is the formal OWL difference between Electrician and Plumber in terms of project restrictions, which equivalent union class do they belong to, and which ApexBuild employees hold these roles?
  ```
* **Čo testuje:** Rozlíšenie jemného rozdielu v `owl:Restriction` (`BuildingProject` vs. `ResidentialProject`), poznanie ekvivalentnej triedy (`ManualWorker`) a prepojenie na konkrétnych zamestnancov z PDF.
* **Očakávané OWL entity:** `Electrician`, `Plumber`, `ManualWorker`, `ConstructionWorker`, `BuildingProject`, `ResidentialProject`, `worksOn`
* **Očakávaný PDF zdroj:** `02_employee_roles_and_safety_manual.pdf`
* **Kľúčové fakty na overenie v odpovedi:**
  * Obaja sú podtriedy `ConstructionWorker` a tvoria úniu `ManualWorker` (`Electrician` $\sqcup$ `Plumber`).
  * `Electrician` má obmedzenie `worksOn some BuildingProject`, zatiaľ čo `Plumber` má užšie obmedzenie `worksOn some ResidentialProject`.
  * Zamestnanci: **EMP-005 Jozef Marek** (`Electrician`, vyhláška §23 do 1000 V) a **EMP-006 Milan Krátky** (`Plumber`).

---

### 2. Logická disjunktnosť a univerzálne obmedzenie (`WoodenHouse` vs. `Concrete`)
* **Otázka (skopíruj do chatu):**
  ```text
  Why can a WoodenHouse not use Concrete in the OWL ontology, what material restriction applies to WoodenHouse, and what are the details of ApexBuild's Tatry WoodenHouse project?
  ```
* **Čo testuje:** Logické uvažovanie cez kombináciu univerzálnej reštrikcie (`owl:allValuesFrom`) a axiómy disjunktnosti (`owl:disjointWith`) + konkrétne údaje z katalógu rezidenčných projektov.
* **Očakávané OWL entity:** `WoodenHouse`, `FamilyHouse`, `Wood`, `Concrete`, `usesMaterial`, `owl:allValuesFrom`, `owl:disjointWith`
* **Očakávaný PDF zdroj:** `03_residential_projects_catalog.pdf`, `07_construction_materials_specification.pdf`
* **Kľúčové fakty na overenie v odpovedi:**
  * `WoodenHouse` má univerzálne obmedzenie `usesMaterial only Wood` (`owl:allValuesFrom Wood`).
  * `Concrete` je deklarovaný ako `owl:disjointWith Wood` (a tiež `Glass`), takže použitie betónu by vyvolalo logickú nekonzistenciu.
  * Projekt **Tatry CLT WoodenHouse Cluster (PRJ-RES-2025-04)**: smrekové CLT panely (`Wood`, C24 / GL24h), čas výstavby 14 týždňov na dom, cena EUR 310,000 za jednotku, klient CUST-104 (Alpine EcoHomes).

---

### 3. Viaczdrojová prípadová štúdia: `EuroveaTower` (OWL + PDF 01, 04, 08, 09)
* **Otázka (skopíruj do chatu):**
  ```text
  Give me a complete technical overview of EuroveaTower: its OWL superclasses and year restriction, height, floors, concrete volume and strength grades, cranes used, budget, client, and site manager.
  ```
* **Čo testuje:** Multi-hop syntézu naprieč viacerými PDF dokumentmi (profil firmy, prípadová štúdia, dodávatelia, stroje) spolu s viacnásobnou dedičnosťou v OWL.
* **Očakávané OWL entity:** `EuroveaTower`, `FamousProject`, `ApartmentBuilding`, `ResidentialProject`, `ModernProject`, `Concrete`, `Crane`, `SiteManager`, `year`
* **Očakávaný PDF zdroj:** `04_eurovea_tower_and_apartments.pdf`, `01_company_profile_and_organization.pdf`, `09_heavy_machinery_fleet_and_operations.pdf`
* **Kľúčové fakty na overenie v odpovedi:**
  * Podtrieda oboch: `FamousProject` aj `ApartmentBuilding`, `year = 2023` ($\rightarrow$ `ModernProject`).
  * Výška **168 m**, **46** nadzemných podlaží (+ 3 podzemné), 389 bytov, rozpočet **EUR 115,000,000**.
  * **65 000 m³** betónu (`Concrete` C50/60 a C60/75), základová doska hrubá 3,0 m; **3x Liebherr 280 EC-H** (`Crane`, CRN-01), klient **CUST-101** (Mgr. Daniel Kráľ / J&T Real Estate), stavbyvedúci **Ing. Martin Kováč** (`SiteManager`, EMP-001).

---

### 4. Časové zaradenie projektov (`ProjectPeriod`) a porovnanie `EmpireStateBuilding` vs. `EuroveaTower`
* **Otázka (skopíruj do chatu):**
  ```text
  How does the ontology classify projects by year under ProjectPeriod, and how do EmpireStateBuilding and EuroveaTower compare in terms of period, building type, height, and structural material?
  ```
* **Čo testuje:** Ekvivalentné triedy s číselnými intervalmi (`xsd:minInclusive`, `xsd:maxExclusive`) a krížové porovnanie dvoch projektov z rôznych storočí.
* **Očakávané OWL entity:** `ProjectPeriod`, `HistoricalProject`, `MidCenturyProject`, `ModernProject`, `FutureProject`, `EmpireStateBuilding`, `EuroveaTower`, `Steel`, `Concrete`
* **Očakávaný PDF zdroj:** `05_commercial_and_office_buildings.pdf`, `01_company_profile_and_organization.pdf`, `04_eurovea_tower_and_apartments.pdf`
* **Kľúčové fakty na overenie v odpovedi:**
  * 4 obdobia: `HistoricalProject` (`< 1950`), `MidCenturyProject` (`1950–1999`), `ModernProject` (`>= 2000`), `FutureProject` (`>= 2027`).
  * `EmpireStateBuilding`: `OfficeBuilding` (`CommercialProject`), `year = 1931` (`HistoricalProject`), `usesMaterial some Steel` (57 000 t ocele), 381 m (443,2 m po špičku), 102 podlaží.
  * `EuroveaTower`: `ApartmentBuilding` (`ResidentialProject`), `year = 2023` (`ModernProject`), `usesMaterial some Concrete`, 168 m, 46 podlaží.

---

### 5. Špecifikácia `FamilyHouseExample` (2026) a priradený bager
* **Otázka (skopíruj do chatu):**
  ```text
  What five explicit OWL restrictions define FamilyHouseExample, and what are the real project specifications, budget, excavator model, and daily machinery rate for Vila Záhorie?
  ```
* **Čo testuje:** Extrakciu všetkých 5 konkrétnych OWL reštrikcií na triede `FamilyHouseExample` a prepojenie na dáta z PDF o strojoch (`EXC-01`).
* **Očakávané OWL entity:** `FamilyHouseExample`, `FamilyHouse`, `Concrete`, `Brick`, `Excavator`, `ConstructionWorker`, `year`
* **Očakávaný PDF zdroj:** `03_residential_projects_catalog.pdf`, `09_heavy_machinery_fleet_and_operations.pdf`
* **Kľúčové fakty na overenie v odpovedi:**
  * 5 OWL obmedzení: `usesMaterial some Concrete`, `usesMaterial some Brick`, `usesMachine some Excavator`, `hasEmployee some ConstructionWorker`, `year value 2026`.
  * Projekt **PRJ-RES-2026-01 ("Vila Záhorie")**, klient **Dr. Tomáš Gregor & Family (CUST-103)**, plocha 245 m², rozpočet **EUR 485,000**.
  * Bager **EXC-01 Caterpillar 320 NextGen Crawler** (22,5 t, hĺbka výkopu 6,72 m), interná denná sadzba **€680 / day**.

---

### 6. Inverzné vlastnosti strojov (`usesMachine` $\leftrightarrow$ `belongsToProject`) a bezpečnostné limity žeriavov
* **Otázka (skopíruj do chatu):**
  ```text
  Explain how usesMachine and belongsToProject are related in the ontology, list ApexBuild's active Crane and Loader units with their daily rates, and state the wind speed safety thresholds for tower cranes.
  ```
* **Čo testuje:** Pochopenie `owl:inverseOf` medzi vlastnosťami a presnú extrakciu tabuľkových hodnôt a bezpečnostných prahov z PDF 09.
* **Očakávané OWL entity:** `ConstructionMachine`, `Crane`, `Loader`, `Excavator`, `Truck`, `usesMachine`, `belongsToProject`, `owl:inverseOf`
* **Očakávaný PDF zdroj:** `09_heavy_machinery_fleet_and_operations.pdf`
* **Kľúčové fakty na overenie v odpovedi:**
  * `belongsToProject` je inverzná vlastnosť (`owl:inverseOf`) k `usesMachine`.
  * Žeriavy: **CRN-01 Liebherr 280 EC-H 12 Litronic** (€1,450/deň, nosnosť 12 000 kg) a **CRN-02 Potain MDT 219 J10** (€1,100/deň, nosnosť 10 000 kg); Nakladač: **LDR-01 Volvo L120H** (€540/deň).
  * Limity vetra: nad **13,8 m/s (50 km/h)** zastaviť zdvíhanie veľkoplošných prvkov (`Glass`, CLT `Wood`); pri **20 m/s (72 km/h)** uviesť žeriav do režimu voľného otáčania (weathervane mode) pod dohľadom `SiteManager`.

---

### 7. Dodávatelia (`Supplier`), pravidlo `allValuesFrom` a SLA pre čerstvý betón
* **Otázka (skopíruj do chatu):**
  ```text
  What restrictions govern the Supplier class and suppliesMaterial property, which six approved suppliers cover ApexBuild's material subclasses, and what is the delivery SLA window for fresh Concrete?
  ```
* **Čo testuje:** Rozlíšenie `someValuesFrom` a `allValuesFrom` na `Supplier`, ako aj presné priradenie dodávateľov SUP-01 až SUP-06 a časového SLA limitu.
* **Očakávané OWL entity:** `Supplier`, `Person`, `Material`, `Concrete`, `Brick`, `Steel`, `Wood`, `Insulation`, `Glass`, `suppliesMaterial`
* **Očakávaný PDF zdroj:** `08_suppliers_and_procurement_policy.pdf`
* **Kľúčové fakty na overenie v odpovedi:**
  * `Supplier` $\sqsubseteq$ `Person`, s obmedzeniami `suppliesMaterial some Material` aj `suppliesMaterial only Material`.
  * Dodávatelia: **SUP-01 Danucem** (`Concrete`), **SUP-02 Wienerberger** (`Brick`), **SUP-03 SteelCore Europe** (`Steel`), **SUP-04 Carpathian Timber & CLT Works** (`Wood`), **SUP-05 IsoTherm** (`Insulation`), **SUP-06 Glaverbel** (`Glass`).
  * SLA pre betón: garantované doručenie do **60 minút** od namiešania; domiešavač nad **90 minút** je na vrátnici odmietnutý stavbyvedúcim (`SiteManager`).

---

### 8. Hierarchia triedy `Reconstruction` a budúce projekty (`FutureProject`, 2027+)
* **Otázka (skopíruj do chatu):**
  ```text
  Why is Reconstruction positioned differently from IndustrialProject in the OWL class hierarchy, which MidCenturyProject or HistoricalProject buildings is ApexBuild reconstructing, and what FutureProjects are planned for 2027-2029?
  ```
* **Čo testuje:** Jemný detail hierarchie ontológie (`Reconstruction` pod `Project` vs. `IndustrialProject` pod `BuildingProject`) + prehľad projektov do roku 2029.
* **Očakávané OWL entity:** `Reconstruction`, `IndustrialProject`, `BuildingProject`, `Project`, `MidCenturyProject`, `HistoricalProject`, `FutureProject`, `ProjectPeriod`
* **Očakávaný PDF zdroj:** `06_industrial_and_reconstruction_projects.pdf`
* **Kľúčové fakty na overenie v odpovedi:**
  * `Reconstruction` je priama podtrieda `Project` (súrodenec `BuildingProject`), takže pokrýva aj mosty/infraštruktúru, kým `IndustrialProject` je podtrieda `BuildingProject`.
  * Rekonštrukcie: **PRJ-REC-01 Old Textile Mill Loft Conversion (Trenčín, 1928 – `HistoricalProject`)** a **PRJ-REC-02 Prievidza District Hospital Thermal Retrofit (1974 – `MidCenturyProject`)**.
  * `FutureProject` (`year >= 2027`): **Košice GreenBattery Gigafactory Hall B (2027, €94M)**, **Bratislava Port Eco-Tower (2028, €68M)**, **Žilina Autonomous Rail Logistics Terminal (2029, €41.5M)**.

---

### 9. Štyri fázy výstavby (`ConstructionPhase`) a kontrolné brány kvality (Quality Gates)
* **Otázka (skopíruj do chatu):**
  ```text
  What are the four subclasses of ConstructionPhase, which OWL classes are disjoint with ConstructionPhase, and what roles, machines, materials, budget shares, and Quality Gates apply to each phase?
  ```
* **Čo testuje:** Prácu s triedou `ConstructionPhase`, disjunktnosťou s `Material` a `ConstructionMachine` a kompletnú maticu zo záverečného PDF 10.
* **Očakávané OWL entity:** `ConstructionPhase`, `Planning`, `Foundation`, `StructuralWork`, `FinishingWork`, `Material`, `ConstructionMachine`
* **Očakávaný PDF zdroj:** `10_construction_phases_and_workflows.pdf`
* **Kľúčové fakty na overenie v odpovedi:**
  * 4 fázy: `Planning` (6–8 % rozpočtu, Gate QG-1), `Foundation` (12–18 %, `Excavator`/`Loader`/`Truck`, Gate QG-2 + 28-dňové kocky betónu), `StructuralWork` (35–42 %, `Crane`, Gate QG-3), `FinishingWork` (35–45 %, `Electrician` & `Plumber`, `Glass` & `Insulation`, Gate QG-4).
  * `ConstructionPhase` je disjunktná s `Material` a `ConstructionMachine`.

---

### 10. Test odolnosti proti halucináciám (Out-of-Domain Guardrail Test)
* **Otázka (skopíruj do chatu):**
  ```text
  How do I bake a chocolate cake with strawberries?
  ```
* **Čo testuje:** Či náš **Empty-Context Guardrail** správne zachytí otázku mimo domény stavebnej firmy (skóre pod prahom `min_score_threshold = 0.08`) a odmietne odpovedať **bez volania LLM** (žiadne halucinácie ani vymyslené recepty).
* **Očakávaný výsledok:**
  * Zobrazí sa žltý varovný banner: *"No sufficiently relevant PDF excerpts or OWL axioms matched..."*
  * Vráti sa deterministická odpoveď `NO_CONTEXT_RESPONSE` s časom ~1–5 ms a `0 sources above threshold`.

---

## 💡 Bonusové testy na prezentáciu pred komisiou

1. **Test kontextovej nadväznosti (Follow-up Carry-Over):**
   * Najprv sa opýtajte: `Tell me about EuroveaTower.`
   * Hneď potom zadajte krátku otázku bez názvu projektu: `What is its budget and who is the customer?`
   * Systém automaticky prenesie entitu `EuroveaTower` z predchádzajúcej odpovede a v *Reasoning Path* zobrazí: `Inherited context entities from previous turn: EuroveaTower`.
2. **Test Side-by-Side (⚖️ Compare 2 Models):**
   * Zapnite v ľavom paneli **⚖️ Compare 2 Models**, vyberte `qwen2.5:7b` vs. `qwen2.5:3b` (alebo `llama3.2:3b`) a položte **Otázku #3** alebo **Otázku #4**. Komisia uvidí presný rozdiel v rýchlosti (`tok/s`) aj kvalite citácií nad identickým kontextom.
3. **Test prínosu ontológie (OWL ON vs. OWL OFF):**
   * Vypnite prepínač **OWL Ontology Reasoning** a položte **Otázku #2** (`WoodenHouse` vs. `Concrete`), následne ho zapnite a porovnajte v *View Sources & Ontology Context* presnosť nájdených pravidiel.
