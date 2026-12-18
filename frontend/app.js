/**
 * ApexBuild Construction Ontology RAG — Standalone Vanilla JS Client
 * Communicates with FastAPI backend (`server.py`) via REST & Server-Sent Events (SSE).
 */

(() => {
  "use strict";

  const state = {
    history: [], // [{ role: "user" | "assistant", content: string, directEntities?: string[] }]
    pdfs: [],
    ontology: { owl_filename: "", classes: [], properties: [] },
    stats: { owl_classes: 50, owl_properties: 12, pdf_files: 10, pdf_chunks: 76 },
    activeController: null,
    isStreaming: false,
  };

  // ==================== DOM Helpers & Security ====================
  const $ = (id) => document.getElementById(id);

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /**
   * Lightweight, XSS-safe Markdown renderer for assistant answers.
   * Escapes raw HTML first, then formats code blocks, headings, bold, inline code, and lists.
   */
  function renderMarkdown(rawText) {
    const text = String(rawText ?? "")
      .replace(/\r\n/g, "\n")
      .replace(/\u0000/g, "");
    const codeBlocks = [];

    // Extract fenced code blocks before inline formatting
    let processed = text.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
      const idx = codeBlocks.length;
      codeBlocks.push(`<pre><code>${escapeHtml(code.trimEnd())}</code></pre>`);
      return `\u0000CODEBLOCK_${idx}\u0000`;
    });

    processed = escapeHtml(processed);

    // Inline code and bold
    processed = processed.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    processed = processed.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");

    const lines = processed.split("\n");
    const htmlOut = [];
    let inUl = false;
    let inOl = false;

    const closeLists = () => {
      if (inUl) {
        htmlOut.push("</ul>");
        inUl = false;
      }
      if (inOl) {
        htmlOut.push("</ol>");
        inOl = false;
      }
    };

    for (const line of lines) {
      const trimmed = line.trim();

      if (trimmed.startsWith("\u0000CODEBLOCK_") && trimmed.endsWith("\u0000")) {
        closeLists();
        const idx = Number(trimmed.slice(11, -1));
        htmlOut.push(Number.isInteger(idx) && idx >= 0 && idx < codeBlocks.length ? codeBlocks[idx] : "");
        continue;
      }

      if (!trimmed) {
        closeLists();
        continue;
      }

      const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (headingMatch) {
        closeLists();
        const level = headingMatch[1].length;
        htmlOut.push(`<h${level}>${headingMatch[2]}</h${level}>`);
        continue;
      }

      const ulMatch = trimmed.match(/^[-*•]\s+(.+)$/);
      if (ulMatch) {
        if (inOl) {
          htmlOut.push("</ol>");
          inOl = false;
        }
        if (!inUl) {
          htmlOut.push("<ul>");
          inUl = true;
        }
        htmlOut.push(`<li>${ulMatch[1]}</li>`);
        continue;
      }

      const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
      if (olMatch) {
        if (inUl) {
          htmlOut.push("</ul>");
          inUl = false;
        }
        if (!inOl) {
          htmlOut.push("<ol>");
          inOl = true;
        }
        htmlOut.push(`<li>${olMatch[1]}</li>`);
        continue;
      }

      closeLists();
      htmlOut.push(`<p>${trimmed}</p>`);
    }

    closeLists();
    return htmlOut.join("\n");
  }

  // ==================== Theme & Sidebar Navigation ====================
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("apexbuild_theme", theme);
    $("theme-toggle").textContent = theme === "dark" ? "☀️" : "🌙";
  }

  function closeMobileSidebar() {
    $("sidebar").classList.remove("open");
    $("sidebar-backdrop").classList.add("hidden");
  }

  function switchView(viewName) {
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });
    document.querySelectorAll(".view-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === `view-${viewName}`);
    });
    closeMobileSidebar();
  }

  function syncCompareModeUi() {
    const isCompare = $("toggle-compare").checked;
    $("compare-model-b-wrap").classList.toggle("hidden", !isCompare);
    $("label-model-a").textContent = isCompare ? "Model A (Left)" : "Ollama Model";
    updateHeaderBadges();
  }

  function updateHeaderBadges() {
    const isCompare = $("toggle-compare").checked;
    const modelA = $("select-model").value || "qwen2.5:7b";
    const modelB = $("select-model-b").value || "qwen2.5:3b";
    const temp = Number($("input-temperature").value).toFixed(2);
    const ctxK = Math.round(Number($("select-ctx").value) / 1024);

    $("pill-model").textContent = isCompare ? `⚖️ ${modelA} vs ${modelB}` : `🤖 ${modelA}`;
    $("pill-temp").textContent = `🌡️ Temp ${temp}`;
    $("pill-ctx").textContent = `📐 Ctx ${ctxK}k`;
    $("pill-kb").textContent = `📚 ${state.stats.pdf_files} PDFs · ${state.stats.owl_classes} OWL Classes`;
    $("header-subtitle").textContent = `Hybrid Knowledge Graph (OWL) + Document Retrieval (${state.stats.pdf_files} PDFs) in English`;

    $("badge-pdf-count").textContent = String(state.stats.pdf_files);
    $("badge-onto-count").textContent = String(state.stats.owl_classes);
  }

  // ==================== Bootstrap API Data ====================
  async function loadConfig() {
    const resp = await fetch("/api/config");
    if (!resp.ok) throw new Error(`Failed to fetch /api/config (${resp.status})`);
    const data = await resp.json();

    const models = data.models && data.models.length > 0 ? data.models : ["qwen2.5:7b"];
    const modelSelectA = $("select-model");
    const modelSelectB = $("select-model-b");
    modelSelectA.innerHTML = "";
    modelSelectB.innerHTML = "";

    const defaultB = models.find((m) => m !== data.default_model) || models[0];
    for (const m of models) {
      const optA = document.createElement("option");
      optA.value = m;
      optA.textContent = m;
      if (m === data.default_model) optA.selected = true;
      modelSelectA.appendChild(optA);

      const optB = document.createElement("option");
      optB.value = m;
      optB.textContent = m;
      if (m === defaultB) optB.selected = true;
      modelSelectB.appendChild(optB);
    }

    const d = data.defaults || {};
    $("input-temperature").value = d.temperature ?? 0.1;
    $("val-temperature").textContent = Number($("input-temperature").value).toFixed(2);
    $("select-ctx").value = String(d.num_ctx ?? 8192);
    $("toggle-ontology").checked = d.use_ontology_expansion ?? true;
    $("input-topk-pdf").value = d.top_k_pdf ?? 5;
    $("input-topk-owl").value = d.top_k_owl ?? 6;
    $("input-max-tokens").value = d.num_predict ?? 1024;
    $("val-max-tokens").textContent = String($("input-max-tokens").value);
    $("input-top-p").value = d.top_p ?? 0.9;
    $("val-top-p").textContent = Number($("input-top-p").value).toFixed(2);
    $("input-threshold").value = d.min_score_threshold ?? 0.08;
    $("val-threshold").textContent = Number($("input-threshold").value).toFixed(2);
    $("input-chunk-size").value = d.chunk_size ?? 850;
    $("input-chunk-overlap").value = d.chunk_overlap ?? 150;
    $("input-system-prompt").value = data.default_system_prompt || "";

    state.stats = data.stats || state.stats;
    syncChunkConstraints();
    updateHeaderBadges();
  }

  async function loadPdfs() {
    const resp = await fetch("/api/pdfs");
    if (!resp.ok) throw new Error(`Failed to fetch /api/pdfs (${resp.status})`);
    const data = await resp.json();
    state.pdfs = data.files || [];

    $("pdf-lib-count").textContent = String(data.total_files || state.pdfs.length);
    $("pdf-lib-summary").textContent =
      `All ${data.total_files} documents (${data.total_pages} pages total) are chunked into ` +
      `${data.total_chunks} segments and tagged with OWL ontology classes.`;

    const select = $("pdf-select");
    select.innerHTML = "";
    for (const f of state.pdfs) {
      const opt = document.createElement("option");
      opt.value = f.filename;
      opt.textContent = `${f.filename} (${f.pages}p · ${f.chunks} chunks)`;
      select.appendChild(opt);
    }

    if (state.pdfs.length > 0) {
      await renderSelectedPdf(state.pdfs[0].filename);
    } else {
      $("pdf-chunks-list").innerHTML = `<p class="muted-text">No PDFs indexed in ./PDF/.</p>`;
    }
  }

  async function renderSelectedPdf(filename) {
    const resp = await fetch(`/api/pdfs/${encodeURIComponent(filename)}`);
    if (!resp.ok) return;
    const data = await resp.json();
    const file = data.file;

    $("metric-pdf-pages").textContent = String(file.pages);
    $("metric-pdf-chunks").textContent = String(file.chunks);
    $("metric-pdf-chars").textContent = Number(file.chars || 0).toLocaleString();

    const pills = (file.matched_classes || [])
      .map((cls) => `<span class="onto-pill">${escapeHtml(cls)}</span>`)
      .join("");
    $("pdf-linked-classes").innerHTML = `<strong>Linked OWL Ontology Classes:</strong> &nbsp; ${pills}`;

    const chunksHtml = (data.chunks || [])
      .map((chunk) => {
        const tags = (chunk.ontology_classes || [])
          .map((c) => `<span class="onto-pill">${escapeHtml(c)}</span>`)
          .join("");
        return `
          <article class="context-card">
            <div class="context-card-header">
              <span>📑 ${escapeHtml(chunk.id)} &nbsp;·&nbsp; Page ${Number(chunk.page)} (Segment ${Number(chunk.chunk_index_on_page)})</span>
            </div>
            <div style="margin-bottom: 6px;">${tags}</div>
            <div class="context-body">${escapeHtml(chunk.text)}</div>
          </article>
        `;
      })
      .join("");
    $("pdf-chunks-list").innerHTML = chunksHtml;
  }

  async function loadOntology() {
    const resp = await fetch("/api/ontology");
    if (!resp.ok) throw new Error(`Failed to fetch /api/ontology (${resp.status})`);
    const data = await resp.json();
    state.ontology = data;

    $("onto-filename").textContent = data.owl_filename || "construction_company.owl";
    const typeSelect = $("onto-type-select");
    typeSelect.options[0].textContent = `Classes (${(data.classes || []).length})`;
    typeSelect.options[1].textContent = `Properties (${(data.properties || []).length})`;
    renderOntologyList();
  }

  function renderOntologyList() {
    const q = ($("onto-search").value || "").trim().toLowerCase();
    const mode = $("onto-type-select").value;
    const container = $("onto-list");

    if (mode === "classes") {
      const filtered = (state.ontology.classes || []).filter(
        (c) => !q || c.verbalized_text.toLowerCase().includes(q) || c.name.toLowerCase().includes(q)
      );
      if (filtered.length === 0) {
        container.innerHTML = `<p class="muted-text">No OWL classes match your filter.</p>`;
        return;
      }
      container.innerHTML = filtered
        .map((c) => {
          const sups = c.superclasses && c.superclasses.length > 0 ? c.superclasses.join(", ") : "owl:Thing";
          return `
            <details class="onto-accordion">
              <summary>🧬 ${escapeHtml(c.name)} &nbsp;—&nbsp; subclass of <code>${escapeHtml(sups)}</code></summary>
              <pre>${escapeHtml(c.verbalized_text)}</pre>
            </details>
          `;
        })
        .join("");
    } else {
      const filtered = (state.ontology.properties || []).filter(
        (p) => !q || p.verbalized_text.toLowerCase().includes(q) || p.name.toLowerCase().includes(q)
      );
      if (filtered.length === 0) {
        container.innerHTML = `<p class="muted-text">No OWL properties match your filter.</p>`;
        return;
      }
      container.innerHTML = filtered
        .map(
          (p) => `
            <details class="onto-accordion">
              <summary>🔗 ${escapeHtml(p.name)} &nbsp;(<code>${escapeHtml(p.prop_type)}</code>)</summary>
              <pre>${escapeHtml(p.verbalized_text)}</pre>
            </details>
          `
        )
        .join("");
    }
  }

  // ==================== Chunk Validation & Reindex ====================
  function syncChunkConstraints() {
    const chunkSizeEl = $("input-chunk-size");
    const overlapEl = $("input-chunk-overlap");
    const chunkSize = Math.max(300, Math.min(2000, Number(chunkSizeEl.value) || 850));
    const maxOverlap = Math.max(0, chunkSize - 50);
    overlapEl.max = String(maxOverlap);
    if (Number(overlapEl.value) > maxOverlap) {
      overlapEl.value = String(maxOverlap);
    }
  }

  async function handleReindex() {
    syncChunkConstraints();
    const btn = $("btn-reindex");
    const statusEl = $("reindex-status");
    const chunkSize = Number($("input-chunk-size").value) || 850;
    const chunkOverlap = Number($("input-chunk-overlap").value) || 150;

    btn.disabled = true;
    statusEl.textContent = "Rebuilding index...";
    try {
      const resp = await fetch("/api/reindex", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chunk_size: chunkSize, chunk_overlap: chunkOverlap }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.detail || "Reindex failed");
      }
      state.stats = data.stats;
      updateHeaderBadges();
      await loadPdfs();
      statusEl.textContent = `✅ Indexed ${data.stats.pdf_chunks} PDF chunks & ${data.stats.owl_classes} OWL classes.`;
    } catch (err) {
      statusEl.textContent = `⚠️ ${err.message}`;
    } finally {
      btn.disabled = false;
    }
  }

  // ==================== Sources Drawer Builder ====================
  function buildSourcesDrawer(retrievalRes) {
    const ontoExp = retrievalRes.ontology_expansion || {};
    const pdfResults = retrievalRes.pdf_results || [];
    const owlResults = retrievalRes.owl_results || [];
    const directEntities = ontoExp.direct_entities || [];
    const notes = ontoExp.reasoning_notes || [];

    if (pdfResults.length === 0 && owlResults.length === 0) {
      return null;
    }

    const details = document.createElement("details");
    details.className = "sources-drawer";

    const summary = document.createElement("summary");
    summary.textContent = `📚 View Sources & Ontology Context · ${pdfResults.length} PDF Excerpts · ${owlResults.length} OWL Rules`;
    details.appendChild(summary);

    const inner = document.createElement("div");
    inner.className = "sources-inner";

    if (directEntities.length > 0) {
      const detectedDiv = document.createElement("div");
      detectedDiv.className = "detected-row";
      const pills = directEntities.map((e) => `<span class="onto-pill">${escapeHtml(e)}</span>`).join("");
      detectedDiv.innerHTML = `<strong>Detected Ontology Entities:</strong> &nbsp; ${pills}`;
      inner.appendChild(detectedDiv);
    }

    const uid = `src_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
    const tabsBar = document.createElement("div");
    tabsBar.className = "sources-tabs";
    tabsBar.innerHTML = `
      <button class="src-tab-btn active" type="button" data-tab="${uid}_pdf">📄 PDF Sources (${pdfResults.length})</button>
      <button class="src-tab-btn" type="button" data-tab="${uid}_owl">🧬 OWL Ontology Rules (${owlResults.length})</button>
      <button class="src-tab-btn" type="button" data-tab="${uid}_reason">🧠 Reasoning Path (${notes.length})</button>
    `;
    inner.appendChild(tabsBar);

    // Panel 1: PDF Excerpts
    const panelPdf = document.createElement("div");
    panelPdf.id = `${uid}_pdf`;
    panelPdf.className = "src-tab-panel active";
    panelPdf.innerHTML =
      pdfResults.length > 0
        ? pdfResults
            .map((item, idx) => {
              const tags = (item.ontology_classes || [])
                .slice(0, 6)
                .map((c) => `<span class="onto-pill">${escapeHtml(c)}</span>`)
                .join("");
              return `
                <div class="context-card">
                  <div class="context-card-header">
                    <span>📄 [${idx + 1}] ${escapeHtml(item.source)} &nbsp;·&nbsp; Page ${Number(item.page)}</span>
                    <span class="score-pill">Relevance: ${Number(item.score || 0).toFixed(2)}</span>
                  </div>
                  <div style="margin-bottom: 6px;">${tags}</div>
                  <div class="context-body">${escapeHtml(item.text)}</div>
                </div>
              `;
            })
            .join("")
        : `<p class="muted-text">No PDF chunks met the minimum relevance threshold.</p>`;

    // Panel 2: OWL Rules
    const panelOwl = document.createElement("div");
    panelOwl.id = `${uid}_owl`;
    panelOwl.className = "src-tab-panel";
    panelOwl.innerHTML =
      owlResults.length > 0
        ? owlResults
            .map(
              (item, idx) => `
                <div class="context-card">
                  <div class="context-card-header">
                    <span>🧬 [${idx + 1}] OWL ${escapeHtml(item.entity_name)}</span>
                    <span class="score-pill">Score: ${Number(item.score || 0).toFixed(2)}</span>
                  </div>
                  <div class="context-body mono">${escapeHtml(item.text)}</div>
                </div>
              `
            )
            .join("")
        : `<p class="muted-text">No OWL axioms met the minimum relevance threshold.</p>`;

    // Panel 3: Reasoning Notes
    const panelReason = document.createElement("div");
    panelReason.id = `${uid}_reason`;
    panelReason.className = "src-tab-panel";
    if (notes.length > 0) {
      const itemsHtml = notes.map((n) => `<li>${renderMarkdown(n)}</li>`).join("");
      panelReason.innerHTML = `<ul class="reasoning-list">${itemsHtml}</ul>`;
    } else {
      panelReason.innerHTML = `<p class="muted-text">No direct ontology class names were triggered in this query.</p>`;
    }

    inner.appendChild(panelPdf);
    inner.appendChild(panelOwl);
    inner.appendChild(panelReason);

    tabsBar.addEventListener("click", (e) => {
      const btn = e.target.closest(".src-tab-btn");
      if (!btn) return;
      const targetId = btn.dataset.tab;
      tabsBar.querySelectorAll(".src-tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
      [panelPdf, panelOwl, panelReason].forEach((p) => p.classList.toggle("active", p.id === targetId));
    });

    details.appendChild(inner);
    return details;
  }

  // ==================== Chat Streaming ====================
  function scrollChatToBottom() {
    const scroller = $("chat-scroll");
    scroller.scrollTop = scroller.scrollHeight;
  }

  function appendMessageBubble(role, initialText = "") {
    const row = document.createElement("div");
    row.className = `msg-row ${role}`;

    const avatar = document.createElement("div");
    avatar.className = "msg-avatar";
    avatar.textContent = role === "user" ? "🧑" : "🤖";

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";

    const contentDiv = document.createElement("div");
    contentDiv.className = "msg-content";
    contentDiv.innerHTML = role === "user" ? renderMarkdown(initialText) : "";
    bubble.appendChild(contentDiv);

    row.appendChild(avatar);
    row.appendChild(bubble);
    $("chat-messages").appendChild(row);
    scrollChatToBottom();

    return { row, bubble, contentDiv };
  }

  function getFallbackEntities(query) {
    if (query.trim().split(/\s+/).length > 10) {
      return null;
    }
    for (let i = state.history.length - 1; i >= 0; i -= 1) {
      const item = state.history[i];
      if (item.role === "assistant" && Array.isArray(item.directEntities) && item.directEntities.length > 0) {
        return item.directEntities;
      }
    }
    return null;
  }

  function setStreamingState(active) {
    state.isStreaming = active;
    $("btn-send").disabled = active;
    $("btn-stop").classList.toggle("hidden", !active);
  }

  function buildBaseRagPayload(query, priorHistory, fallbackEntities) {
    return {
      query,
      history: priorHistory,
      fallback_entities: fallbackEntities,
      temperature: Number($("input-temperature").value),
      num_ctx: Number($("select-ctx").value),
      num_predict: Number($("input-max-tokens").value),
      top_p: Number($("input-top-p").value),
      top_k_pdf: Number($("input-topk-pdf").value),
      top_k_owl: Number($("input-topk-owl").value),
      use_ontology_expansion: $("toggle-ontology").checked,
      min_score_threshold: Number($("input-threshold").value),
      system_prompt: $("input-system-prompt").value,
    };
  }

  async function consumeSseStream(resp, onEvent) {
    if (!resp.ok || !resp.body) {
      throw new Error(`Server returned HTTP ${resp.status}`);
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() || "";

      for (const rawEvent of events) {
        if (!rawEvent.trim()) continue;
        let eventName = "message";
        const dataLines = [];

        for (const line of rawEvent.split("\n")) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).trim());
          }
        }

        if (dataLines.length === 0) continue;
        const dataObj = JSON.parse(dataLines.join("\n"));
        onEvent(eventName, dataObj);
      }
    }
  }

  function appendCompareRow(modelA, modelB) {
    const row = document.createElement("div");
    row.className = "msg-row assistant";

    const avatar = document.createElement("div");
    avatar.className = "msg-avatar";
    avatar.textContent = "⚖️";

    const wrapper = document.createElement("div");
    wrapper.className = "compare-wrapper";

    const grid = document.createElement("div");
    grid.className = "compare-grid";

    const buildCard = (slot, modelName, initialStatus) => {
      const card = document.createElement("article");
      card.className = `compare-card slot-${slot}`;
      card.innerHTML = `
        <div class="compare-card-header">
          <span>${slot === "a" ? "🅰️" : "🅱️"} ${escapeHtml(modelName)}</span>
          <span class="compare-status-pill">${escapeHtml(initialStatus)}</span>
        </div>
        <div class="compare-card-body msg-content"></div>
        <div class="compare-card-footer hidden"></div>
      `;
      return {
        card,
        statusEl: card.querySelector(".compare-status-pill"),
        bodyEl: card.querySelector(".compare-card-body"),
        footerEl: card.querySelector(".compare-card-footer"),
      };
    };

    const slotA = buildCard("a", modelA, "Waiting...");
    const slotB = buildCard("b", modelB, "Queued");
    grid.appendChild(slotA.card);
    grid.appendChild(slotB.card);
    wrapper.appendChild(grid);

    row.appendChild(avatar);
    row.appendChild(wrapper);
    $("chat-messages").appendChild(row);
    scrollChatToBottom();

    return { row, wrapper, grid, slots: { a: slotA, b: slotB } };
  }

  async function sendCompareQuery(query, priorHistory, fallbackEntities) {
    const modelA = $("select-model").value || "qwen2.5:7b";
    const modelB = $("select-model-b").value || "qwen2.5:3b";
    const { wrapper, grid, slots } = appendCompareRow(modelA, modelB);

    const controller = new AbortController();
    state.activeController = controller;
    setStreamingState(true);

    const payload = {
      ...buildBaseRagPayload(query, priorHistory, fallbackEntities),
      model_a: modelA,
      model_b: modelB,
    };

    const slotTexts = { a: "", b: "" };
    const slotStats = { a: null, b: null };
    let retrievalRes = null;
    let retrievalMs = 0;

    try {
      const resp = await fetch("/api/chat/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });

      await consumeSseStream(resp, (eventName, dataObj) => {
        if (eventName === "retrieval") {
          retrievalRes = dataObj.retrieval;
          retrievalMs = dataObj.retrieval_ms || 0;
        } else if (eventName === "guardrail") {
          grid.remove();
          const fallbackBubble = document.createElement("div");
          fallbackBubble.className = "msg-bubble";
          const banner = document.createElement("div");
          banner.className = "guardrail-banner";
          banner.textContent =
            `🛡️ No sufficiently relevant PDF excerpts or OWL axioms matched (threshold = ${Number(dataObj.threshold).toFixed(2)}). ` +
            "Skipping both models to prevent hallucination.";
          const contentDiv = document.createElement("div");
          contentDiv.className = "msg-content";
          slotTexts.a = dataObj.content || "";
          contentDiv.innerHTML = renderMarkdown(slotTexts.a);
          const metaDiv = document.createElement("div");
          metaDiv.className = "msg-meta";
          metaDiv.textContent = `🛡️ Guardrail triggered in ${retrievalMs} ms · 0 sources above threshold (${payload.min_score_threshold.toFixed(2)})`;
          fallbackBubble.appendChild(banner);
          fallbackBubble.appendChild(contentDiv);
          fallbackBubble.appendChild(metaDiv);
          wrapper.appendChild(fallbackBubble);
        } else if (eventName === "model_start") {
          const s = slots[dataObj.slot];
          if (s) {
            s.statusEl.textContent = "Streaming...";
            s.statusEl.classList.add("live");
            s.bodyEl.classList.add("streaming-cursor");
          }
        } else if (eventName === "token") {
          const slot = dataObj.slot;
          if (slots[slot]) {
            slotTexts[slot] += dataObj.token || "";
            slots[slot].bodyEl.innerHTML = renderMarkdown(slotTexts[slot]);
            scrollChatToBottom();
          }
        } else if (eventName === "model_done") {
          const slot = dataObj.slot;
          const s = slots[slot];
          slotStats[slot] = dataObj;
          if (s) {
            s.bodyEl.classList.remove("streaming-cursor");
            s.statusEl.classList.remove("live");
            s.statusEl.classList.add("done");
            s.statusEl.textContent = `${dataObj.gen_sec}s · ~${dataObj.tok_per_sec} tok/s`;

            const answerText = slotTexts[slot];
            const hasPdfCite = /\.pdf\b/i.test(answerText);
            const hasOwlCite = /`[A-Za-z0-9_]+`/.test(answerText);
            const genSec = Number(dataObj.gen_sec || 0);
            const estTokens = Number(dataObj.est_tokens || 0);
            const tokPerSec = Number(dataObj.tok_per_sec || 0);
            s.footerEl.classList.remove("hidden");
            s.footerEl.innerHTML = `
              <span>⏱️ ${genSec}s · ~${estTokens} tok (${tokPerSec} tok/s)</span>
              <span class="cite-badges">
                <span class="cite-badge ${hasPdfCite ? "ok" : ""}">${hasPdfCite ? "✓" : "○"} PDF Cite</span>
                <span class="cite-badge ${hasOwlCite ? "ok" : ""}">${hasOwlCite ? "✓" : "○"} OWL Cite</span>
              </span>
            `;
          }
        } else if (eventName === "done" && !dataObj.guardrail_triggered) {
          if (slotStats.a && slotStats.b) {
            const tA = Math.max(slotStats.a.gen_sec, 0.01);
            const tB = Math.max(slotStats.b.gen_sec, 0.01);
            let speedMsg = `⏱️ Both models finished in ~${tA.toFixed(2)}s`;
            if (tA < tB) {
              speedMsg = `⚡ ${modelA} was ${(tB / tA).toFixed(2)}× faster than ${modelB} (${tA}s vs ${tB}s)`;
            } else if (tB < tA) {
              speedMsg = `⚡ ${modelB} was ${(tA / tB).toFixed(2)}× faster than ${modelA} (${tB}s vs ${tA}s)`;
            }
            const pdfCount = retrievalRes ? (retrievalRes.pdf_results || []).length : 0;
            const owlCount = retrievalRes ? (retrievalRes.owl_results || []).length : 0;
            const summaryBar = document.createElement("div");
            summaryBar.className = "compare-summary-bar";
            summaryBar.textContent =
              `${speedMsg} · Shared Context: ${pdfCount} PDF chunks & ${owlCount} OWL axioms (${retrievalMs} ms)`;
            wrapper.appendChild(summaryBar);
          }

          if (retrievalRes) {
            const drawer = buildSourcesDrawer(retrievalRes);
            if (drawer) wrapper.appendChild(drawer);
          }
        }
      });
    } catch (err) {
      if (err.name === "AbortError") {
        for (const key of ["a", "b"]) {
          if (slots[key].bodyEl.classList.contains("streaming-cursor")) {
            slotTexts[key] += "\n\n*[Generation stopped by user]*";
            slots[key].bodyEl.innerHTML = renderMarkdown(slotTexts[key]);
            slots[key].statusEl.textContent = "Stopped";
          }
        }
      } else {
        slots.a.bodyEl.innerHTML = renderMarkdown(`⚠️ **Request Error:** ${err.message}`);
      }
    } finally {
      for (const key of ["a", "b"]) {
        slots[key].bodyEl.classList.remove("streaming-cursor");
        slots[key].statusEl.classList.remove("live");
      }
      state.activeController = null;
      setStreamingState(false);

      const directEntities =
        retrievalRes && retrievalRes.ontology_expansion
          ? retrievalRes.ontology_expansion.direct_entities
          : [];
      state.history.push({ role: "assistant", content: slotTexts.a, directEntities });
      scrollChatToBottom();
    }
  }

  async function sendQuery(rawQuery) {
    const query = rawQuery.trim().slice(0, 2000);
    if (!query || state.isStreaming) return;

    $("welcome-screen").classList.add("hidden");
    appendMessageBubble("user", query);

    const fallbackEntities = getFallbackEntities(query);
    const priorHistory = state.history.slice(-6).map(({ role, content }) => ({ role, content }));
    state.history.push({ role: "user", content: query });

    if ($("toggle-compare").checked) {
      await sendCompareQuery(query, priorHistory, fallbackEntities);
      return;
    }

    const { bubble, contentDiv } = appendMessageBubble("assistant");
    contentDiv.classList.add("streaming-cursor");

    const controller = new AbortController();
    state.activeController = controller;
    setStreamingState(true);

    const payload = {
      ...buildBaseRagPayload(query, priorHistory, fallbackEntities),
      model: $("select-model").value || "qwen2.5:7b",
    };

    let fullText = "";
    let retrievalRes = null;
    let retrievalMs = 0;

    try {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });

      await consumeSseStream(resp, (eventName, dataObj) => {
        if (eventName === "retrieval") {
          retrievalRes = dataObj.retrieval;
          retrievalMs = dataObj.retrieval_ms || 0;
        } else if (eventName === "guardrail") {
          const banner = document.createElement("div");
          banner.className = "guardrail-banner";
          banner.textContent =
            `🛡️ No sufficiently relevant PDF excerpts or OWL axioms matched (threshold = ${Number(dataObj.threshold).toFixed(2)}). ` +
            "Skipping LLM generation to prevent hallucination.";
          bubble.insertBefore(banner, contentDiv);
          fullText = dataObj.content || "";
          contentDiv.innerHTML = renderMarkdown(fullText);
        } else if (eventName === "token") {
          fullText += dataObj.token || "";
          contentDiv.innerHTML = renderMarkdown(fullText);
          scrollChatToBottom();
        } else if (eventName === "done") {
          const metaDiv = document.createElement("div");
          metaDiv.className = "msg-meta";
          if (dataObj.guardrail_triggered) {
            metaDiv.textContent = `🛡️ Guardrail triggered in ${retrievalMs} ms · 0 sources above threshold (${payload.min_score_threshold.toFixed(2)})`;
          } else {
            const pdfCount = retrievalRes ? (retrievalRes.pdf_results || []).length : 0;
            const owlCount = retrievalRes ? (retrievalRes.owl_results || []).length : 0;
            metaDiv.textContent =
              `⚡ Retrieved ${pdfCount} PDF chunks & ${owlCount} OWL axioms in ${retrievalMs} ms · ` +
              `Generated in ${dataObj.gen_sec}s with ${payload.model} (temp=${payload.temperature.toFixed(2)}, ctx=${payload.num_ctx})`;
          }
          bubble.appendChild(metaDiv);

          if (retrievalRes) {
            const drawer = buildSourcesDrawer(retrievalRes);
            if (drawer) bubble.appendChild(drawer);
          }
        }
      });
    } catch (err) {
      if (err.name === "AbortError") {
        fullText += "\n\n*[Generation stopped by user]*";
        contentDiv.innerHTML = renderMarkdown(fullText);
      } else {
        fullText = `⚠️ **Request Error:** ${err.message}`;
        contentDiv.innerHTML = renderMarkdown(fullText);
      }
    } finally {
      contentDiv.classList.remove("streaming-cursor");
      state.activeController = null;
      setStreamingState(false);

      const directEntities =
        retrievalRes && retrievalRes.ontology_expansion
          ? retrievalRes.ontology_expansion.direct_entities
          : [];
      state.history.push({ role: "assistant", content: fullText, directEntities });
      scrollChatToBottom();
    }
  }

  // ==================== Event Wiring ====================
  function initEventListeners() {
    $("theme-toggle").addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "dark";
      applyTheme(current === "dark" ? "light" : "dark");
    });

    $("btn-open-sidebar").addEventListener("click", () => {
      $("sidebar").classList.add("open");
      $("sidebar-backdrop").classList.remove("hidden");
    });
    $("btn-close-sidebar").addEventListener("click", closeMobileSidebar);
    $("sidebar-backdrop").addEventListener("click", closeMobileSidebar);

    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    $("btn-new-chat").addEventListener("click", () => {
      if (state.activeController) {
        state.activeController.abort();
      }
      state.history = [];
      $("chat-messages").innerHTML = "";
      $("welcome-screen").classList.remove("hidden");
      switchView("chat");
    });

    // Live parameter label & badge updates
    $("toggle-compare").addEventListener("change", syncCompareModeUi);
    $("select-model").addEventListener("change", updateHeaderBadges);
    $("select-model-b").addEventListener("change", updateHeaderBadges);
    $("select-ctx").addEventListener("change", updateHeaderBadges);

    $("input-temperature").addEventListener("input", (e) => {
      $("val-temperature").textContent = Number(e.target.value).toFixed(2);
      updateHeaderBadges();
    });
    $("input-max-tokens").addEventListener("input", (e) => {
      $("val-max-tokens").textContent = e.target.value;
    });
    $("input-top-p").addEventListener("input", (e) => {
      $("val-top-p").textContent = Number(e.target.value).toFixed(2);
    });
    $("input-threshold").addEventListener("input", (e) => {
      $("val-threshold").textContent = Number(e.target.value).toFixed(2);
    });

    $("input-chunk-size").addEventListener("change", syncChunkConstraints);
    $("input-chunk-overlap").addEventListener("change", syncChunkConstraints);
    $("btn-reindex").addEventListener("click", handleReindex);

    // Starter topic pills
    $("starter-pills").addEventListener("click", (e) => {
      const pill = e.target.closest(".starter-pill");
      if (!pill || state.isStreaming) return;
      const prompt = pill.dataset.prompt;
      if (prompt) sendQuery(prompt);
    });

    // Chat form submit + Enter-to-send + auto-grow textarea
    const chatInput = $("chat-input");
    chatInput.addEventListener("input", () => {
      chatInput.style.height = "auto";
      chatInput.style.height = `${Math.min(chatInput.scrollHeight, 160)}px`;
    });
    chatInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        $("chat-form").requestSubmit();
      }
    });

    $("chat-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const text = chatInput.value;
      if (!text.trim() || state.isStreaming) return;
      chatInput.value = "";
      chatInput.style.height = "auto";
      sendQuery(text);
    });

    $("btn-stop").addEventListener("click", () => {
      if (state.activeController) {
        state.activeController.abort();
      }
    });

    // Library & Ontology explorer listeners
    $("pdf-select").addEventListener("change", (e) => renderSelectedPdf(e.target.value));
    $("onto-search").addEventListener("input", renderOntologyList);
    $("onto-type-select").addEventListener("change", renderOntologyList);
  }

  document.addEventListener("DOMContentLoaded", async () => {
    const savedTheme = localStorage.getItem("apexbuild_theme") || "dark";
    applyTheme(savedTheme);
    initEventListeners();

    try {
      await Promise.all([loadConfig(), loadPdfs(), loadOntology()]);
    } catch (err) {
      console.error("Initialization error:", err);
      appendMessageBubble("assistant", `⚠️ **Backend Connection Error:** ${err.message}`);
    }
  });
})();
