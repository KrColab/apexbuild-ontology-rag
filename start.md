# Návod na spustenie a zastavenie RAG aplikácie

Tento dokument slúži ako rýchly sprievodca, ako kedykoľvek spustiť alebo vypnúť aplikáciu **ApexBuild Construction Ontology RAG** (samostatný HTML/CSS/JS frontend + FastAPI backend).

---

## 🚀 Rýchle spustenie (HTML Frontend + FastAPI na `localhost:8000`)

### Krok 1: Uistite sa, že beží Ollama a sú stiahnuté modely
Ollama beží väčšinou automaticky na pozadí v macOS lište. Pre overenie alebo stiahnutie všetkých 3 modelov (hlavný 7B + dva menšie 3B modely pre **⚖️ Side-by-Side Compare Mode**) zadajte v Termináli:
```bash
ollama pull qwen2.5:7b
ollama pull qwen2.5:3b
ollama pull llama3.2:3b
ollama list
```
*(ak Ollama už beží a modely sú stiahnuté, netreba robiť nič).*

---

### Krok 2: Prejdite do priečinka projektu a spustite FastAPI server
V Termináli zadajte:
```bash
cd /Users/kristianragancik/Documents/SaSW/RAG
uvicorn server:app --reload --port 8000
```

Po spustení otvorte vo webovom prehliadači adresu:
👉 **[http://localhost:8000](http://localhost:8000)**

* **Frontend:** `frontend/index.html`, `frontend/styles.css`, `frontend/app.js` (podpora **⚖️ Compare 2 Models**, Dark/Light téma, PDF & OWL prehliadač)
* **API dokumentácia (Swagger UI):** [http://localhost:8000/docs](http://localhost:8000/docs)
* **Testovacie otázky a technický ťahák:** [questions.md](./questions.md) · [basics.md](./basics.md) · [README.md](./README.md)

---

## 🛑 Ako aplikáciu vypnúť

1. Prepnite sa do okna **Terminálu**, kde beží `uvicorn server:app ...`.
2. Stlačte klávesovú skratku **`Ctrl + C`**.
3. Server sa okamžite ukončí a uvoľní port `8000`.

---

## ⚡ Užitočné príkazy a riešenie problémov

### 1. Ak je port 8000 obsadený
Ak zostal starý proces bežať na pozadí, uvoľníte ho príkazom:
```bash
lsof -ti:8000 | xargs kill -9
```

### 2. Spustenie na inom porte
Ak chcete aplikáciu spustiť na inom porte (napr. `8080`):
```bash
uvicorn server:app --port 8080
```

### 3. Prebudovanie / opätovné vygenerovanie 10 PDF dokumentov
Ak by ste v budúcnosti chceli vygenerovať PDF súbory nanovo:
```bash
python3 generate_pdfs.py
```
*(Potom v aplikácii v ľavom paneli pod **⚙️ Advanced Parameters** kliknite na **🔄 Rebuild Vector Index**).*
