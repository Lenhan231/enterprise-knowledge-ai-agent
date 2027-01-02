const $ = (selector) => document.querySelector(selector);
let activeTab = "home";
let currentUser = null;
let knowledgeDocuments = [];
let activeKnowledgeReview = null;
let invoiceReviewItems = [];
let activeInvoiceReview = null;
let invoiceReviewPage = 1;
const INVOICE_REVIEW_PAGE_SIZE = 8;
const invoiceReviewEvidenceCache = new Map();
const invoiceReviewSourceUrlCache = new Map();
const invoiceReviewSourceRequests = new Map();
const INVOICE_REVIEW_SOURCE_CACHE_SIZE = 4;
const INVOICE_REVIEW_EVIDENCE_CACHE_SIZE = 12;
let invoiceProgressGeneration = 0;
let agentConversationId = crypto.randomUUID();
let reportConversationId = crypto.randomUUID();
let sessionTurns = [];
let generalConversationId = crypto.randomUUID();
let generalTurns = [];
let sessionGeneration = 0;
let sessionSubject = null;
let pdfJobsTimer;
let pdfJobsRequest = 0;
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[char]));

function validSourceUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.href : "";
  } catch {
    return "";
  }
}

function sourcePageUrl(value, pageNumber) {
  const source = validSourceUrl(value);
  if (!source) return "";
  const url = new URL(source);
  const page = Number(pageNumber);
  if (url.pathname.toLowerCase().endsWith(".pdf") && Number.isInteger(page) && page > 0) {
    url.hash = `page=${page}`;
  }
  return url.href;
}

function uploadedSourcePageUrl(documentId, pageNumber) {
  if (!String(documentId || "").startsWith("UPLOAD-")) return "";
  const page = Number(pageNumber);
  return `/api/documents/${encodeURIComponent(documentId)}/source${Number.isInteger(page) && page > 0 ? `#page=${page}` : ""}`;
}

function syntheticPolicySourcePageUrl(source) {
  if (source.synthetic_company_policy !== true || !source.document_id) return "";
  const page = Number(source.page_number);
  return `/api/documents/${encodeURIComponent(source.document_id)}/source${Number.isInteger(page) && page > 0 ? `#page=${page}` : ""}`;
}

function selectWorkspaceTab(name) {
  if (name === "home") name = "general-chat";  // the business overview is hidden with the dashboard
  const button = $(`[data-tab-target="${name}"]`);
  if (!currentUser || name !== "home" && (!button || button.hidden)) return;
  activeTab = name;
  $("#workspace-home").hidden = name !== "home";
  $("#workspace-home-link").setAttribute("aria-current", name === "home" ? "page" : "false");
  if (name === "home") window.businessOverview?.show(!$("#tab-button-dashboard").hidden);
  // Rows settle in only while a tab is opening, not when a filter or selection re-renders the list.
  const panel = $(`#tab-${name}`);
  if (panel) {
    clearTimeout(panel.freshTimer);
    panel.classList.add("is-fresh");
    panel.freshTimer = setTimeout(() => panel.classList.remove("is-fresh"), 2500);
    panel.querySelectorAll(".monitoring-stat strong").forEach(countUp);
  }
  if (name === "dashboard") window.dashboardWorkspace?.show();
  if (name === "knowledge") window.reportWorkspace?.show();
  if (name === "upload") void refreshPdfJobs();
  if (name === "configuration") {
    void refreshSearchSettings();
    void refreshAnswerInstruction();
    void refreshAnswerModel();
    void refreshOcrEngine();
    void refreshGroqKeys();
    void refreshRewrite();
    void refreshGuardrails();
    void refreshReranker();
    void refreshVectorStore();
    void refreshServer();
  }
  $("#workspace-main").classList.toggle("invoice-review-active", name === "invoice-review");
  const isKnowledgeTab = name === "knowledge";
  $(".intro").hidden = !isKnowledgeTab;
  $(".agent-overview").hidden = !isKnowledgeTab || !hasPermission(currentUser, "ask_documents");
  $(".stats").hidden = !isKnowledgeTab || !hasPermission(currentUser, "view_corpus");
  const firstTab = Array.from(document.querySelectorAll(".workspace-tab")).find(tab => !tab.hidden);
  document.querySelectorAll(".workspace-tab").forEach((tab) => {
    const selected = tab === button;
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected || name === "home" && tab === firstTab ? 0 : -1;
    tab.classList.toggle("active", selected);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.hidden = panel.id !== button?.getAttribute("aria-controls");
  });
}

function hasPermission(user, permission) {
  return Array.isArray(user?.permissions) && user.permissions.includes(permission);
}

function syncWorkspaceTabs(user = currentUser) {
  const available = {
    // General Chat is the one chat (with Route to); the Reports tab (id "knowledge") keeps the report generator; its old chat box stays hidden.
    // Hidden: the dashboard and report screens (their code stays).
    dashboard: false,
    knowledge: false,
    "general-chat": hasPermission(user, "ask_documents"),
    upload: hasPermission(user, "upload_documents"),
    "invoice-review": user?.role === "admin" && hasPermission(user, "upload_documents"),  // hidden for other roles
    processing: hasPermission(user, "process_documents"),
    "ocr-lab": hasPermission(user, "run_upload_tests") || hasPermission(user, "review_upload_tests"),
    access: false,  // hidden
    monitoring: hasPermission(user, "view_agent_monitoring"),
    configuration: user?.role === "admin",
  };
  document.querySelectorAll(".workspace-tab").forEach((button) => {
    button.hidden = !available[button.dataset.tabTarget];
  });
  if (activeTab === "home" || !available[activeTab]) {
    activeTab = available["general-chat"] ? "general-chat" : available.processing ? "processing" : available["general-chat"] ? "general-chat" : available.upload ? "upload" : available["ocr-lab"] ? "ocr-lab" : "home";
  }
  selectWorkspaceTab(activeTab);
}

$("#workspace-home-link").addEventListener("click", (event) => {
  event.preventDefault();
  selectWorkspaceTab("home");
});

// Roles offered when sharing a document. The others still exist; a document that already has one keeps it.
// Rows left out of the permission table; they stay in the form (hidden) because saving must send every role.
const MATRIX_HIDDEN_ROLES = ["finance_analyst", "legal_compliance", "sustainability_analyst", "procurement", "operations", "executive", "document_uploader", "document_processing_owner", "admin"];
const MATRIX_HIDDEN_PERMISSIONS = ["process_documents", "review_upload_tests", "run_upload_tests", "manage_knowledge", "upload_documents", "view_agent_monitoring", "view_corpus", "classify_documents", "list_processing_documents", "manage_access"];
const SHARED_ROLE_CHOICES = ["employee", "customer", "admin"];
const UPLOAD_ROLE_LABELS = {
  employee: ["Employee", "General document Q&A"],
  customer: ["Customer", "Documents shared with customers"],
  finance_analyst: ["Finance analyst", "Finance and analytics sources"],
  sustainability_analyst: ["Sustainability analyst", "Sustainability sources and analytics"],
  procurement: ["Procurement", "Procurement and supplier sources"],
  operations: ["Operations", "Operations sources and analytics"],
  legal_compliance: ["Legal and compliance", "Legal and compliance sources"],
  executive: ["Executive", "Executive sources and analytics"],
  admin: ["Administrator", "Administrative and review access"],
};

document.querySelectorAll("[data-open-tab]").forEach((button) => {
  button.addEventListener("click", () => selectWorkspaceTab(button.dataset.openTab));
});

function renderCorpus(data) {
  const companies = new Set(data.documents.map((doc) => doc.domain || "General").filter(Boolean));
  $("#company-name").textContent = companies.size || 0;
  $("#document-count").textContent = formatNumber(data.document_count);
  $("#chunk-count").textContent = formatNumber(data.chunk_count);
  const inFlight = data.documents.filter((doc) => !["ready", "parsed"].includes(doc.processing_status)).length;
  $("#processing-count").textContent = formatNumber(inFlight);
  $("#connection-status").textContent = "Agent workspace";
  if (data.document_count) $("#chat-library-head").innerHTML = `<strong>${formatNumber(data.document_count)} documents</strong>${hasPermission(currentUser, "view_analytics") ? " and the sales data" : ""} are ready to ask.`;
  document.querySelector(".status-dot").classList.add("connected");
}

function renderParsedChunkInspector(documents) {
  const section = $("#parsed-chunk-inspector");
  const select = $("#parsed-document");
  const selectedDocument = select.value;
  section.hidden = documents.length === 0;
  select.innerHTML = documents.map((doc) =>
    `<option value="${escapeHtml(doc.document_id)}">${escapeHtml(doc.title)} · ${escapeHtml(doc.processing_status || "unknown")}${doc.knowledge_base_active ? "" : " · off"}</option>`
  ).join("");
  if (documents.some((doc) => doc.document_id === selectedDocument)) {
    select.value = selectedDocument;
  }
}

function knowledgeDocumentIsRetrievable(doc) {
  return doc.knowledge_base_active && doc.processing_status === "ready" && Number(doc.chunk_count) > 0;
}

function renderKnowledgeProcessingReview(doc) {
  if (activeKnowledgeReview?.status === "loading") {
    return '<section class="knowledge-output-review"><p class="corpus-note">Loading indexed chunks…</p></section>';
  }
  if (activeKnowledgeReview?.error) {
    return `<section class="knowledge-output-review"><p class="error-message">${escapeHtml(activeKnowledgeReview.error)}</p></section>`;
  }

  const output = activeKnowledgeReview?.output;
  if (!output) return "";
  const format = String(doc.format || "").toLowerCase();
  const sourceUrl = doc.source_type === "user_upload"
    ? format === "docx"
      ? `/api/admin/knowledge-documents/${encodeURIComponent(doc.document_id)}/source`
      : uploadedSourcePageUrl(doc.document_id)
    : doc.synthetic_company_policy
      ? `/api/admin/knowledge-documents/${encodeURIComponent(doc.document_id)}/source`
      : "";
  const originalLink = sourceUrl
    ? ` <a href="${escapeHtml(sourceUrl)}" target="_blank" rel="noopener noreferrer">Open original file</a>`
    : "";
  const sourcePreview = format === "pdf"
    ? `<iframe class="knowledge-output-source" title="${escapeHtml(doc.title)} source" data-api-src="${escapeHtml(sourceUrl)}"></iframe>`
    : format === "docx" && sourceUrl
      ? `<p class="corpus-note"><span role="status" data-docx-preview-status>Preparing DOCX preview…</span>${originalLink}</p>
        <iframe class="knowledge-output-source" title="${escapeHtml(doc.title)} DOCX preview" data-api-src="${escapeHtml(sourceUrl)}?preview=pdf" data-docx-preview hidden></iframe>`
      : ["png", "jpg", "jpeg", "tif", "tiff"].includes(format)
        ? `<img class="knowledge-output-image" src="${escapeHtml(sourceUrl)}" alt="Source file: ${escapeHtml(doc.title)}">`
        : "";  // no inline preview for this format: show the chunks alone instead of a notice that widens the panel
  const chunks = Array.isArray(output.chunks) ? output.chunks : [];
  const tokens = chunks.map((chunk) => Number(chunk.token_count)).filter(Number.isFinite).sort((x, y) => x - y);
  const median = tokens.length ? tokens[Math.floor(tokens.length / 2)] : 0;
  const parents = new Set(chunks.map((chunk) => chunk.article_title).filter(Boolean));
  const chunkList = chunks.map((chunk) => {
    const title = chunk.article_title || chunk.section_title || "";
    const where = chunk.page_number != null ? ` · page ${escapeHtml(chunk.page_number)}` : "";
    const parent = "";
    const pictures = chunk.pictures || [];
    return `<div class="knowledge-chunk${chunk.enabled === false ? " is-off" : ""}"><details class="knowledge-output-element">
      <summary>#${formatNumber(chunk.chunk_index)}${parent}${where} · ${formatNumber(chunk.token_count ?? "?")} tokens · ${formatNumber(String(chunk.content).length)} chars${pictures.length ? ` · ${pictures.length} picture${pictures.length > 1 ? "s" : ""}` : ""}${title ? ` · ${escapeHtml(String(title).slice(-70))}` : ""}</summary>
      ${pictures.map((name) => {
        const path = `/admin/knowledge-documents/${encodeURIComponent(doc.document_id)}/picture?name=${encodeURIComponent(name)}`;
        return `<a class="chunk-picture" href="/api${escapeHtml(path)}" target="_blank" rel="noopener noreferrer"><img loading="lazy" src="${apiBase}${escapeHtml(path)}" alt="Picture this chunk was read from"></a>`;
      }).join("")}
      <pre>${escapeHtml(chunk.content)}</pre>
    </details><input type="checkbox" role="switch" class="chunk-switch" data-chunk-switch="${escapeHtml(chunk.chunk_index)}"${chunk.enabled === false ? "" : " checked"} aria-label="Use chunk #${escapeHtml(chunk.chunk_index)} in searches" title="Use this chunk in searches"></div>`;
  }).join("");

  return `<section class="knowledge-output-review" aria-label="Chunk review">
    <header><div><strong>Indexed chunks</strong><span>${formatNumber(chunks.length)} chunks · ${formatNumber(parents.size)} articles · median ${formatNumber(median)} tokens · max ${formatNumber(tokens[tokens.length - 1] ?? 0)} tokens<span data-chunks-off role="status">${chunksOffLabel(chunks)}</span></span></div>
      ${originalLink ? `<div class="knowledge-output-original">${originalLink.trim()}</div>` : ""}
      <button type="button" class="secondary-button" data-close-knowledge-review>Close review</button></header>
    <div class="knowledge-output-columns"${sourcePreview ? "" : ' style="grid-template-columns:1fr"'}>${sourcePreview ? `<div class="knowledge-output-source-pane">${sourcePreview}</div>` : ""}
      <div class="knowledge-output-evidence"><h3>Chunks</h3>${chunkList || '<p class="corpus-note">No indexed chunks yet. Quick PDF uploads are review-only; upload through the standard route to index them.</p>'}</div></div>
  </section>`;
}

function chunksOffLabel(chunks) {
  const off = chunks.filter((chunk) => chunk.enabled === false).length;
  return off ? ` · ${formatNumber(off)} off` : "";
}

function renderKnowledgeDocuments() {
  const query = $("#knowledge-documents-search").value.trim().toLocaleLowerCase();
  const selectedDomain = $("#knowledge-domain-filter").value;
  const selectedState = $("#knowledge-state-filter").value;
  const matches = knowledgeDocuments.filter((doc) => {
    const domains = doc.knowledge_domains || [];
    const retrievable = knowledgeDocumentIsRetrievable(doc);
    const stateMatches = selectedState === "all"
      || (selectedState === "available" && retrievable)
      || (selectedState === "removed" && !doc.knowledge_base_active)
      || (selectedState === "attention" && doc.knowledge_base_active && !retrievable);
    const domainMatches = selectedDomain === "all"
      || (selectedDomain === "general" && domains.length === 0)
      || domains.includes(selectedDomain);
    const textMatches = [doc.title, doc.document_id, doc.source_publisher,
      doc.domain, doc.evidence_class, doc.synthetic_company_policy ? "synthetic demo policy" : "",
      ...domains].join(" ").toLocaleLowerCase().includes(query);
    return stateMatches && domainMatches && textMatches;
  });
  const retrievableCount = knowledgeDocuments.filter(knowledgeDocumentIsRetrievable).length;
  const removedCount = knowledgeDocuments.filter((doc) => !doc.knowledge_base_active).length;
  const attentionCount = knowledgeDocuments.filter((doc) => doc.knowledge_base_active && !knowledgeDocumentIsRetrievable(doc)).length;
  $("#knowledge-documents-status").textContent = `Showing ${formatNumber(matches.length)} of ${formatNumber(knowledgeDocuments.length)} sources · ${formatNumber(retrievableCount)} retrievable · ${formatNumber(removedCount)} off · ${formatNumber(attentionCount)} need attention`;
  $("#knowledge-documents-list").innerHTML = matches.map((doc) => {
    const domainLabel = (key) => $(`#knowledge-domain-filter option[value="${CSS.escape(key)}"]`)?.textContent || displayName({}, key);
    const domains = (doc.knowledge_domains || []).map(domainLabel).join(", ");
    const retrievable = knowledgeDocumentIsRetrievable(doc);
    const state = retrievable ? ["ok", "Available to AI"] : doc.knowledge_base_active
      ? doc.processing_status === "failed" ? ["warn", "Processing failed"] : doc.processing_status === "ready" ? ["warn", "No passages yet"] : ["warn is-live", "Still processing"]
      : ["off", "Off: not used in answers"];
    const href = validSourceUrl(doc.source_url);
    const sourceKind = doc.synthetic_company_policy
      ? "Synthetic demo policy · fictional Commerce Demo only"
      : ({ management_cookbook_reference: "Management method · general guidance",
          company_practice_reference: "Company practice · attributed example",
          platform_operating_rule: "Platform rule · scope-specific" }[doc.evidence_class] || "Knowledge source");
    const uploadedSource = doc.source_type === "user_upload" && doc.processing_status === "ready"
      ? uploadedSourcePageUrl(doc.document_id)
      : "";
    const sourceLink = doc.synthetic_company_policy
      ? `<a href="/api/admin/knowledge-documents/${encodeURIComponent(doc.document_id)}/source" target="_blank" rel="noopener noreferrer">Open original PDF</a>`
      : uploadedSource
        ? `<a href="${escapeHtml(uploadedSource)}" target="_blank" rel="noopener noreferrer">Open uploaded file</a>`
        : href ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">Open source</a>` : "";
    const isFailedUpload = doc.source_type === "user_upload" && doc.processing_status === "failed";
    const canRetryEmbedding = isFailedUpload && !doc.has_pending_pdf_job && doc.has_parser_chunks === true;
    const needsReuploadForProcessing = isFailedUpload && !doc.has_pending_pdf_job && doc.has_parser_chunks !== true;
    const reviewOpen = activeKnowledgeReview?.document_id === doc.document_id;
    return `<div class="knowledge-document-entry"><article class="knowledge-document-row ${doc.knowledge_base_active ? "" : "is-removed"}">
      <div class="knowledge-document-copy"><strong>${escapeHtml(doc.title)}</strong>
        <span class="knowledge-doc-badges"><span class="knowledge-state is-${state[0]}">${escapeHtml(state[1])}</span>${sourceKind === "Knowledge source" ? "" : `<span class="knowledge-source-kind ${doc.synthetic_company_policy ? "is-synthetic" : ""}">${escapeHtml(sourceKind)}</span>`}</span>
        <span>${[doc.source_publisher, doc.format || "File", `${formatNumber(doc.chunk_count)} chunks`, domains].filter(Boolean).map(escapeHtml).join(" · ")}</span>
        <small><code>${escapeHtml(doc.document_id)}</code>${sourceLink}</small>
        <form class="knowledge-access-form" aria-label="Who can read ${escapeHtml(doc.title)}" data-document-id="${escapeHtml(doc.document_id)}">
          <div class="knowledge-access-options"><span>Who can read it</span>${Object.entries(UPLOAD_ROLE_LABELS).map(([role, [label]]) => !SHARED_ROLE_CHOICES.includes(role)
            ? ((doc.allowed_roles || []).includes(role) ? `<input type="checkbox" name="allowed_roles" value="${escapeHtml(role)}" checked hidden>` : "")
            : `<label${role === "admin" ? ' style="opacity:.5" title="Administrators can always read every active document"' : ""}><input type="checkbox" name="allowed_roles" value="${escapeHtml(role)}" ${role === "admin" || (doc.allowed_roles || []).includes(role) ? "checked" : ""}${role === "admin" ? " disabled" : ""}><span>${escapeHtml(label)}</span></label>`).join("")}</div>
        </form>
      </div>
      <div class="knowledge-document-actions">
        <label class="document-switch"><span>Use in answers</span><input type="checkbox" role="switch" class="chunk-switch" data-document-switch="${escapeHtml(doc.document_id)}"${doc.knowledge_base_active ? " checked" : ""} aria-label="Use ${escapeHtml(doc.title)} in answers"></label>
        ${doc.has_processing_output ? `<button class="secondary-button" type="button" data-review-elements="${escapeHtml(doc.document_id)}" aria-expanded="${reviewOpen ? "true" : "false"}">${reviewOpen ? "Hide chunk review" : "Review chunks"}</button>` : ""}
        ${doc.has_pending_pdf_job ? '<button class="secondary-button" type="button" data-open-pdf-jobs>View PDF progress</button>' : ""}
        ${canRetryEmbedding ? `<button class="secondary-button" type="button" data-retry-embedding="${escapeHtml(doc.document_id)}">Retry embedding</button>` : ""}
        ${needsReuploadForProcessing ? `<small class="knowledge-retry-note" role="note">No saved parser passages. Re-upload to process this file.</small>` : ""}
        ${doc.knowledge_base_active === false && ["user_upload", "parser_preview"].includes(doc.source_type) ? `<button class="danger-button" type="button" data-knowledge-delete="${escapeHtml(doc.document_id)}" data-title="${escapeHtml(doc.title)}">Delete permanently</button>` : ""}
      </div>
    </article>${reviewOpen ? renderKnowledgeProcessingReview(doc) : ""}</div>`;
  }).join("") || '<p class="loading-card">No matching files.</p>';
  showPipeline();
}

const INVOICE_REVIEW_FIELDS = [
  ["invoice_no", "Invoice number"], ["date", "Invoice date"], ["seller", "Seller"],
  ["buyer", "Buyer"], ["subtotal", "Subtotal"], ["tax_amount", "Tax amount"],
  ["total_amount", "Total amount"],
];
const INVOICE_ITEM_FIELDS = [
  ["description", "Description"], ["quantity", "Quantity"], ["unit", "Unit"],
  ["unit_price", "Unit price"], ["amount", "Amount"],
];
const invoiceReviewValue = (value) => value == null ? "" : String(value);
const formatInvoiceDate = (value) => {
  const raw = invoiceReviewValue(value).trim();
  const match = raw.match(/^(?:(\d{4})-(\d{2})-(\d{2})|(\d{1,2})\/(\d{1,2})\/(\d{4})|(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4}))$/i);
  if (!match) return raw;
  const [, isoYear, isoMonth, isoDay, slashDay, slashMonth, slashYear, viDay, viMonth, viYear] = match;
  const day = Number(isoDay || slashDay || viDay);
  const month = Number(isoMonth || slashMonth || viMonth);
  const year = Number(isoYear || slashYear || viYear);
  const parsed = new Date(Date.UTC(year, month - 1, day));
  if (parsed.getUTCFullYear() !== year || parsed.getUTCMonth() !== month - 1 || parsed.getUTCDate() !== day) return raw;
  return `${String(day).padStart(2, "0")}/${String(month).padStart(2, "0")}/${year}`;
};

function readInvoiceCache(cache, key) {
  if (!cache.has(key)) return undefined;
  const value = cache.get(key);
  cache.delete(key);
  cache.set(key, value);
  return value;
}

function writeInvoiceCache(cache, key, value, limit, onEvict = null) {
  if (cache.has(key)) cache.delete(key);
  cache.set(key, value);
  while (cache.size > limit) {
    const [oldKey, oldValue] = cache.entries().next().value;
    cache.delete(oldKey);
    onEvict?.(oldValue);
  }
}

function clearInvoiceReviewCaches() {
  invoiceReviewEvidenceCache.clear();
  invoiceReviewSourceRequests.clear();
  for (const url of invoiceReviewSourceUrlCache.values()) URL.revokeObjectURL(url);
  invoiceReviewSourceUrlCache.clear();
}

async function fetchInvoiceSource(invoiceId, session) {
  const cached = readInvoiceCache(invoiceReviewSourceUrlCache, invoiceId);
  if (cached) return cached;
  const pending = invoiceReviewSourceRequests.get(invoiceId);
  if (pending) return pending;

  const request = (async () => {
    const response = await backendFetch(`/api/invoices/${encodeURIComponent(invoiceId)}/source`, {
      credentials: "same-origin",
      headers: { "ngrok-skip-browser-warning": "1" },
    });
    if (response.status === 401) {
      if (session === sessionGeneration) clearExpiredSession();
      throw new Error("Sign in to continue");
    }
    if (response.status === 404) return null;
    if (!response.ok) throw new Error(`Could not load invoice source (HTTP ${response.status})`);
    const url = URL.createObjectURL(await response.blob());
    if (session !== sessionGeneration) {
      URL.revokeObjectURL(url);
      return null;
    }
    writeInvoiceCache(invoiceReviewSourceUrlCache, invoiceId, url, INVOICE_REVIEW_SOURCE_CACHE_SIZE,
      (oldUrl) => URL.revokeObjectURL(oldUrl));
    return url;
  })();
  invoiceReviewSourceRequests.set(invoiceId, request);
  try {
    return await request;
  } finally {
    if (invoiceReviewSourceRequests.get(invoiceId) === request) invoiceReviewSourceRequests.delete(invoiceId);
  }
}

// Image invoices open fitted to the pane; zoom with the buttons, Ctrl + wheel or + / − keys, drag to pan.
function mountInvoiceImageViewer(wrapper, url) {
  wrapper.querySelector(".invoice-zoom")?.remove();
  const viewer = document.createElement("div");
  viewer.className = "invoice-zoom";
  viewer.innerHTML = `<div class="invoice-zoom-bar" role="toolbar" aria-label="View the original invoice">
      <button type="button" data-zoom="out" aria-label="Zoom out" title="Zoom out"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/></svg></button>
      <output aria-live="polite">100%</output>
      <button type="button" data-zoom="in" aria-label="Zoom in" title="Zoom in"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg></button>
      <button type="button" data-zoom="fit" class="invoice-zoom-fit">Fit</button>
      <button type="button" data-zoom="actual" class="invoice-zoom-fit">100%</button>
      <button type="button" data-view="rotate" aria-label="Rotate clockwise 90 degrees" title="Rotate clockwise 90°">↻ 90°</button>
    </div>
    <div class="invoice-zoom-stage" tabindex="0" aria-label="Original invoice image"><div class="invoice-zoom-image-frame"><img alt="Original invoice" draggable="false"></div></div>`;
  wrapper.prepend(viewer);
  const stage = viewer.querySelector(".invoice-zoom-stage");
  const frame = viewer.querySelector(".invoice-zoom-image-frame");
  const image = viewer.querySelector("img");
  const label = viewer.querySelector("output");
  let scale = 1;
  let fitScale = 1;
  let rotation = 0;
  const apply = (next, anchor = null) => {
    const previous = scale;
    scale = Math.min(6, Math.max(0.1, next));
    image.style.width = `${Math.round(image.naturalWidth * scale)}px`;
    frame.style.width = `${Math.round((rotation % 180 ? image.naturalHeight : image.naturalWidth) * scale)}px`;
    frame.style.height = `${Math.round((rotation % 180 ? image.naturalWidth : image.naturalHeight) * scale)}px`;
    image.style.transform = `translate(-50%, -50%) rotate(${rotation}deg)`;
    label.textContent = `${Math.round(scale * 100)}%`;
    viewer.querySelector("[data-zoom=fit]").setAttribute("aria-pressed", String(Math.abs(scale - fitScale) < 0.005));
    if (anchor) {
      const ratio = scale / previous;
      stage.scrollLeft = (stage.scrollLeft + anchor.x) * ratio - anchor.x;
      stage.scrollTop = (stage.scrollTop + anchor.y) * ratio - anchor.y;
    }
  };
  const fit = () => {
    if (!image.naturalWidth) return;
    const rotatedWidth = rotation % 180 ? image.naturalHeight : image.naturalWidth;
    const rotatedHeight = rotation % 180 ? image.naturalWidth : image.naturalHeight;
    fitScale = Math.min((stage.clientWidth - 24) / rotatedWidth, (stage.clientHeight - 24) / rotatedHeight, 1.5);
    apply(fitScale);
    stage.scrollTo(0, 0);
  };
  image.addEventListener("load", fit, { once: true });
  image.src = url;
  viewer.querySelector(".invoice-zoom-bar").addEventListener("click", (event) => {
    const action = event.target.closest("[data-zoom]")?.dataset.zoom;
    const centre = { x: stage.clientWidth / 2, y: stage.clientHeight / 2 };
    if (event.target.closest("[data-view=rotate]")) {
      rotation = (rotation + 90) % 360;
      fit();
    }
    if (action === "in") apply(scale * 1.25, centre);
    if (action === "out") apply(scale / 1.25, centre);
    if (action === "fit") fit();
    if (action === "actual") apply(1, centre);
  });
  stage.addEventListener("wheel", (event) => {
    if (!event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    const box = stage.getBoundingClientRect();
    apply(scale * (event.deltaY < 0 ? 1.12 : 1 / 1.12), { x: event.clientX - box.left, y: event.clientY - box.top });
  }, { passive: false });
  stage.addEventListener("keydown", (event) => {
    const centre = { x: stage.clientWidth / 2, y: stage.clientHeight / 2 };
    if (event.key === "+" || event.key === "=") { event.preventDefault(); apply(scale * 1.25, centre); }
    if (event.key === "-") { event.preventDefault(); apply(scale / 1.25, centre); }
    if (event.key === "0") { event.preventDefault(); fit(); }
  });
  let drag = null;
  stage.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    drag = { x: event.clientX, y: event.clientY, left: stage.scrollLeft, top: stage.scrollTop };
    stage.setPointerCapture(event.pointerId);
    stage.classList.add("is-panning");
  });
  stage.addEventListener("pointermove", (event) => {
    if (!drag) return;
    stage.scrollLeft = drag.left - (event.clientX - drag.x);
    stage.scrollTop = drag.top - (event.clientY - drag.y);
  });
  const endDrag = () => { drag = null; stage.classList.remove("is-panning"); };
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);
}

function attachInvoiceSource(invoice, session, sourcePromise = null) {
  if (!invoice.source_available) return;
  const invoiceId = invoice.invoice_id;
  const detail = $("#invoice-review-detail");
  const wrapper = [...detail.querySelectorAll(".invoice-review-source-wrap")]
    .find((candidate) => candidate.dataset.invoiceId === invoiceId);
  const frame = wrapper?.querySelector("iframe");
  const status = wrapper?.querySelector("[data-invoice-source-status]");
  if (!wrapper || !frame || !status) return;
  const pendingSource = sourcePromise || fetchInvoiceSource(invoiceId, session).then(
    (url) => ({ url }),
    (error) => ({ error }),
  );
  pendingSource.then((result) => {
    if (session !== sessionGeneration || activeInvoiceReview?.invoice_id !== invoiceId || !wrapper.isConnected) return;
    if (result.url) {
      if (/\.(png|jpe?g|gif|webp|bmp|svg)$/i.test(invoice.source_filename || "")) mountInvoiceImageViewer(wrapper, result.url);
      else {
        frame.src = `${result.url}#zoom=page-fit`;
        frame.hidden = false;
      }
      status.remove();
    } else {
      status.textContent = result.error?.message || "Original file is unavailable.";
    }
  });
}

async function loadInvoiceReviewEvidence(details) {
  if (details.dataset.loaded === "true" || details.dataset.loading === "true") return;
  const invoiceId = details.dataset.invoiceId;
  const content = details.querySelector("[data-invoice-evidence-content]");
  const summary = details.querySelector("summary");
  if (!invoiceId || !content || !summary) return;
  details.dataset.loading = "true";
  content.textContent = "Loading OCR evidence…";
  try {
    let evidence = readInvoiceCache(invoiceReviewEvidenceCache, invoiceId);
    if (!evidence) {
      evidence = await api(`/api/invoices/${encodeURIComponent(invoiceId)}/evidence`);
      writeInvoiceCache(invoiceReviewEvidenceCache, invoiceId, evidence, INVOICE_REVIEW_EVIDENCE_CACHE_SIZE);
    }
    if (activeInvoiceReview?.invoice_id !== invoiceId || !details.isConnected) return;
    const elements = Array.isArray(evidence.ocr_elements) ? evidence.ocr_elements : [];
    const tables = Array.isArray(evidence.ocr_tables) ? evidence.ocr_tables : [];
    summary.textContent = `OCR evidence (${elements.length} elements, ${tables.length} tables)`;
    content.innerHTML = elements.map((element) => `<details class="invoice-ocr-element"><summary>Page ${escapeHtml(element.page_number ?? "?")} · ${escapeHtml(element.label || element.type || "OCR text")}</summary><pre>${escapeHtml(element.text || element.content || JSON.stringify(element))}</pre></details>`).join("") || "<p>No OCR text was saved.</p>";
    details.dataset.loaded = "true";
  } catch (error) {
    if (details.isConnected) content.textContent = `Could not load OCR evidence: ${error.message}`;
  } finally {
    delete details.dataset.loading;
  }
}

let invoiceOpenGeneration = 0;

function renderInvoiceReviewList() {
  const statusFilter = $("#invoice-review-filter").value;
  const filteredInvoices = statusFilter === "all"
    ? invoiceReviewItems
    : invoiceReviewItems.filter((invoice) => invoice.processing_status === statusFilter);
  const pageCount = Math.max(1, Math.ceil(filteredInvoices.length / INVOICE_REVIEW_PAGE_SIZE));
  invoiceReviewPage = Math.min(invoiceReviewPage, pageCount);
  const start = (invoiceReviewPage - 1) * INVOICE_REVIEW_PAGE_SIZE;
  $("#invoice-review-list").innerHTML = filteredInvoices.slice(start, start + INVOICE_REVIEW_PAGE_SIZE).map((invoice) => {
    const data = invoice.invoice_data || {};
    const selected = invoice.invoice_id === activeInvoiceReview?.invoice_id;
    const status = invoice.processing_status || "unknown";
    return `<button class="invoice-review-card ${selected ? "active" : ""}" type="button" data-invoice-review-id="${escapeHtml(invoice.invoice_id)}">
      <strong>${escapeHtml(invoice.source_filename || invoice.invoice_id)}</strong>
      <small><span class="invoice-status-badge is-${escapeHtml(({approved: "approved", review_required: "review", failed: "failed", processing: "processing", rejected: "rejected"})[status] || "unknown")}">${escapeHtml(({review_required: "Needs review", failed: "Extraction failed", processing: "Processing", approved: "Approved", rejected: "Rejected"})[status] || status)}</span> <time>${escapeHtml(formatShortDate(invoice.updated_at || invoice.created_at))}</time></small>
    </button>`;
  }).join("") || '<p class="analysis-empty">No invoices match this status.</p>';
  $("#invoice-review-page").textContent = `${filteredInvoices.length ? start + 1 : 0}–${Math.min(start + INVOICE_REVIEW_PAGE_SIZE, filteredInvoices.length)} of ${filteredInvoices.length}`;
  $("#invoice-review-prev").disabled = invoiceReviewPage === 1;
  $("#invoice-review-next").disabled = invoiceReviewPage === pageCount;
}

function renderInvoiceReviewDetail(invoice, { sourcePromise = null } = {}) {
  invoiceProgressGeneration += 1;
  activeInvoiceReview = invoice;
  renderInvoiceReviewList();
  const data = invoice.invoice_data || {};
  const editable = invoice.processing_status === "review_required";
  const canApprove = currentUser?.role === "admin" && editable;
  const canReject = currentUser?.role === "admin" && editable;
  const fields = INVOICE_REVIEW_FIELDS.map(([key, label]) => `<label>${escapeHtml(label)}<input name="${key}" value="${escapeHtml(key === "date" ? formatInvoiceDate(data[key]) : invoiceReviewValue(data[key]))}" ${editable ? "" : "readonly"}></label>`).join("");
  const items = Array.isArray(data.items) ? data.items : [];
  const itemRows = items.map((item, index) => `<fieldset class="invoice-review-item" data-item-index="${index}"><legend>Line item ${index + 1}</legend>
    ${INVOICE_ITEM_FIELDS.map(([key, label]) => `<label>${escapeHtml(label)}${key === "description" ? `<textarea name="items.${index}.${key}" ${editable ? "" : "readonly"}>${escapeHtml(invoiceReviewValue(item?.[key]))}</textarea>` : `<input name="items.${index}.${key}" value="${escapeHtml(invoiceReviewValue(item?.[key]))}" ${editable ? "" : "readonly"}>`}</label>`).join("")}
    ${editable ? `<button class="secondary-button" type="button" data-remove-invoice-item="${index}">Remove line</button>` : ""}
  </fieldset>`).join("");
  const source = invoice.source_available
    ? '<p class="invoice-source-status" data-invoice-source-status role="status">Loading original invoice…</p><iframe class="invoice-review-source" title="Original invoice" hidden></iframe>'
    : '<p class="analysis-empty">Original file is unavailable.</p>';
  const failed = invoice.processing_status === "failed";
  const retry = failed && invoice.source_available ? `
    <form id="invoice-retry-form" data-invoice-id="${escapeHtml(invoice.invoice_id)}">
      <div class="invoice-review-actions">
        <label for="invoice-retry-model">Extraction model</label>
        <select id="invoice-retry-model" name="model_provider">${$("#invoice-model").innerHTML}</select>
        <button class="primary-button" type="submit">Retry extraction</button>
      </div>
      <p class="corpus-note" data-invoice-retry-status role="status"></p>
    </form>` : "";
  const processing = invoice.processing_status === "processing";
  const detail = $("#invoice-review-detail");
  const existingSource = detail.querySelector(".invoice-review-source-wrap");
  const keepSource = existingSource?.dataset.invoiceId === invoice.invoice_id && !!existingSource.querySelector("iframe") === !!invoice.source_available;
  const previousWorkspace = keepSource ? existingSource.parentElement : null;
  if (previousWorkspace) previousWorkspace.removeChild(previousWorkspace.querySelector(".invoice-review-editor"));
  const rendered = document.createElement("div");
  const deleteButton = currentUser?.role === "admin" && !processing
    ? `<div class="invoice-delete-row"><button type="button" data-delete-invoice="${escapeHtml(invoice.invoice_id)}">Delete invoice</button></div>` : "";
  rendered.innerHTML = `
    ${failed ? `<p role="status">Extraction failed${invoice.error_message ? `: ${escapeHtml(invoice.error_message)}` : "."}</p>` : ""}
    ${retry}
    ${processing ? `<div class="upload-status-wrap invoice-processing-progress" aria-busy="true">
      <div class="upload-progress" role="progressbar" aria-label="Invoice extraction" aria-valuetext="OCR and extraction in progress"><span></span></div>
      <p role="status" data-invoice-progress-status>Running OCR and extraction. Status updates automatically.</p>
      <small class="upload-elapsed" data-invoice-progress-elapsed aria-live="off"></small>
    </div>` : ""}
    <div class="invoice-review-workspace">
    <div class="invoice-review-source-wrap" data-invoice-id="${escapeHtml(invoice.invoice_id)}">${source}</div>
    <div class="invoice-review-editor">
    ${(failed || processing) && !Object.keys(data).length ? `<p class="analysis-empty">${failed ? "No extracted data. Retry extraction to create a draft." : "Your draft will appear here when extraction finishes."}</p>` : `<form id="invoice-review-form" data-invoice-id="${escapeHtml(invoice.invoice_id)}">
      <div class="invoice-review-fields">${fields}</div><div id="invoice-review-items">${itemRows}</div>
      ${editable ? `<button class="secondary-button invoice-add-line" type="button" data-add-invoice-item>+ Add line item</button><div class="invoice-review-actions">${canApprove ? "" : `<button class="primary-button" type="submit">Save corrections</button>`}${canApprove ? `<button class="primary-button" type="button" data-approve-invoice>Approve and publish</button>` : ""}${canReject ? `<button class="danger-button" type="button" data-reject-invoice>Reject invoice</button>` : ""}</div>` : `<p class="corpus-note">This invoice is ${escapeHtml(invoice.processing_status)} and read-only.</p>`}
      <p class="corpus-note" data-invoice-edit-status aria-live="polite"></p>
    </form>`}
    <details class="invoice-ocr-evidence" hidden data-invoice-id="${escapeHtml(invoice.invoice_id)}"><summary>OCR evidence · open to load</summary><div class="invoice-ocr-evidence-content" data-invoice-evidence-content>OCR evidence loads when expanded.</div></details>
    ${deleteButton}
    </div></div>`;
  if (keepSource) {
    previousWorkspace.append(rendered.querySelector(".invoice-review-editor"));
    for (const child of [...detail.children]) if (child !== previousWorkspace) child.remove();
    while (rendered.firstElementChild && !rendered.firstElementChild.classList.contains("invoice-review-workspace")) detail.insertBefore(rendered.firstElementChild, previousWorkspace);
  } else {
    detail.replaceChildren(...rendered.childNodes);
    detail.classList.remove("is-entering");
    void detail.offsetWidth;
    detail.classList.add("is-entering");
  }
  if (!keepSource) attachInvoiceSource(invoice, sessionGeneration, sourcePromise);
  detail.querySelector(".invoice-ocr-evidence")?.addEventListener("toggle", (event) => {
    if (event.currentTarget.open) void loadInvoiceReviewEvidence(event.currentTarget);
  });
  if (retry) $("#invoice-retry-model").value = "groq";
  if (processing) watchInvoiceProgress(invoice, invoiceProgressGeneration);
}

async function watchInvoiceProgress(invoice, progressGeneration) {
  const session = sessionGeneration;
  const parsedStart = Date.parse(invoice.updated_at || invoice.created_at);
  const startedAt = Number.isFinite(parsedStart) ? parsedStart : Date.now();
  let nextPollAt = Date.now() + 4000;
  while (
    progressGeneration === invoiceProgressGeneration
    && session === sessionGeneration
    && activeInvoiceReview?.invoice_id === invoice.invoice_id
  ) {
    const elapsed = $("#invoice-review-detail [data-invoice-progress-elapsed]");
    if (!elapsed) return;
    const seconds = Math.floor(Math.max(0, Date.now() - startedAt) / 1000);
    elapsed.textContent = `Elapsed: ${Math.floor(seconds / 60)}m ${seconds % 60}s · Checking status every 4s`;
    await new Promise((resolve) => window.setTimeout(resolve, 1000));
    if (progressGeneration !== invoiceProgressGeneration || session !== sessionGeneration) return;
    if (Date.now() < nextPollAt) continue;
    nextPollAt = Date.now() + 4000;
    let result;
    try {
      result = await api(`/api/invoices/${encodeURIComponent(invoice.invoice_id)}?include_evidence=false`, { cache: "no-store" });
    } catch (error) {
      if (progressGeneration !== invoiceProgressGeneration || session !== sessionGeneration) return;
      $("#invoice-review-detail [data-invoice-progress-status]").textContent =
        `Could not check status: ${error.message}. Reconnecting…`;
      continue;
    }
    if (progressGeneration !== invoiceProgressGeneration || session !== sessionGeneration) return;
    invoiceReviewItems = invoiceReviewItems.map((item) => item.invoice_id === result.invoice_id ? { ...item, ...result } : item);
    if (result.processing_status !== "processing") {
      renderInvoiceReviewDetail(result);
      $("#invoice-review-status").textContent = result.processing_status === "review_required"
        ? "Extraction finished. Review the invoice fields below."
        : result.processing_status === "failed" ? "Extraction failed. You can retry with another model." : `Invoice status: ${result.processing_status}`;
      return;
    }
    activeInvoiceReview = result;
    $("#invoice-review-detail [data-invoice-progress-status]").textContent =
      "Running OCR and extraction. Status updates automatically.";
  }
}

async function refreshInvoiceReview(selectId = activeInvoiceReview?.invoice_id) {
  $("#invoice-review-status").textContent = "Loading invoice drafts…";
  const result = await api("/api/invoices");
  invoiceReviewItems = result.invoices || [];
  renderInvoiceReviewList();
  const target = invoiceReviewItems.find((item) => item.invoice_id === selectId)
    || invoiceReviewItems.find((item) => item.processing_status === "review_required");
  if (target) await openInvoiceReview(target.invoice_id);
  else {
    activeInvoiceReview = null;
    $("#invoice-review-detail").innerHTML = '<p class="analysis-empty">Choose an invoice to review.</p>';
  }
  $("#invoice-review-status").textContent = `${invoiceReviewItems.length} invoice${invoiceReviewItems.length === 1 ? "" : "s"}. Drafts stay private until approved.`;
}

async function openInvoiceReview(invoiceId) {
  const generation = ++invoiceOpenGeneration;
  const session = sessionGeneration;
  const summary = invoiceReviewItems.find((item) => item.invoice_id === invoiceId);
  if (!summary) return;
  const sourcePromise = fetchInvoiceSource(invoiceId, session).then(
    (url) => ({ url }),
    (error) => ({ error }),
  );
  if (generation !== invoiceOpenGeneration || session !== sessionGeneration) return;
  renderInvoiceReviewDetail(structuredClone(summary), { sourcePromise });
}

async function retryInvoiceExtraction(form) {
  const invoiceId = form.dataset.invoiceId;
  invoiceReviewEvidenceCache.delete(invoiceId);
  const path = `/api/invoices/${encodeURIComponent(invoiceId)}`;
  const generation = sessionGeneration;
  const button = form.querySelector('button[type="submit"]');
  const status = form.querySelector("[data-invoice-retry-status]");
  const modelProvider = form.elements.namedItem("model_provider").value;
  button.disabled = true;
  status.textContent = "Starting extraction…";
  try {
    await api(`${path}/retry`, {
      method: "POST",
      body: JSON.stringify({ model_provider: modelProvider }),
    });
  } catch (error) {
    status.textContent = error.message;
    button.disabled = false;
    return;
  }

  if (generation !== sessionGeneration) return;
  const invoice = activeInvoiceReview?.invoice_id === invoiceId ? activeInvoiceReview
    : invoiceReviewItems.find((item) => item.invoice_id === invoiceId);
  if (invoice) {
    const processingInvoice = { ...invoice, processing_status: "processing", error_message: null, updated_at: new Date().toISOString() };
    invoiceReviewItems = invoiceReviewItems.map((item) => item.invoice_id === invoiceId ? processingInvoice : item);
    if (activeInvoiceReview?.invoice_id === invoiceId) renderInvoiceReviewDetail(processingInvoice);
    else renderInvoiceReviewList();
  }
}

function invoiceReviewPayload(form) {
  const data = Object.fromEntries(INVOICE_REVIEW_FIELDS.map(([key]) => [key, form.elements.namedItem(key).value.trim() || null]));
  data.items = [...form.querySelectorAll(".invoice-review-item")].map((row) => Object.fromEntries(
    INVOICE_ITEM_FIELDS.map(([key]) => [key, row.querySelector(`[name="items.${row.dataset.itemIndex}.${key}"]`).value.trim() || null]),
  ));
  return data;
}

async function saveInvoiceReview(form, approve = false) {
  const status = form.querySelector("[data-invoice-edit-status]");
  const invoiceId = form.dataset.invoiceId;
  const button = approve ? form.querySelector("[data-approve-invoice]") : form.querySelector('[type="submit"]');
  button.disabled = true;
  status.textContent = approve ? "Approving invoice…" : "Saving corrections…";
  try {
    const invoiceData = invoiceReviewPayload(form);
    await api(`/api/invoices/${encodeURIComponent(invoiceId)}${approve ? "/approve" : ""}`, {
      method: approve ? "POST" : "PATCH", body: JSON.stringify({ invoice_data: invoiceData }),
    });
    await refreshInvoiceReview(invoiceId);
    $("#invoice-review-status").textContent = approve ? "Invoice approved and published to analytics." : "Corrections saved.";
  } catch (error) {
    status.textContent = error.message;
    button.disabled = false;
  }
}

async function rejectInvoice(form) {
  const invoiceId = form.dataset.invoiceId;
  if (!(await confirmDialog({ title: "Reject this invoice?", message: "It stays available for review but will not be published to analytics.", confirmLabel: "Reject invoice", danger: true }))) return;
  const button = form.querySelector("[data-reject-invoice]");
  const status = form.querySelector("[data-invoice-edit-status]");
  button.disabled = true;
  status.textContent = "Rejecting invoice…";
  try {
    await api(`/api/invoices/${encodeURIComponent(invoiceId)}/reject`, { method: "POST" });
    await refreshInvoiceReview(invoiceId);
    $("#invoice-review-status").textContent = "Invoice rejected and kept out of analytics.";
  } catch (error) {
    status.textContent = error.message;
    button.disabled = false;
  }
}

$("#invoice-review-refresh").addEventListener("click", () => refreshInvoiceReview().catch((error) => {
  $("#invoice-review-status").textContent = `Could not load invoices: ${error.message}`;
}));
$("#invoice-review-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-invoice-review-id]");
  if (button) openInvoiceReview(button.dataset.invoiceReviewId).catch((error) => {
    $("#invoice-review-status").textContent = error.message;
  });
});
$("#invoice-review-filter").addEventListener("change", () => {
  invoiceReviewPage = 1;
  renderInvoiceReviewList();
});
$("#invoice-review-prev").addEventListener("click", () => {
  invoiceReviewPage = Math.max(1, invoiceReviewPage - 1);
  renderInvoiceReviewList();
});
$("#invoice-review-next").addEventListener("click", () => {
  invoiceReviewPage += 1;
  renderInvoiceReviewList();
});
$("#invoice-review-detail").addEventListener("submit", (event) => {
  if (event.target.id === "invoice-retry-form") {
    event.preventDefault();
    retryInvoiceExtraction(event.target);
    return;
  }
  if (event.target.id !== "invoice-review-form") return;
  event.preventDefault();
  saveInvoiceReview(event.target);
});
async function deleteInvoice(button) {
  const invoiceId = button.dataset.deleteInvoice;
  if (!(await confirmDialog({ title: "Delete this invoice?", message: "The invoice, its file and any published analytics rows are removed. This cannot be undone.", confirmLabel: "Delete invoice", danger: true }))) return;
  button.disabled = true;
  try {
    await api(`/api/invoices/${encodeURIComponent(invoiceId)}`, { method: "DELETE" });
    invoiceReviewEvidenceCache.delete(invoiceId);
    activeInvoiceReview = null;
    await refreshInvoiceReview();
    $("#invoice-review-status").textContent = "Invoice deleted.";
  } catch (error) {
    button.disabled = false;
    $("#invoice-review-status").textContent = `Could not delete the invoice: ${error.message}`;
  }
}

$("#invoice-review-detail").addEventListener("click", (event) => {
  const remove_ = event.target.closest("[data-delete-invoice]");
  if (remove_) return deleteInvoice(remove_);
  const form = event.target.closest("#invoice-review-form");
  if (!form) return;
  if (event.target.closest("[data-approve-invoice]")) return saveInvoiceReview(form, true);
  if (event.target.closest("[data-reject-invoice]")) return rejectInvoice(form);
  if (event.target.closest("[data-add-invoice-item]")) {
    const currentData = invoiceReviewPayload(form);
    currentData.items.push(Object.fromEntries(INVOICE_ITEM_FIELDS.map(([key]) => [key, null])));
    activeInvoiceReview.invoice_data = currentData;
    renderInvoiceReviewDetail(activeInvoiceReview);
  }
  const remove = event.target.closest("[data-remove-invoice-item]");
  if (remove) {
    const index = Number(remove.dataset.removeInvoiceItem);
    const currentData = invoiceReviewPayload(form);
    currentData.items.splice(index, 1);
    activeInvoiceReview.invoice_data = currentData;
    renderInvoiceReviewDetail(activeInvoiceReview);
  }
});

async function refreshKnowledgeDocuments() {
  $("#knowledge-documents-status").textContent = "Loading indexed sources…";
  const result = await api("/api/admin/knowledge-documents");
  knowledgeDocuments = result.documents;
  if (hasPermission(currentUser, "manage_knowledge") || hasPermission(currentUser, "list_processing_documents")) renderKnowledgeDocuments();
  if (hasPermission(currentUser, "process_documents")) renderParsedChunkInspector(knowledgeDocuments);
}

function renderOcrDiagnostics(diagnostics) {
  if (!Array.isArray(diagnostics) || diagnostics.length === 0) return "";
  return diagnostics.map((item) => {
    const message = item.reason === "low_mean_word_confidence"
      ? `Embedded image OCR skipped: confidence ${formatNumber(item.mean_word_confidence)}/100 was below the ${formatNumber(item.minimum_word_confidence)}/100 threshold.`
      : `Embedded image OCR skipped: only ${formatNumber(item.word_count)} words were recognized.`;
    return `<p class="ocr-diagnostic" role="note"><strong>OCR review needed.</strong> ${escapeHtml(message)} No OCR-derived text or table from this image region was added; inspect the original page.</p>`;
  }).join("");
}

function renderParsedChunks(chunks, documentId) {
  $("#parsed-chunk-list").innerHTML = chunks.map((chunk) => {
    const pageNumber = chunk.metadata?.page_number;
    const isPdf = String(chunk.metadata?.format || "").toLowerCase() === "pdf"
      || /\.pdf(?:$|[?#])/i.test(String(chunk.metadata?.source_url || ""));
    const sourceUrl = uploadedSourcePageUrl(documentId, isPdf ? pageNumber : null)
      || sourcePageUrl(chunk.metadata?.source_url, isPdf ? pageNumber : null);
    const sourceLabel = isPdf && pageNumber ? `Open original PDF · page ${formatNumber(pageNumber)}` : "Open original document";
    return `
    <article class="candidate-row" id="document-chunk-${chunk.chunk_index}">
        <div class="candidate-heading"><strong>${pageNumber ? `Page ${formatNumber(pageNumber)} · ` : ""}Passage ${formatNumber(chunk.chunk_index + 1)}</strong><span>${escapeHtml(chunk.metadata?.text_extraction_method || "parser output")}</span></div>
      ${sourceUrl ? `<a class="document-link" href="${escapeHtml(sourceUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(sourceLabel)}</a>` : ""}
      ${renderOcrDiagnostics(chunk.metadata?.ocr_diagnostics)}
      <blockquote>${escapeHtml(chunk.content)}</blockquote>
      <details class="candidate-source"><summary>Parser metadata</summary><pre>${escapeHtml(JSON.stringify(chunk.metadata, null, 2))}</pre></details>
    </article>`;
  }).join("") || '<p class="loading-card">No parsed passages at this offset.</p>';
}

async function loadOcrTestRuns() {
  const result = await api("/api/upload-tests");
  $("#ocr-test-runs").innerHTML = result.runs.map((run) => {
    const config = run.processor_config || {};
    const engine = config.parser_engine;
    const selected = config.parser_settings?.[engine] || config;
    const intent = config.intent || "document";
    const parserSettings = intent === "document"
      ? `Document · Docling · ${selected.docling_device || "cpu"} · OCR ${selected.docling_ocr ? "on" : "off"} (${selected.docling_ocr_language || "vi"}) · tables ${selected.docling_table_structure ? "on" : "off"} · ${selected.docling_num_threads || 4} threads`
      : intent === "invoice" ? "Invoice extraction · Docling OCR + configured model" : "Legacy processing run";
    const settings = parserSettings;
    const previewSummary = run.page_count ? `${formatNumber(run.page_count)} page previews` : "no page previews";
    const processingSummary = `processing ${formatDuration(run.runtime_info?.processing_time_ms)}`;
    return `<button type="button" class="ocr-run-button" data-ocr-run-id="${escapeHtml(run.run_id)}"><strong>${escapeHtml(run.source_filename)}</strong><span>${escapeHtml(formatDateTime(run.created_at))} · ${processingSummary} · ${previewSummary} · ${formatNumber(run.element_count)} parser elements · ${formatNumber(run.table_count)} tables · ${escapeHtml(settings)}</span></button>`;
  }).join("") || '<p class="loading-card">No upload tests yet. Upload a supported document above to create one.</p>';
}

function renderOcrTestDetails(run) {
  const previewPages = run.pages || [];
  const invoiceExtraction = run.runtime_info?.invoice_extraction;
  const invoiceOutput = invoiceExtraction ? `<section class="ocr-test-invoice">
    <div class="candidate-heading"><strong>Invoice JSON draft</strong><span>${escapeHtml(invoiceExtraction.model || "Text model")} · ${invoiceExtraction.review_required ? "review required" : "status unknown"}</span></div>
    <p class="corpus-note">Schema ${escapeHtml(invoiceExtraction.schema_version || "invoice.v1")} · inference ${formatDuration((invoiceExtraction.metrics?.inference_seconds || 0) * 1000)} · this draft is separate from the parser elements and table output.</p>
    <pre>${escapeHtml(JSON.stringify(invoiceExtraction.fields ?? null, null, 2))}</pre>
    ${invoiceExtraction.parse_error ? `<p class="corpus-note" data-state="warning">${escapeHtml(invoiceExtraction.parse_error)}. Raw model response is available below.</p>` : ""}
    ${invoiceExtraction.raw_response ? `<details class="candidate-source"><summary>Raw model response</summary><pre>${escapeHtml(invoiceExtraction.raw_response)}</pre></details>` : ""}
  </section>` : "";
  const singlePreviewPage = previewPages.length === 1 ? Number(previewPages[0]) : null;
  const elementPage = (element) => element.metadata?.page_number;
  const tablePage = (table) => table.page_number ?? table.metadata?.page_number;
  const inferredPageAssignment = singlePreviewPage != null && (
    run.elements.some((element) => elementPage(element) == null)
    || run.tables.some((table) => tablePage(table) == null)
  );
  const allPages = [...new Set([
    ...previewPages,
    ...run.elements.map((element) => elementPage(element) == null ? NaN : Number(elementPage(element))).filter(Number.isFinite),
    ...run.tables.map((table) => tablePage(table) == null ? NaN : Number(tablePage(table))).filter(Number.isFinite),
  ])].sort((a, b) => a - b);
  const pageContent = allPages.map((pageNumber, pageIndex) => {
    const elements = run.elements.filter((element) => {
      const value = elementPage(element);
      return value == null ? singlePreviewPage === pageNumber : Number(value) === pageNumber;
    });
    const tables = run.tables.filter((table) => {
      const value = tablePage(table);
      return value == null ? singlePreviewPage === pageNumber : Number(value) === pageNumber;
    });
    const pageSize = run.runtime_info?.parser_page_sizes?.[String(pageNumber)]
      || run.runtime_info?.preview_page_sizes?.[String(pageNumber)];
    const pageWidth = Number(pageSize?.width);
    const pageHeight = Number(pageSize?.height);
    const hasOutOfBoundsBox = elements.some((element) => {
      const metadata = element.metadata || {};
      const bbox = metadata.bbox;
      if (metadata.bbox_coordinate_system !== "docling_page_coordinate" || !Array.isArray(bbox) || bbox.length !== 4) return false;
      const [left, top, right, bottom] = bbox.map(Number);
      return [left, top, right, bottom].every(Number.isFinite)
        && (left < -1 || top < -1 || right > pageWidth + 1 || bottom > pageHeight + 1);
    });
    const boxes = hasOutOfBoundsBox ? "" : elements.flatMap((element) => {
      const metadata = element.metadata || {};
      const bbox = metadata.bbox;
      if (
        metadata.bbox_coordinate_system !== "docling_page_coordinate"
        || !Array.isArray(bbox) || bbox.length !== 4
        || !Number.isFinite(pageWidth) || !Number.isFinite(pageHeight)
        || pageWidth <= 0 || pageHeight <= 0
      ) return [];
      const [left, top, right, bottom] = bbox.map(Number);
      if (![left, top, right, bottom].every(Number.isFinite)) return [];
      const x = Math.max(0, Math.min(pageWidth, left));
      const y = Math.max(0, Math.min(pageHeight, top));
      const width = Math.max(0, Math.min(pageWidth, right) - x);
      const height = Math.max(0, Math.min(pageHeight, bottom) - y);
      if (!width || !height) return [];
      const label = String(metadata.element_type || "text").toLowerCase().replace(/[^a-z0-9_-]/g, "");
      const snippet = String(element.content || "").replace(/\s+/g, " ").slice(0, 100);
      const linkId = `${pageNumber}:${element.element_index}`;
      return [`<g class="layout-region layout-region-${escapeHtml(label)}" data-bbox-link="${escapeHtml(linkId)}"><title>Element ${formatNumber(element.element_index + 1)} · ${escapeHtml(label)}${snippet ? `: ${escapeHtml(snippet)}` : ""}</title><rect x="${x}" y="${y}" width="${width}" height="${height}" /></g>`];
    }).join("");
    const pagePreviewImage = `<img loading="lazy" alt="Rendered source page ${formatNumber(pageNumber)}" src="/api/upload-tests/${encodeURIComponent(run.run_id)}/pages/${pageNumber}/preview">`;
    const pagePreview = boxes && pageSize
      ? `<div class="ocr-layout-preview">${pagePreviewImage}<svg viewBox="0 0 ${pageWidth} ${pageHeight}" preserveAspectRatio="none" aria-label="Parser element bounding boxes">${boxes}</svg></div>`
      : pagePreviewImage;
    const missingBoxScale = !pageSize && elements.some((element) => Array.isArray(element.metadata?.bbox));
    const ocrDiagnostics = elements.flatMap((element) => element.metadata?.ocr_diagnostics || []);
    const tablesHtml = tables.map((table) => {
      const data = table.structured_data || {};
      const context = table.context || {};
      const columns = Array.isArray(data.columns) ? data.columns : [];
      const rows = Array.isArray(data.rows) ? data.rows : [];
      const headers = columns.length ? columns : [...new Set(rows.flatMap((row) => Object.keys(row || {})))];
      const tableMinWidth = Math.max(460, headers.length * 115);
      const metadata = table.metadata || {};
      const parserMetadata = metadata.parser_details || {};
      const ocr = { ...(metadata.ocr || parserMetadata.ocr || {}) };
      if (!ocr.engine && parserMetadata.parser === "paddleocr.PP-StructureV3") {
        ocr.engine = parserMetadata.parser;
        ocr.render_scale = parserMetadata.render_scale;
      }
      const bbox = Array.isArray(metadata.bbox)
        ? metadata.bbox.map((value) => Number(value).toFixed(1)).join(" · ")
        : "Not available";
      const continuation = [
        metadata.continued_from_page && `from page ${formatNumber(metadata.continued_from_page)}`,
        metadata.continued_to_page && `to page ${formatNumber(metadata.continued_to_page)}`,
      ].filter(Boolean).join(" · ");
      const parserDetails = [
        ["OCR", [ocr.engine, ocr.language && `language ${ocr.language}`, ocr.table_psm && `PSM ${ocr.table_psm}`, ocr.render_scale && `scale ${ocr.render_scale}×`, ocr.mean_word_confidence != null && `mean word confidence ${ocr.mean_word_confidence}/100`, ocr.orientation_correction_degrees && `rotation corrected ${ocr.orientation_correction_degrees}°`, ocr.deskew_correction_degrees && `deskew corrected ${ocr.deskew_correction_degrees}°`].filter(Boolean).join(" · ") || "Not available"],
        ["Extraction", metadata.table_extraction_method || parserMetadata.table_extraction_method || parserMetadata.table_model || "Not available"],
        ["Detection", metadata.table_detection_strategy || parserMetadata.table_detection_strategy || parserMetadata.layout_model || "Not available"],
        ["Table region", `${bbox}${metadata.bbox_coordinate_system ? ` (${metadata.bbox_coordinate_system})` : ""}`],
        ["Structure", `${formatNumber(rows.length)} rows · ${formatNumber(headers.length)} columns`],
        ...(continuation ? [["Continuation", continuation]] : []),
      ];
      return `<article class="ocr-test-table"><h5>Table ${formatNumber(table.table_index + 1)} <span>${formatNumber(rows.length)} rows</span></h5>
        ${headers.length ? `<div class="ocr-test-table-wrap"><table class="extracted-table" style="min-width:${tableMinWidth}px"><thead><tr>${headers.map((column) => `<th>${escapeHtml(column)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${headers.map((column) => `<td>${escapeHtml(row?.[column] ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : `<pre>${escapeHtml(JSON.stringify(data, null, 2))}</pre>`}
        <details class="candidate-source"><summary>Table context</summary><dl class="ocr-context-list">
          <dt>Source</dt><dd>${escapeHtml(context.source_filename || run.source_filename)}</dd>
          <dt>Section</dt><dd>${escapeHtml(context.section_title || "Not extracted")}</dd>
          <dt>Table title</dt><dd>${escapeHtml(context.table_title || "Not extracted")}</dd>
          <dt>Unit</dt><dd>${escapeHtml(context.unit || "Not extracted")}</dd>
          <dt>Reporting periods</dt><dd>${escapeHtml((context.reporting_periods || []).join(", ") || "Not extracted")}</dd>
        </dl></details>
        <dl class="ocr-context-list">${parserDetails.map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd>`).join("")}</dl>
        <details class="candidate-source"><summary>Detailed parser metadata</summary><pre>${escapeHtml(JSON.stringify(metadata, null, 2))}</pre></details></article>`;
    }).join("");
    return `<details class="ocr-test-page" ${pageIndex === 0 ? "open" : ""}>
      <summary>Page ${formatNumber(pageNumber)} · ${formatNumber(elements.length)} parser elements · ${formatNumber(tables.length)} tables</summary>
      <div class="ocr-test-page-content">
      <section class="ocr-test-raw"><h4>Raw page</h4>${pagePreview}</section>
      <section class="ocr-test-extracted"><h4>Extracted output</h4>
        ${missingBoxScale ? '<p class="corpus-note">This run has element boxes but no saved page dimensions. Re-run Upload Test to overlay them on the page.</p>' : ""}
        ${hasOutOfBoundsBox ? '<p class="corpus-note">Saved element boxes do not fit the page dimensions for this older run, so the overlay is hidden. Re-run Upload Test to save matching parser coordinates.</p>' : ""}
        ${inferredPageAssignment ? '<p class="corpus-note">Page assignment inferred from the only preview; parser metadata has no page number.</p>' : ""}
        ${renderOcrDiagnostics(ocrDiagnostics)}
        <details class="ocr-test-elements"><summary>Document elements · ${formatNumber(elements.length)} elements</summary>${elements.map((element) => `<article class="ocr-test-element" data-bbox-link="${escapeHtml(`${pageNumber}:${element.element_index}`)}" tabindex="0" aria-label="Element ${formatNumber(element.element_index + 1)} on page ${formatNumber(pageNumber)}"><div class="candidate-heading"><strong>Element ${formatNumber(element.element_index + 1)}</strong><span>${formatNumber(element.content.length)} chars · ${escapeHtml(element.metadata?.element_type || "text")} · ${escapeHtml(element.metadata?.text_extraction_method || "parser output")}</span></div><pre>${escapeHtml(element.content)}</pre><details class="candidate-source"><summary>Element metadata</summary><pre>${escapeHtml(JSON.stringify(element.metadata, null, 2))}</pre></details></article>`).join("") || '<p class="ocr-test-empty">No parser elements on this page.</p>'}</details>
        <h4 class="ocr-test-table-heading">Extracted tables</h4>
        ${tablesHtml || '<p class="ocr-test-empty">No structured table detected on this page.</p>'}
      </section>
      </div>
    </details>`;
  }).join("");
  const unpagedElements = run.elements.filter((element) => elementPage(element) == null && singlePreviewPage == null);
  const unpagedTables = run.tables.filter((table) => tablePage(table) == null && singlePreviewPage == null);
  const unpagedOutput = unpagedElements.length || unpagedTables.length
    ? `<section class="ocr-test-page">
        <h3>Document content · no page previews</h3>
        <section class="ocr-test-extracted"><h4>Extracted output · ${formatNumber(unpagedElements.length)} document elements</h4>
          ${unpagedElements.map((element) => `<article class="ocr-test-element"><div class="candidate-heading"><strong>Element ${formatNumber(element.element_index + 1)}</strong><span>${formatNumber(element.content.length)} chars · ${escapeHtml(element.metadata?.element_type || "text")} · ${escapeHtml(element.metadata?.text_extraction_method || "parser output")}</span></div><pre>${escapeHtml(element.content)}</pre><details class="candidate-source"><summary>Element metadata</summary><pre>${escapeHtml(JSON.stringify(element.metadata, null, 2))}</pre></details></article>`).join("") || '<p class="ocr-test-empty">No parser elements.</p>'}
          <h4 class="ocr-test-table-heading">Extracted tables · ${formatNumber(unpagedTables.length)}</h4>
          ${unpagedTables.map((table) => {
            const data = table.structured_data || {};
            const rows = Array.isArray(data.rows) ? data.rows : [];
            const columns = Array.isArray(data.columns) && data.columns.length
              ? data.columns : [...new Set(rows.flatMap((row) => Object.keys(row || {})))];
            const tableMinWidth = Math.max(460, columns.length * 115);
            const location = table.metadata?.sheet_name ? ` · ${escapeHtml(table.metadata.sheet_name)}` : "";
            return `<article class="ocr-test-table"><h5>Table ${formatNumber(table.table_index + 1)}${location} <span>${formatNumber(rows.length)} rows</span></h5>
              ${columns.length ? `<div class="ocr-test-table-wrap"><table class="extracted-table" style="min-width:${tableMinWidth}px"><thead><tr>${columns.map((column) => `<th>${escapeHtml(column)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${columns.map((column) => `<td>${escapeHtml(row?.[column] ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : `<pre>${escapeHtml(JSON.stringify(data, null, 2))}</pre>`}
              <details class="candidate-source"><summary>Table metadata</summary><pre>${escapeHtml(JSON.stringify(table.metadata, null, 2))}</pre></details></article>`;
          }).join("") || '<p class="ocr-test-empty">No unpaged structured tables.</p>'}
        </section>
      </section>`
    : "";
  const processingSummary = `Processing time: ${formatDuration(run.runtime_info?.processing_time_ms)}`;
  $("#ocr-test-results").innerHTML = `<article class="ocr-test-run">
    <div class="candidate-heading"><strong>${escapeHtml(run.source_filename)}</strong><span>${processingSummary} · ${run.page_count ? `${formatNumber(run.page_count)} page previews` : "No page previews"} · ${formatNumber(run.elements.length)} parser elements · ${formatNumber(run.tables.length)} tables</span></div>
    <p class="corpus-note">SHA-256: <code>${escapeHtml(run.source_sha256)}</code></p>
    <details class="candidate-source"><summary>Parser configuration and versions</summary><pre>${escapeHtml(JSON.stringify({processor_config:run.processor_config,runtime_info:run.runtime_info},null,2))}</pre></details>
    ${invoiceOutput}
    <div class="ocr-test-pages">${pageContent}${unpagedOutput}</div>
  </article>`;
}

function setUploadTestHighlight(item) {
  const page = item.closest(".ocr-test-page-content");
  if (!page) return;
  page.querySelectorAll("[data-bbox-link]").forEach((linkedItem) => {
    linkedItem.classList.toggle("is-highlighted", linkedItem.dataset.bboxLink === item.dataset.bboxLink);
  });
}

function clearUploadTestHighlight(item) {
  item.closest(".ocr-test-page-content")?.querySelectorAll(".is-highlighted").forEach((linkedItem) => {
    linkedItem.classList.remove("is-highlighted");
  });
}

document.addEventListener("pointerover", (event) => {
  const item = event.target.closest?.("[data-bbox-link]");
  if (!item || (event.relatedTarget instanceof Element && item.contains(event.relatedTarget))) return;
  setUploadTestHighlight(item);
});

document.addEventListener("pointerout", (event) => {
  const item = event.target.closest?.("[data-bbox-link]");
  if (!item || (event.relatedTarget instanceof Node && item.contains(event.relatedTarget))) return;
  const nextItem = event.relatedTarget instanceof Element ? event.relatedTarget.closest("[data-bbox-link]") : null;
  if (nextItem && nextItem.closest(".ocr-test-page-content") === item.closest(".ocr-test-page-content")) {
    setUploadTestHighlight(nextItem);
  } else {
    clearUploadTestHighlight(item);
  }
});

document.addEventListener("focusin", (event) => {
  const item = event.target.closest?.("[data-bbox-link]");
  if (item) setUploadTestHighlight(item);
});

document.addEventListener("focusout", (event) => {
  const item = event.target.closest?.("[data-bbox-link]");
  if (!item) return;
  const nextItem = event.relatedTarget instanceof Element ? event.relatedTarget.closest("[data-bbox-link]") : null;
  if (nextItem && nextItem.closest(".ocr-test-page-content") === item.closest(".ocr-test-page-content")) {
    setUploadTestHighlight(nextItem);
  } else {
    clearUploadTestHighlight(item);
  }
});

async function openOcrTestRun(runId) {
  $("#ocr-test-results").innerHTML = '<p class="loading-card">Loading test pages and parser output…</p>';
  try {
    renderOcrTestDetails(await api(`/api/upload-tests/${encodeURIComponent(runId)}`));
  } catch (error) {
    $("#ocr-test-results").innerHTML = `<p class="loading-card">${escapeHtml(error.message)}</p>`;
  }
}

const DOCUMENT_UPLOAD_EXTENSIONS = [
  ".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".csv", ".txt", ".md",
  ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp", ".svg", ".heic", ".heif", ".avif",
];

function updateUploadTestParserSettings() {
  const intent = $("#ocr-test-parser").value;
  document.querySelectorAll("#ocr-test-form [data-parser-settings]").forEach((fieldset) => {
    const active = fieldset.dataset.parserSettings === intent;
    fieldset.hidden = !active;
    fieldset.querySelectorAll("input, select, textarea").forEach((control) => {
      control.disabled = !active;
    });
  });
  $("#ocr-test-file").accept = intent === "document"
    ? DOCUMENT_UPLOAD_EXTENSIONS.join(",")
    : ".pdf,.png,.jpg,.jpeg,.tif,.tiff,.webp";
}

$("#ocr-test-parser").addEventListener("change", updateUploadTestParserSettings);
updateUploadTestParserSettings();

// The chrome is English, so numbers group with commas: "3.180" reads as 3.18 to an English reader.
function formatNumber(value) {
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(value);
}

// "12 Nov 2026, 16:20" cannot be misread the way 11/12/2026 is (day-first in VN, month-first in US).
const DATE_TIME_FORMAT = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const SHORT_DATE_FORMAT = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
// Figures count up from zero once when they appear, keeping their decimals and unit.
function countUp(element) {
  element.dataset.value ??= element.textContent;
  const match = element.dataset.value.match(/^([\d,]*\.?\d+)(.*)$/);
  if (!match || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const target = Number(match[1].replaceAll(",", ""));
  const decimals = (match[1].split(".")[1] || "").length;
  const started = performance.now();
  const step = (now) => {
    // a frame timestamp can precede `started`; clamp so the count never shows a negative value
    const t = Math.min(1, Math.max(0, (now - started) / 700));
    const value = target * (1 - (1 - t) ** 3);
    element.textContent = value.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + match[2];
    if (t < 1 && element.isConnected) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function formatShortDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value ?? "") : SHORT_DATE_FORMAT.format(date);
}

function formatDateTime(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value ?? "") : DATE_TIME_FORMAT.format(date);
}

// People read names, not identifiers; unknown keys fall back to a readable form of the key.
const ROLE_NAMES = {
  customer: "Customer",
  ...Object.fromEntries(Object.entries(UPLOAD_ROLE_LABELS).map(([key, [label]]) => [key, label])),
  document_uploader: "Document uploader", document_processing_owner: "Document processing owner", tester: "Tester",
};
const PERMISSION_NAMES = {
  view_corpus: "See the document list", ask_documents: "Ask about documents", view_analytics: "Use analytics",
  run_sql_analytics: "Query sales data", upload_documents: "Upload documents", classify_documents: "Classify documents",
  manage_access: "Manage access", manage_knowledge: "Manage the knowledge base", view_agent_monitoring: "See agent monitoring",
  list_processing_documents: "See document processing", process_documents: "Process documents", inspect_parsing: "Inspect parsing",
  review_invoices: "Review invoices", run_upload_tests: "Run upload tests", review_upload_tests: "Review upload tests",
};
const AGENT_NAMES = {
  knowledge: "Knowledge", sql: "Analytics", sql_analytics: "Analytics", analytics: "Analytics", auto: "Auto", agentic: "Auto (planner)",
  hybrid: "Knowledge + analytics", dashboard: "Dashboard", report: "Report", general: "General chat",
};
function displayName(names, key) {
  if (key == null) return "—";
  return names[key] ?? String(key).replace(/_/g, " ").replace(/^\w/, (letter) => letter.toUpperCase());
}

function formatDuration(milliseconds) {
  const value = Number(milliseconds);
  if (!Number.isFinite(value)) return "time unavailable";
  return value < 1000 ? `${formatNumber(value)} ms` : `${formatNumber(value / 1000)} s`;
}

function formatFinancialValue(value) {
  const parsed = typeof value === "number" ? value : Number(String(value ?? "").trim());
  return Number.isFinite(parsed)
    ? new Intl.NumberFormat("vi-VN", { useGrouping: true, maximumFractionDigits: 3 }).format(parsed)
    : "—";
}

function renderCommerceEvidence(rows, group) {
  if (!Array.isArray(rows) || !rows.length) return "";
  const columns = [...new Set(rows.flatMap((row) => Object.keys(row || {})))];
  if (!columns.length) return "";
  const header = columns.map((key) => `<th>${escapeHtml(key.replaceAll("_", " "))}</th>`).join("");
  const body = rows.map((row) => `<tr>${columns.map((key) => {
    const value = row?.[key];
    const text = typeof value === "number"
      ? new Intl.NumberFormat("en-US", {maximumFractionDigits: 8}).format(value)
      : value === true ? "Yes" : value === false ? "No" : value == null ? "—" : String(value);
    return `<td>${escapeHtml(text)}</td>`;
  }).join("")}</tr>`).join("");
  return `<details class="citation-observations"><summary>Inspect structured SQL observations · ${rows.length} rows</summary><div class="commerce-table-wrap"><table aria-label="${escapeHtml(group || "Commerce SQL observations")}"><thead><tr>${header}</tr></thead><tbody>${body}</tbody></table></div></details>`;
}

function renderDashboardVisualization(visualization) {
  if (visualization?.type !== "line" || !Array.isArray(visualization.categories) || visualization.categories.length < 2) return "";
  const categories = visualization.categories;
  const series = (visualization.series || []).filter((item) =>
    typeof item.name === "string" && Array.isArray(item.values) && item.values.length === categories.length
      && item.values.filter(Number.isFinite).length >= 2
  );
  if (!series.length) return "";
  const width = 680;
  const height = 270;
  const left = 70;
  const right = 22;
  const top = 24;
  const bottom = 42;
  const plotWidth = width - left - right;
  const plotHeight = height - top - bottom;
  const colors = ["#2463b5", "#da8a2d", "#24866b", "#8758a8"];
  const charts = series.map((item, seriesIndex) => {
    const values = item.values.map((value) => Number.isFinite(value) ? value : null);
    const observedMax = Math.max(...values.filter((value) => value !== null), 0) || 1;
    const max = visualization.unit === "%" ? Math.max(100, observedMax) : observedMax * 1.1;
    const x = (index) => left + (categories.length === 1 ? plotWidth / 2 : index * plotWidth / (categories.length - 1));
    const y = (value) => top + plotHeight - value / max * plotHeight;
    const segments = [];
    let segment = [];
    values.forEach((value, index) => {
      if (value === null) {
        if (segment.length > 1) segments.push(segment);
        segment = [];
      } else segment.push(`${segment.length ? "L" : "M"}${x(index).toFixed(1)},${y(value).toFixed(1)}`);
    });
    if (segment.length > 1) segments.push(segment);
    const grid = [0, 0.5, 1].map((fraction) => {
      const yPos = top + plotHeight - fraction * plotHeight;
      return `<g><line x1="${left}" y1="${yPos}" x2="${width - right}" y2="${yPos}" class="chart-gridline"/><text x="${left - 9}" y="${yPos + 4}" text-anchor="end" class="chart-axis-label">${escapeHtml(formatNumber(max * fraction))}</text></g>`;
    }).join("");
    const points = values.map((value, index) => value === null ? "" :
      `<circle cx="${x(index)}" cy="${y(value)}" r="4" fill="${colors[seriesIndex % colors.length]}"><title>FY ${escapeHtml(categories[index])}: ${escapeHtml(formatFinancialValue(value))} ${escapeHtml(visualization.unit)}</title></circle>`
    ).join("");
    const xLabels = categories.map((category, index) =>
      `<text x="${x(index)}" y="${height - 13}" text-anchor="middle" class="chart-axis-label">${escapeHtml(category)}</text>`
    ).join("");
    return `<article class="answer-chart"><h4>${escapeHtml(item.name)} · ${escapeHtml(visualization.unit)}</h4><svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(item.name)} by fiscal year">${grid}<line x1="${left}" y1="${top}" x2="${left}" y2="${top + plotHeight}" class="chart-axis"/>${segments.map((path) => `<path d="${path.join(" ")}" fill="none" stroke="${colors[seriesIndex % colors.length]}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`).join("")}${points}${xLabels}</svg></article>`;
  }).join("");
  return `<section class="answer-visualization"><h3>${escapeHtml(visualization.title || "Verified data trend")}</h3>${charts}<p class="chart-note">Chart values come from the cited database observations. Review the source and scope in the response above.</p></section>`;
}

// The verified seal: a stamped ring with a check that draws itself in.
const SEAL_MARK = '<span class="answer-seal" aria-hidden="true"><svg viewBox="0 0 100 100"><circle class="seal-outer" cx="50" cy="50" r="46"/><circle class="seal-inner" cx="50" cy="50" r="38"/><path class="seal-check" d="M35 51 l10 10 l20 -22"/></svg></span>';

// LaTeX in an answer, drawn with KaTeX's own fonts: Chrome misplaces MathML braces when no math font is installed. A single "$" also marks money, so
// inline math has to touch both signs and be one letter or hold a character prices do not.
const ANSWER_MATH = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\((.+?)\\\)|\$(?=[^$\n]*[\\_^{}()=]|[A-Za-z]\$)([^\s$](?:[^$\n]*[^\s$])?)\$(?!\d)/g;

function renderAnswerBody(answer) {
  const formulas = [];
  // Taken out before the text is split into lines, cells and bold, and put back at the end.
  const text = String(answer || "").replace(ANSWER_MATH, (source, block, bracket, paren, inlineMath) => {
    if (!window.katex) return source; // the library did not load: show the formula as written
    const tex = block ?? bracket ?? paren ?? inlineMath;
    try {
      formulas.push(window.katex.renderToString(tex.trim(), {
        displayMode: (block ?? bracket) !== undefined,
      }));
    } catch {
      return source;
    }
    return `\uE000${formulas.length - 1}\uE001`;
  });
  const lines = text.split(/\r?\n/);
  const blocks = [];
  let paragraph = [];
  const inline = (value) => escapeHtml(value)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\s*\[(S\d+)\]([.,;:!?)]?)/g, '<span class="cite-glue"><a class="cite-ref" href="#" data-cite="$1" aria-label="Source $1">$1</a>$2</span>');
  const cells = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "")
    .split(/(?<!\\)\|/).map((cell) => cell.trim().replace(/\\\|/g, "|"));
  const isRow = (line) => /^\s*\|.*\|\s*$/.test(line);
  const isDivider = (line) => isRow(line)
    && cells(line).every((cell) => /^:?-{3,}:?$/.test(cell));
  const flushParagraph = () => {
    if (paragraph.length) blocks.push(`<p>${paragraph.map(inline).join("<br>")}</p>`);
    paragraph = [];
  };

  for (let index = 0; index < lines.length;) {
    if (isRow(lines[index]) && isDivider(lines[index + 1] || "")) {
      flushParagraph();
      const headings = cells(lines[index]);
      index += 2;
      const rows = [];
      while (index < lines.length && isRow(lines[index])) rows.push(cells(lines[index++]));
      const header = headings.map((cell) => `<th scope="col">${inline(cell)}</th>`).join("");
      const body = rows.map((row) => `<tr>${headings.map((_, column) =>
        `<td>${inline(row[column] || "")}</td>`).join("")}</tr>`).join("");
      blocks.push(`<div class="commerce-table-wrap answer-markdown-table"><table aria-label="Answer details"><thead><tr>${header}</tr></thead><tbody>${body}</tbody></table></div>`);
      continue;
    }
    if (!lines[index].trim()) flushParagraph();
    else paragraph.push(lines[index]);
    index += 1;
  }
  flushParagraph();
  return blocks.join("").replace(/\uE000(\d+)\uE001/g, (mark, number) => formulas[number] ?? "");
}

// Where a cited passage stands in its file. Word files have no pages, so a heading inside the passage helps find it;
// it often starts halfway through, so it is "includes", not the section the passage belongs to.
function sourceSection(source) {
  if (source.section_title) return String(source.section_title);
  // A heading such as "6.6. Title" inside the passage; contents lines ("....... 18") are not headings.
  const heading = String(source.content || source.excerpt || "").split(/\n|\s\|\s/).map((line) => line.trim())
    .find((line) => /^\d{1,2}(\.\d{1,2})+\.\s+\p{L}.{3,90}$/u.test(line) && !/\.{4}/.test(line));
  return heading ? `includes “${heading}”` : "";
}

function sourcePlace(source) {
  return [source.page_number ? `Page ${source.page_number}` : "", sourceSection(source),
    Number.isInteger(source.chunk_index) ? `passage ${source.chunk_index}` : ""].filter(Boolean).join(" · ") || "Reference";
}

function sourceDetails(source) {
  const plain = (value) => String(value).replaceAll("_", " ");
  return [["File type", source.format], ["Document type", source.document_type && source.document_type !== "knowledge_document" && plain(source.document_type)],
    ["Year", source.fiscal_year], ["Text read by", source.text_extraction_method && plain(source.text_extraction_method)]]
    .filter(([, value]) => value);
}

// The copied answer keeps its sources: "[S1]" alone means nothing outside this page.
function answerWithSources(answer, citations) {
  const text = String(answer || "").replace(/\n*Limitations:[\s\S]*$/, "").trim();
  const sources = citations.filter((source) => source.source_type === "document")
    .map((source) => `[${source.id}] ${source.title}, ${sourcePlace(source)}`);
  return sources.length ? `${text}\n\n${VI_LETTERS.test(text) ? "Nguồn" : "Sources"}:\n${sources.join("\n")}` : text;
}

// The server and the models word some failures in English only; a Vietnamese question gets a Vietnamese reply.
const ENGLISH_FAILURES = [
  [/^Automatic planning is unavailable/, "Câu này chưa xử lý được. Bạn thử hỏi lại cụ thể hơn, hoặc chọn \"Documents only\" nếu hỏi về tài liệu."],
  [/^Request deadline exhausted before/, "Câu này mất quá nhiều thời gian nên đã dừng. Bạn thử hỏi ngắn hơn hoặc thử lại sau."],
  [/^(I[’']m )?sorry, (but )?I can(['’]t|not)\b/i, "Mình không thể giúp yêu cầu này. Bạn có thể hỏi về tài liệu hoặc số liệu của công ty."],
];
function inQuestionLanguage(answer, question) {
  // Only a bare refusal: a long or cited answer that opens with "Sorry" still says something.
  if (!VI_LETTERS.test(question || "") || String(answer || "").length > 250 || /\[\w+\]/.test(answer)) return answer;
  return ENGLISH_FAILURES.find(([pattern]) => pattern.test(answer || ""))?.[1] || answer;
}

// What the assistant still remembers of this chat. The limits are those of ConversationStore on the server.
const CHAT_MEMORY_MINUTES = 30;
function chatMemoryNote(turns, mode, now) {
  const last = turns.filter((turn) => turn.state === "complete" && turn.mode === mode).at(-1);
  if (!last) return "";
  if (now - last.startedAt - (last.elapsedMs || 0) >= CHAT_MEMORY_MINUTES * 60_000) {
    return "The assistant no longer remembers this chat (over 30 minutes idle). Ask your next question in full.";
  }
  return mode === "knowledge" ? "Follow-ups use your last 2 questions and a summary of the earlier ones" : mode === "auto" ? "Follow-ups use this chat" : "";
}

// The context ring: real token counts of the newest document answer of this chat, as the model provider reported them.
const shortTokens = (count) => count >= 1000 ? `${(count / 1000).toFixed(1).replace(/\.0$/, "")}k` : String(count);
function contextUsage(turns) {
  const usage = turns.map((turn) => turn.result?.metadata?.context_usage).filter((item) => item?.limit_tokens > 0).at(-1);
  if (!usage) return { percent: 0, html: "<strong>Context</strong><p>No token count yet. It appears after an answer from your documents.</p>" };
  const packed = turns.map((turn) => turn.result?.metadata?.context_compression).filter(Boolean).at(-1);
  const percent = Math.round(usage.input_tokens / usage.limit_tokens * 100);
  const session = Number(usage.session_tokens) || 0, cap = Number(usage.session_limit) || 0;
  return { percent, html: `<div class="context-card-head"><strong>Context</strong><span>${shortTokens(usage.input_tokens)} / ${shortTokens(usage.limit_tokens)}</span><b>${percent}%</b></div>
    <div class="context-bar"><i style="width:${Math.min(100, percent)}%"></i></div>
    <p>Tokens sent to the model for the last document answer</p>
    ${packed ? `<p>${packed.turns} older ${packed.turns === 1 ? "question" : "questions"} compressed: about ${shortTokens(packed.tokens_before)} → ${shortTokens(packed.tokens_after)} tokens</p>` : ""}
    ${session ? `<p>This chat so far: ${shortTokens(session)}${cap ? ` of ${shortTokens(cap)}` : ""} tokens</p>` : ""}` };
}

// How an answer measured up: verified (the seal), withheld by the claim check, not covered, or partial.
// Withholding is the product keeping its promise, so it reads as amber information, never as an error.
// A Vietnamese answer gets Vietnamese labels around it, so one answer does not read in two languages.
const VI_LETTERS = /[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]/i;
const OUTCOME_TEXT = {
  en: {
    verified: "Every claim checked against its cited source", claims: "claims",
    unverifiedTitle: "Answer not verified",
    unverified: "Not verified: the claim check could not run. Compare it with the sources below or confirm with the department responsible.",
    withheldTitle: "Answer withheld", withheld: (reason) => `Withheld: ${reason}`,
    gapTitle: "Not in your documents", gap: "Not covered by the documents you can access",
    partial: "Partial answer: some parts are not covered",
    blocked: "Blocked by guardrails",
    nearbyTitle: "Closest sections in your documents",
    nearbyHint: "Try naming the policy or procedure, or ask the department that owns it.",
    rephrase: "Rephrase the question",
  },
  vi: {
    verified: "Mọi ý đã được đối chiếu với nguồn trích dẫn", claims: "ý",
    unverifiedTitle: "Câu trả lời chưa được kiểm chứng",
    unverified: "Chưa kiểm chứng được do bước kiểm tra tạm thời lỗi. Hãy đối chiếu với nguồn bên dưới hoặc hỏi bộ phận phụ trách.",
    withheldTitle: "Chưa hiển thị câu trả lời", withheld: (reason) => `Chưa hiển thị: ${reason}`,
    gapTitle: "Chưa có trong tài liệu", gap: "Các tài liệu bạn xem được chưa có nội dung này",
    partial: "Trả lời một phần: có ý chưa có trong tài liệu",
    blocked: "Đã chặn bởi guardrails",
    nearbyTitle: "Các mục gần nhất trong tài liệu bạn xem được",
    nearbyHint: "Thử nêu tên quy định hoặc quy trình, hoặc hỏi bộ phận phụ trách.",
    rephrase: "Hỏi lại cách khác",
  },
};
function answerOutcome(data, citations) {
  const check = data.claim_verification;
  const vi = VI_LETTERS.test(data.answer || "");
  const text = OUTCOME_TEXT[vi ? "vi" : "en"];
  const pill = (kind, label) => `<p class="answer-status ${kind}">${escapeHtml(label)}</p>`;
  // Where the user can look next: section first, then a readable file name ("Operating Policy v1.0 VN").
  const documentLabel = (name) => String(name || "").replace(/\.[a-z0-9]+$/i, "").replace(/[_-]+/g, " ").trim();
  const listed = Array.isArray(data.nearest_documents) ? data.nearest_documents : [];
  // Bilingual corpora hold each policy twice; show the copy in the answer's language when there is one.
  const sameLanguage = listed.filter((item) => /(^|[^A-Z])VN([^A-Z]|$)/.test(item.document || "") === vi);
  const nearest = sameLanguage.length ? sameLanguage : listed;
  const nearby = nearest.length && !data.retrieved?.length ? `
    <div class="answer-nearby">
      <p class="answer-nearby-title">${text.nearbyTitle}</p>
      <ul>${nearest.map((item) => `<li><strong>${escapeHtml(item.section || documentLabel(item.document))}</strong>${item.section ? `<span>${escapeHtml(documentLabel(item.document))}</span>` : ""}</li>`).join("")}</ul>
      <p class="answer-nearby-hint">${text.nearbyHint}</p>
    </div>` : "";
  const rephrase = nearby ? `<div class="answer-next">${nearby}</div>` : "";
  if (data.guardrail) return { title: text.blocked, badge: pill("is-gap", text.blocked), next: "" };
  if (check?.status === "supported" && citations.length) {
    return { badge: `<p class="answer-verified">${SEAL_MARK}${text.verified}${check.claim_count ? ` · ${formatNumber(check.claim_count)} ${text.claims}` : ""}</p>`, next: "" };
  }
  if (check?.audit_failed && citations.length) {
    return { title: text.unverifiedTitle, badge: pill("is-withheld", text.unverified), next: "" };
  }
  if (data.citation_validation_failed || (check && check.status !== "supported")) {
    // Only admins receive withheld_draft; it is shown collapsed and marked as not checked.
    const draft = data.withheld_draft ? `<details class="answer-diagnostic"><summary>Admin: withheld draft (not shown to users)</summary><p>${escapeHtml(data.withheld_draft)}</p></details>` : "";
    return { title: text.withheldTitle, gap: true, badge: draft, next: rephrase };
  }
  if (data.insufficient_context) {
    return { title: text.gapTitle, gap: true, badge: "", next: rephrase };
  }
  if (data.status === "partial") return { gap: true, badge: pill("is-gap", text.partial), next: "" };
  return { badge: "", next: "" };
}

// Source cards show two lines of their passage until opened, so the answer outweighs its sources.
// The toggle only stays where the two-line clamp actually hides text (measured once the card is visible).
function pruneCitationToggles(root) {
  root?.querySelectorAll?.(".citation:not(.is-open) .citation-toggle").forEach((toggle) => {
    const passage = toggle.closest(".citation").querySelector(":scope > p");
    if (!passage || !passage.offsetParent) return;
    if (passage.scrollHeight <= passage.clientHeight + 1) toggle.remove();
  });
}

function setCitationOpen(card, open) {
  card.classList.toggle("is-open", open);
  const toggle = card.querySelector(".citation-toggle");
  if (!toggle) return;
  toggle.setAttribute("aria-expanded", String(open));
  toggle.textContent = open ? "Show less" : "Show full passage";
}

// A broken knowledge base is said plainly in the conversation, with Retry, not only in the sidebar footer.
async function loadCorpusStats() {
  try {
    renderCorpus(await api("/api/dashboard"));
    $("#service-notice").hidden = true;
  } catch (error) {
    $("#connection-status").textContent = "Search unavailable";
    $("#connection-status").title = error.message;
    $("#service-notice").hidden = false;
  }
}
$("#service-retry").addEventListener("click", async (event) => {
  event.currentTarget.disabled = true;
  await loadCorpusStats();
  event.currentTarget.disabled = false;
});

function renderAnswer(data, panel = $("#answer-panel"), shouldScroll = true) {
  panel.hidden = false;
  const citations = Array.isArray(data.citations) ? data.citations : [];
  const usedEvidenceFallback = Boolean(data.answer_fallback_reason || data.fallback);
  const outcome = answerOutcome(data, citations);
  const responseTitle = data.failure_code === "sql_timeout" ? "The data query took too long"
    : outcome.title
    || ({partial: "Partial answer", clarification_required: "Clarification needed", failed: "Could not complete", empty: "No matching data"})[data.status]
    || (data.ok === false ? "Answer unavailable" : usedEvidenceFallback ? "Evidence only" : "Answer");
  const domainLabels = {
    inventory_allocation: "Inventory allocation",
    promotion_planning: "Promotion planning",
    nationwide_logistics: "Nationwide logistics",
  };
  const domainNote = domainLabels[data.business_decision_domain]
    ? `<p class="analysis-caveat answer-provenance-note" role="status"><strong>Decision domain:</strong> ${escapeHtml(domainLabels[data.business_decision_domain])}${data.business_domain_auto_detected ? " · detected from your question" : " · selected"}</p>`
    : data.needs_domain_clarification
      ? '<p class="analysis-caveat answer-provenance-note" role="status"><strong>No analysis was run.</strong> Choose one decision domain or clarify the question.</p>'
      : "";
  const answerFallbackNotes = {
    provider_rate_limited: "The answer model was rate-limited. This response uses a conservative, built-in evidence fallback; it is not a model-synthesized recommendation.",
    provider_unavailable: "The answer model was unavailable. This response uses a conservative, built-in evidence fallback; it is not a model-synthesized recommendation.",
    evidence_validation_failed: "The model draft did not pass grounding checks. This response uses a conservative, built-in evidence fallback instead.",
    unsupported_measure: "The Commerce data cannot establish campaign ROI or incremental profit without campaign costs and a valid counterfactual; this response summarizes the available evidence without estimating either measure.",
  };
  const fallbackNote = data.decision_suggestions_fallback && ["provider_rate_limited", "provider_unavailable"].includes(data.answer_fallback_reason)
    ? `The model provider was ${data.answer_fallback_reason === "provider_rate_limited" ? "rate-limited" : "unavailable"}. One conservative next step is shown; the requested multi-action recommendation could not be generated.`
    : data.decision_suggestions_fallback && data.answer_fallback_reason === "evidence_validation_failed"
      ? "The model draft failed grounding checks. One conservative next step is shown; the requested multi-action recommendation could not be validated."
    : data.agent === "knowledge" && ["provider_rate_limited", "provider_unavailable"].includes(data.answer_fallback_reason)
    ? "The model provider was unavailable. Retrieved passages are shown verbatim; no synthesized answer was generated."
    : data.agent === "knowledge" && data.answer_fallback_reason === "evidence_validation_failed"
      ? "The model draft lacked valid source citations and was rejected. Retrieved passages are shown verbatim."
      : answerFallbackNotes[data.answer_fallback_reason];
  const decisionModeNote = answerFallbackNotes[data.answer_fallback_reason]
    ? `<p class="analysis-caveat answer-provenance-note" role="note"><strong>${data.agent === "knowledge" ? "Source-only fallback." : "Decision-support fallback."}</strong> ${fallbackNote}</p>`
    : "";
  const referenceRetrievalNote = data.decision_reference_retrieval_limited
    ? '<p class="analysis-caveat answer-provenance-note" role="note"><strong>Document retrieval was temporarily rate-limited.</strong> This recommendation uses SQL and schema evidence only; no operating document could be checked for this answer.</p>'
    : "";
  const questionSqlFallbackNotes = {
    provider_rate_limited: "The model provider was rate-limited while generating question-specific SQL.",
    provider_unavailable: "The model provider was unavailable while generating question-specific SQL.",
    query_rejected: "Generated SQL did not pass the safety checks.",
    no_question_rows: "The question-specific query returned no rows.",
    requested_dimension_unavailable: "The requested reporting dimension is not in this domain's approved schema.",
  };
  const questionSqlFallbackNote = questionSqlFallbackNotes[data.question_sql_fallback]
    ? `<p class="analysis-caveat answer-provenance-note" role="note"><strong>Using bounded Commerce aggregates.</strong> ${questionSqlFallbackNotes[data.question_sql_fallback]} This answer may not reflect the exact filters or grouping in your question.</p>`
    : "";
  const usage = data.token_usage;
  const usageStages = usage ? [
    ["SQL generation", usage.sql_generation],
    ["Answer generation", usage.answer_generation],
  ].filter(([, value]) => value && Number.isInteger(value.total_tokens)) : [];
  const tokenUsage = usageStages.length
    ? `<details class="token-usage"><summary>Generation tokens · ${Number(usage.total?.total_tokens || 0).toLocaleString()} total</summary><ul>${usageStages.map(([label, value]) => `<li>${escapeHtml(label)}: ${Number(value.input_tokens || 0).toLocaleString()} in · ${Number(value.output_tokens || 0).toLocaleString()} out · ${Number(value.total_tokens).toLocaleString()} total</li>`).join("")}</ul><small>SQL and answer model calls only; embeddings and routing are not included.</small></details>`
    : "";
  // Auto-mode answers already end with "Limitations: ..." (core/agents/response.py); only show what the text lacks.
  const extraLimitations = Array.isArray(data.limitations)
    ? data.limitations.filter((item) => !String(data.answer || "").includes(item)) : [];
  const limitations = "";  // limitations are hidden in the chat view (kept in the response data)
  const fallbackNotice = usedEvidenceFallback && !data.limitations?.length
    ? '<p class="analysis-caveat answer-provenance-note" role="note"><strong>Evidence fallback.</strong> This is not successful model synthesis.</p>'
    : "";
  const sqlScope = data.context_used
    ? (() => {
      const scope = data.semantic_interpretation || {};
      const time = scope.time || {};
      const snapshot = time.start || (data.snapshot_dates || []).join(", ") || time.mode || "not reported";
      const filters = (scope.filters || []).map((item) => `${item.field} ${item.operator} ${Array.isArray(item.value) ? item.value.join(", ") : item.value}`);
      const snapshotLabel = data.historical_inventory ? "Historical snapshot" : "Snapshot";
      return `<p class="analysis-caveat answer-provenance-note" role="status"><strong>Continuing the previous SQL scope.</strong> ${snapshotLabel}: ${escapeHtml(snapshot)}${filters.length ? ` · Filters: ${filters.map(escapeHtml).join("; ")}` : ""}</p>`;
    })()
    : "";
  const clarificationOptions = data.status === "clarification_required"
    && panel.closest("#general-chat-transcript")
    && Array.isArray(data.clarification_options)
    ? data.clarification_options.filter((option) => typeof option === "string" && option.trim())
    : [];
  const clarificationChoices = clarificationOptions.length
    ? `<div class="clarification-options" role="group" aria-label="Choose an option">${clarificationOptions.map((option, index) =>
      `<button class="clarification-option" type="button" data-clarification-choice-index="${index}">${escapeHtml(option)}</button>`
    ).join("")}</div>`
    : "";
  const routeDetails = "";  // "Run details" is hidden in the chat view
  const terms = matchTerms(data.search);
  panel.innerHTML = `
    <div class="answer-header-wrap">
      <div class="answer-heading${outcome.gap || data.status === "partial" || data.limitations?.length ? " is-partial" : ""}">
        <span class="answer-mark">${usedEvidenceFallback ? "EV" : "AI"}</span>
        <div><span class="eyebrow">${escapeHtml(({knowledge:"Knowledge agent",analytics:"Analytics agent",sql_analytics:"Analytics agent",dashboard:"Inventory agent",report:"Report agent",agentic:"Automatic router",hybrid:"Knowledge + analytics"})[data.agent] || "Agent response")}</span><h3>${escapeHtml(responseTitle)}</h3></div>
      </div>
    </div>
    ${outcome.badge}
    ${domainNote}
    ${decisionModeNote}
    ${referenceRetrievalNote}
    ${questionSqlFallbackNote}
    ${limitations}
    ${fallbackNotice}
    ${sqlScope}
    <div class="answer-text">${renderAnswerBody(String(data.answer || "").replace(/\n*Limitations:[\s\S]*$/, ""))}</div>
    ${clarificationChoices}
    ${outcome.next}
    ${renderAgentRows(data.data)}
    ${renderDashboardVisualization(data.data?.visualization)}
    ${data.citation_validation_failed ? (data.decision_validation_failure ? `<details class="answer-diagnostic"><summary>Admin diagnostic</summary><code>${escapeHtml(data.decision_validation_failure)}</code>${data.decision_validation_numeric_tokens?.length ? `<p>Unsupported numeric claims: ${data.decision_validation_numeric_tokens.map(escapeHtml).join(", ")}</p>` : ""}</details>` : "") : citations.length || data.retrieved?.length ? `
      <div class="citations">
        ${citations.length ? `<div class="citation-header-row">
          <h4>Sources (${citations.length})</h4>
          <span class="citation-count-badge">${citations.length} source${citations.length === 1 ? "" : "s"}</span>
        </div>` : ""}
        ${citations.map((source) => {
          const href = uploadedSourcePageUrl(source.document_id, source.page_number)
            || syntheticPolicySourcePageUrl(source)
            || validSourceUrl(source.source_url);
          const link = href ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">View original</a>` : "";
          const location = source.source_type === "commerce_sql" ? `SQL aggregate · ${(source.source_tables || []).join(", ")}`
              : source.source_type === "commerce_schema" ? `Schema coverage · ${(source.source_tables || []).join(", ")}`
              : sourcePlace(source);
          const details = sourceDetails(source);
          const referenceScope = source.reference_applicability
            ? `<p class="citation-scope"><strong>Source scope:</strong> ${escapeHtml(source.reference_applicability)}</p>`
            : "";
          const ocrInfo = source.ocr && typeof source.ocr === "object" ? source.ocr : null;
          const ocrMethod = String(source.text_extraction_method || "").toLocaleLowerCase();
          const ocrDerived = Boolean(ocrInfo) || /(?:^|[_+])(?:tesseract|paddleocr|ocr)(?:$|[_+])/.test(ocrMethod);
          const ocrLabel = ocrInfo?.engine ? ` · ${escapeHtml(ocrInfo.engine)}` : "";
          const ocrNote = ocrDerived
            ? `<p class="citation-ocr-note"><strong>OCR-extracted text${ocrLabel}.</strong> OCR may misread words; check the original page before treating this passage as a rule.</p>`
            : "";
          const sqlTrace = source.sql_query
            ? `<details class="citation-sql-trace"><summary>Inspect generated SQL</summary><pre>${escapeHtml(source.sql_query)}</pre></details>`
            : "";
          const observationTrace = source.source_type === "commerce_sql"
            ? renderCommerceEvidence(source.commerce_observations, source.commerce_observation_group)
            : "";
          const sourceExcerpt = source.source_type === "commerce_sql"
            && Array.isArray(source.commerce_observations) && source.commerce_observations.length
            ? ""
            : `<p>${underlineMatches(escapeHtml(source.excerpt), terms)}</p>`;
          const publisher = source.source_publisher || source.company || "";
          return `
            <article class="citation" data-cite-id="${escapeHtml(source.id)}">
              <div class="citation-title">
                <span class="citation-id">${escapeHtml(source.id)}</span>
                <strong>${escapeHtml(source.title)}</strong>
                <span>${escapeHtml(location)}</span>
                ${Number.isFinite(Number(source.score)) && source.score !== null && source.score !== "" ? `<span class="citation-meta"><span class="citation-used">✓ Đã dùng</span></span>` : ""}
              </div>
              ${referenceScope}
              ${ocrNote}
              ${sourceExcerpt}
              ${observationTrace}
              ${sqlTrace}
              ${details.length ? `<dl class="citation-details">${details.map(([name, value]) => `<div><dt>${name}</dt><dd>${escapeHtml(value)}</dd></div>`).join("")}</dl>` : ""}
              <div class="citation-foot">
                ${publisher || source.evidence_class ? `<span>${escapeHtml([publisher, source.evidence_class?.replaceAll("_", " ")].filter(Boolean).join(" · "))}</span>` : ""}
                ${sourceExcerpt ? `<button type="button" class="citation-toggle" aria-expanded="false">Show full passage</button>` : ""}
                ${link}
              </div>
            </article>`;
        }).join("")}
        ${renderRetrievedChunks(data.retrieved, citations.length > 0)}
      </div>` : ""}
    ${routeDetails}
    ${tokenUsage}
    <div class="answer-actions-bar">
      ${outcome.next ? "" : `<button type="button" class="action-btn copy-answer-btn" title="Copy response text" aria-label="Copy response">${ICONS.copy}<span class="action-label">Copy</span></button>`}
    </div>`;

  // The SQL result belongs with the sources: move it into the Sources column, under the source cards.
  const sourcesBox = panel.querySelector(".citations");
  if (sourcesBox) panel.querySelectorAll(".agent-data-result").forEach((block) => sourcesBox.appendChild(block));

  // A source card is one line until clicked.
  panel.querySelectorAll(".citation-title").forEach((title) => title.addEventListener("click", () => {
    const card = title.closest(".citation");
    setCitationOpen(card, !card.classList.contains("is-open"));
  }));

  // Inline [S1] chips scroll to and highlight their source card.
  panel.querySelectorAll(".cite-ref").forEach((ref) => ref.addEventListener("click", (event) => {
    event.preventDefault();
    const card = panel.querySelector(`.citation[data-cite-id="${CSS.escape(ref.dataset.cite)}"]`);
    if (!card || card.hidden) return;
    setCitationOpen(card, true);
    card.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });
    card.classList.remove("is-highlighted");
    void card.offsetWidth;
    card.classList.add("is-highlighted");
    setTimeout(() => card.classList.remove("is-highlighted"), 1600);
    toggleSourceLens(ref, card);
  }));
  requestAnimationFrame(() => pruneCitationToggles(panel));
  panel.querySelectorAll(".citation-toggle").forEach((toggle) => toggle.addEventListener("click", () => {
    const card = toggle.closest(".citation");
    setCitationOpen(card, !card.classList.contains("is-open"));
  }));
  const copyBtn = panel.querySelector(".copy-answer-btn");
  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(answerWithSources(data.answer, citations));
        copyBtn.innerHTML = `${ICONS.check}<span class="action-label">Copied</span>`;
        window.toast?.("Copied to clipboard");
        copyBtn.classList.add("copied");
        setTimeout(() => {
          copyBtn.innerHTML = `${ICONS.copy}<span class="action-label">Copy</span>`;
          copyBtn.classList.remove("copied");
        }, 2000);
      } catch {
        alert("Unable to copy automatically. Please select the text and press Ctrl+C.");
      }
    });
  }

  if (shouldScroll) panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderAgentRows(data) {
  const groups = Object.entries(data || {}).filter(([, value]) => value && !Array.isArray(value) && typeof value === "object");
  if (Array.isArray(data?.rows)) groups.unshift(["Kết quả", data]);
  return groups.map(([label, value]) => {
    const rows = value?.rows;
    if (!Array.isArray(rows) && !value?.attempted_sql) return "";
    const validRows = (rows || []).filter((row) => row && typeof row === "object" && !Array.isArray(row));
    const columns = validRows.length ? Object.keys(validRows[0]).slice(0, 12) : [];
    const executed = value.query_status === "executed";
    const statusLabel = executed ? "Đã chạy" : value.query_status === "error"
      ? (value.failure_code === "analytics_not_configured" ? "Thiếu cấu hình" : value.failure_code === "sql_timeout" ? "Dừng do timeout" : "Lỗi khi chạy")
      : value.query_status === "rejected" ? "Bị chặn trước khi chạy"
        : value.query_status === "clarification_required" ? "Chờ bạn làm rõ" : value.query_status === "unsupported" ? "Chưa hỗ trợ" : value.query_status;
    const queryStatus = value.query_status
      ? `<span class="query-status ${executed ? "is-executed" : "is-not-executed"}">${escapeHtml(statusLabel)}</span>`
      : "";
    const canShowRows = value.query_status == null || executed;
    const table = canShowRows && validRows.length
      ? `<div class="commerce-table-wrap"><table><thead><tr>${columns.map((key) => `<th scope="col">${escapeHtml(key.replaceAll("_", " "))}</th>`).join("")}</tr></thead><tbody>${validRows.slice(0, 50).map((row) => `<tr>${columns.map((key) => `<td>${escapeHtml(row[key] ?? "—")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
      : executed && Array.isArray(rows) ? '<p class="no-citations">Truy vấn đã chạy nhưng không có dòng nào.</p>' : "";
    const diagnosticSql = value.attempted_sql || value.sql;
    const parameters = Array.isArray(value.parameters) && value.parameters.length
      ? `<p>Tham số: <code>${escapeHtml(JSON.stringify(value.parameters))}</code></p>`
      : "";
    const diagnostics = diagnosticSql || parameters
      ? `<details><summary>${value.query_status === "error" ? "Xem câu truy vấn bị lỗi" : value.query_status === "rejected" ? "Xem câu truy vấn bị chặn" : executed ? "Xem câu SQL đã chạy" : "Chi tiết truy vấn"}</summary>${diagnosticSql ? `<pre>${escapeHtml(diagnosticSql)}</pre>` : ""}${parameters}</details>`
      : "";
    const jev = value.jev;
    const jevNote = jev?.probabilities ? `<p class="jev-note">JEV · rõ ${Math.round((jev.probabilities.clear || 0) * 100)}% · mơ hồ ${Math.round((jev.probabilities.ambiguous || 0) * 100)}% · độ rõ tối thiểu để chạy ${Math.round((jev.threshold || 0) * 100)}%</p>` : "";
    return `<section class="agent-data-result"><h4>${escapeHtml(label.replace(/^task:/, "Task "))} ${queryStatus}</h4>${table}${jevNote}${diagnostics}</section>`;
  }).join("");
}

// Source Lens (21st.dev, ibrandify): a citation pill opens a modal source inspector placed under the pill (at most
// 400 px wide, kept inside the viewport). It shows "Source n / N", the document and its location, the passage as the
// guidance summary, the sentence it was opened from, Copy / Open source, and previous / next to browse the answer's
// sources. Escape or a click outside closes it and focus returns to the pill.
function sourceLensData(card) {
  const passage = card.querySelector(":scope > p");
  return {
    id: card.dataset.citeId,
    title: card.querySelector(".citation-title strong")?.textContent || "",
    where: card.querySelector(".citation-title > span:not(.citation-id):not(.citation-meta)")?.textContent || "",
    text: (passage?.dataset.plain ?? passage?.textContent ?? "").trim(),
    url: card.querySelector(".citation-foot a[href]")?.href || "",
  };
}
function toggleSourceLens(ref, card) {
  const panel = ref.closest(".answer-panel");
  const cards = [...(panel?.querySelectorAll(".citations .citation") || [])].filter((item) => !item.hidden);
  if (!cards.length) return;
  let index = Math.max(0, cards.indexOf(card));
  const claim = citedClaim(ref).trim();
  const dialog = document.createElement("dialog");
  dialog.className = "source-lens";
  dialog.setAttribute("aria-labelledby", "source-lens-title");
  const render = () => {
    const source = sourceLensData(cards[index]);
    let host = "";
    try { host = source.url ? new URL(source.url).hostname : ""; } catch { host = ""; }
    dialog.innerHTML = `
      <div class="source-lens-bar"><span>Source ${index + 1} / ${cards.length}</span><button type="button" class="source-lens-x" aria-label="Close source inspector">×</button></div>
      <div class="source-lens-body">
        <p class="source-lens-pub">${escapeHtml(source.where)}</p>
        <h3 id="source-lens-title">${escapeHtml(source.title || "Source unavailable")}</h3>
        <p class="source-lens-host">${escapeHtml(host || "Internal document")}</p>
        <div class="source-lens-summary"><p class="source-lens-label">Passage · ${escapeHtml(source.id)}</p><p>${escapeHtml(source.text)}</p></div>
        ${claim ? `<div class="source-lens-from"><p class="source-lens-label">Opened from</p><p>${escapeHtml(claim.length > 160 ? `${claim.slice(0, 157)}…` : claim)}</p>${index !== cards.indexOf(card) ? `<p class="source-lens-note">This source supports another part of the answer.</p>` : ""}</div>` : ""}
        <div class="source-lens-actions">
          <button type="button" class="source-lens-copy" ${source.url ? "" : "disabled"}>Copy link</button>
          ${source.url ? `<a class="source-lens-open" href="${escapeHtml(source.url)}" target="_blank" rel="noopener noreferrer">Open source ↗</a>` : ""}
        </div>
        <p class="source-lens-status" role="status"></p>
      </div>
      <div class="source-lens-foot"><span>Browse sources</span><span><button type="button" class="source-lens-prev" aria-label="Previous source" ${cards.length < 2 ? "disabled" : ""}>‹</button><button type="button" class="source-lens-next" aria-label="Next source" ${cards.length < 2 ? "disabled" : ""}>›</button></span></div>`;
    dialog.querySelector(".source-lens-x").addEventListener("click", () => dialog.close());
    dialog.querySelector(".source-lens-prev").addEventListener("click", () => { index = (index - 1 + cards.length) % cards.length; render(); });
    dialog.querySelector(".source-lens-next").addEventListener("click", () => { index = (index + 1) % cards.length; render(); });
    dialog.querySelector(".source-lens-copy").addEventListener("click", async () => {
      const status = dialog.querySelector(".source-lens-status");
      try { await navigator.clipboard.writeText(source.url); status.textContent = "Link copied"; }
      catch { status.textContent = "Copy unavailable. Open the source to copy its link."; }
    });
  };
  const place = () => {
    const rect = ref.getBoundingClientRect();
    const width = Math.min(400, document.documentElement.clientWidth - 32);
    const height = Math.min(dialog.getBoundingClientRect().height || 420, window.innerHeight - 32);
    dialog.style.width = `${width}px`;
    dialog.style.left = `${Math.max(16, Math.min(rect.left, document.documentElement.clientWidth - width - 16))}px`;
    dialog.style.top = `${Math.max(16, Math.min(rect.bottom + 12, window.innerHeight - height - 16))}px`;
  };
  render();
  document.body.append(dialog);
  dialog.addEventListener("click", (event) => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) dialog.close();
  });
  dialog.addEventListener("close", () => { window.removeEventListener("resize", place); dialog.remove(); ref.focus(); });
  window.addEventListener("resize", place);
  place();
  dialog.showModal();
  place();
}

// Retrieved Chunks marks the words a passage matched: they step up to ink over a soft underline. Terms come from the
// search queries the API reports (metadata.search.lexical_queries); a term matches at a word start, to the word's end.
const MATCH_STOPWORDS = new Set("của và các những được cho với không thì là có khi trong này một người the and for with what how are does from that this".split(" "));
function matchTerms(search) {
  const text = Object.values(search?.lexical_queries || {}).filter((value) => typeof value === "string").join(" ");
  return [...new Set(text.toLocaleLowerCase().split(/[^\p{L}\p{N}]+/u).filter((word) => word.length >= 3 && !MATCH_STOPWORDS.has(word)))];
}
function underlineMatches(escaped, terms) {
  if (!terms.length) return escaped;
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}&])(${terms.map((term) => term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})[\\p{L}\\p{N}]*`, "giu");
  return escaped.replace(pattern, (word) => `<mark class="chunk-match">${word}</mark>`);
}

// With a reranker, retrieval scores are its raw logits (any real number, often negative); the logistic function turns
// them into the 0-1 relevance the bars show. Without one they are cosine similarities, already 0-1.
function relevanceScore(raw, reranked) {
  const value = Number(raw);
  if (raw === null || raw === undefined || raw === "" || !Number.isFinite(value)) return null;
  return reranked ? 1 / (1 + Math.exp(-value)) : Math.max(0, Math.min(1, value));
}

// Every passage the answer model saw (metadata.retrieved), after the 21st.dev Retrieved Chunks list: rank, document,
// page and used mark.
function renderRetrievedChunks(rows, hasSources) {
  // The cited passages are already the source cards above; list only the other passages the model saw (all of
  // them when the answer cites none), keeping their overall rank. A row opens to show its text.
  if (!Array.isArray(rows)) return "";
  const listed = rows.map((row, index) => ({ row, rank: index + 1 })).filter(({ row }) => !(hasSources && row.used));
  if (!listed.length) return "";
  const items = listed.map(({ row, rank }) => {
    const page = row.page_number ? `trang ${escapeHtml(row.page_number)}` : Number.isInteger(row.chunk_index) ? `đoạn ${row.chunk_index}` : "";
    const head = `<span class="retrieved-rank">${rank}</span>
      <span class="retrieved-doc"><strong>${escapeHtml(row.document || "")}</strong>${page ? ` <span>${page}</span>` : ""}</span>`;
    return `<li data-rank="${rank}">${row.content
      ? `<details><summary class="retrieved-row">${head}</summary><p class="retrieved-text">${escapeHtml(row.content)}</p></details>`
      : `<div class="retrieved-row">${head}</div>`}</li>`;
  }).join("");
  return `<div class="retrieved-chunks">
    <div class="retrieved-head"><h5>${hasSources ? "Đoạn khác đã tìm, không dùng" : "Đoạn đã tìm"} (${listed.length})</h5>
    </div>
    <ol>${items}</ol>
  </div>`;
}

function renderAgentResult(result, panel = $("#answer-panel"), shouldScroll = true) {
  if (result.agent === 'report' && ['sales_performance','inventory_operations'].includes(result.data?.report?.report_type)) {
    const report = document.createElement('article');
    report.className = 'sales-report-view';
    SalesPerformanceReport.render(report, result.data.report, {monthly_decisions:result.data.monthly_decisions, insights:result.data.insights, inventory_context:result.data.inventory_context});
    panel.replaceChildren(report);
    panel.hidden = false;
    if (shouldScroll) panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
    return;
  }
  const reranked = Boolean(result.metadata?.search?.reranker_model);
  const citations = (result.evidence || []).map((item) => {
    const metadata = item.metadata || {};
    return { ...metadata, id: item.citation_id, title: item.source, source_type: item.source_type,
      excerpt: item.content || "", content: item.content, score: relevanceScore(metadata.similarity_score, reranked) };
  });
  const retrieved = Array.isArray(result.metadata?.retrieved)
    ? result.metadata.retrieved.map((row) => ({ ...row, score: relevanceScore(row.score, reranked) })) : result.metadata?.retrieved;
  renderAnswer({ ...result, ...result.metadata, retrieved, metadata: result.metadata, citations }, panel, shouldScroll);
}

// "9.4 s" reads the same in every locale; "9.420 ms" looks like 9 ms where "." groups thousands.
const formatSeconds = (ms) => `${(Number(ms) / 1000).toFixed(1)} s`;

function selectMonitorTab(name, focus = false) {
  document.querySelectorAll("[data-monitor-tab]").forEach((tab) => {
    const selected = tab.dataset.monitorTab === name;
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    if (selected && focus) tab.focus();
  });
  document.querySelectorAll("[data-monitor-panel]").forEach((panel) => { panel.hidden = panel.dataset.monitorPanel !== name; });
}
document.querySelector('[aria-label="Monitoring sections"]')?.addEventListener("click", (event) => {
  const tab = event.target.closest("[data-monitor-tab]");
  if (tab) selectMonitorTab(tab.dataset.monitorTab);
});
document.querySelector('[aria-label="Monitoring sections"]')?.addEventListener("keydown", (event) => {
  if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
  const tabs = [...document.querySelectorAll("[data-monitor-tab]:not([hidden])")];
  const index = tabs.findIndex((tab) => tab.getAttribute("aria-selected") === "true");
  const next = tabs[(index + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
  selectMonitorTab(next.dataset.monitorTab, true);
});

function renderAgentMonitoring(data) {
  const summary = data.summary || {};
  const cards = [
    ["Runs, last 24 h", summary.total_runs ?? 0],
    ["Success rate", summary.success_rate == null ? "—" : `${summary.success_rate}%`],
    ["Average latency", summary.average_elapsed_ms == null ? "—" : formatSeconds(summary.average_elapsed_ms)],
    // P95 latency card is hidden
    ["Runs, last hour", summary.last_hour_runs ?? 0],
  ];
  $("#monitoring-summary").innerHTML = cards.map(([label, value]) => `<article class="monitoring-stat"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></article>`).join("");
  $("#monitoring-summary").querySelectorAll("strong").forEach(countUp);
  const agents = data.by_agent || [];
  const maxRuns = Math.max(1, ...agents.map((agent) => Number(agent.total_runs) || 0));
  $("#monitoring-agents").innerHTML = agents.length ? agents.map((agent) => `
    <div class="monitoring-agent"><div><strong>${escapeHtml(displayName(AGENT_NAMES, agent.agent_name))}</strong><span>${formatNumber(agent.completed_runs)} of ${formatNumber(agent.total_runs)} completed, ${agent.average_elapsed_ms == null ? "no timing" : `${formatSeconds(agent.average_elapsed_ms)} average`}</span></div><i role="img" aria-label="${formatNumber(agent.completed_runs)} completed and ${formatNumber(Math.max(0, agent.total_runs - agent.completed_runs))} failed or unfinished, out of ${formatNumber(agent.total_runs)} runs"><span class="bar-fill" style="width:${Math.max(3, Number(agent.total_runs) / maxRuns * 100)}%"><b class="is-done" style="width:${agent.total_runs ? Number(agent.completed_runs) / Number(agent.total_runs) * 100 : 0}%"></b><b class="is-other"></b></span></i></div>
  `).join("") : '<p class="analysis-empty">No agent runs have been recorded in the last 24 hours.</p>';
  const runs = data.recent_runs || [];
  $("#monitor-count-runs").textContent = runs.length ? formatNumber(runs.length) : "";
  $("#monitoring-runs").innerHTML = runs.length ? `<div class="monitoring-table-wrap"><table class="monitoring-table"><thead><tr><th>Time</th><th>Role</th><th>Agent</th><th>Result</th><th>Latency</th></tr></thead><tbody>${runs.map((run) => `<tr><td>${escapeHtml(formatDateTime(run.created_at))}</td><td>${escapeHtml(displayName(ROLE_NAMES, run.actor_role))}</td><td>${escapeHtml(displayName(AGENT_NAMES, run.agent_name))}</td><td><span class="run-status ${escapeHtml(run.status)}">${escapeHtml(run.status.replaceAll("_", " "))}</span>${run.error_type ? `<small>${escapeHtml(run.error_type)}</small>` : ""}</td><td>${formatSeconds(run.elapsed_ms)}</td></tr>`).join("")}</tbody></table></div>` : '<p class="analysis-empty">No requests recorded yet.</p>';
}

const RETRIEVAL_MODEL_NAMES = {
  "zalo-legal-e5small/s42": "e5-small distilled",
  "intfloat/multilingual-e5-small": "e5-small gốc",
  "AITeamVN/Vietnamese_Embedding": "AITeam Vietnamese",
  "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1": "mMiniLM gốc",
  "zalo-legal-mminilm/s42": "mMiniLM distilled",
  "lenhanm1/zalo-legal-mminilm-distill": "mMiniLM distilled",
  "AITeamVN/Vietnamese_Reranker": "AITeam reranker",
};

function retrievalReply(llm) {
  if (!llm) return '<p class="retrieval-reply-note">No reply yet, or this search only gathered sources for a report.</p>';
  const note = llm.error ? `No answer was shown: the request stopped with ${llm.error}.`
    : !llm.reply ? "The model was not asked. The user saw the text below."
    : llm.shown === undefined ? "Checking the reply…"
    : llm.shown === llm.reply ? "Shown to the user as is."
    : "The user saw a different text, below the model's reply.";
  return `<div class="retrieval-reply">
    <header><span>LLM reply</span><strong>${escapeHtml(llm.model || (llm.error ? "Failed" : "Not used"))}</strong><em>${llm.elapsed_ms == null ? "—" : `${formatNumber(llm.elapsed_ms)} ms`}</em></header>
    ${llm.reply ? `<p>${escapeHtml(llm.reply)}</p>` : ""}
    <small>${escapeHtml(note)}</small>
    ${llm.shown && llm.shown !== llm.reply ? `<p>${escapeHtml(llm.shown)}</p>` : ""}
  </div>`;
}

function renderRetrievalLog(data) {
  const entries = data.entries || [];
  const open = new Set(Array.from(document.querySelectorAll(".retrieval-entry[open]"), (item) => item.dataset.at));
  $("#monitor-count-retrieval").textContent = formatNumber(entries.length);
  const model = (label, name, ms) => `<div><span>${label}</span><strong>${escapeHtml(name ? RETRIEVAL_MODEL_NAMES[name.replace(/^\/models\//, "")] || name.replace(/^\/models\//, "") : "Not used")}</strong><em>${ms == null ? "—" : `${formatNumber(ms)} ms`}</em></div>`;
  $("#monitoring-retrieval").innerHTML = entries.map((entry) => `<details class="retrieval-entry" data-at="${escapeHtml(entry.at)}"${open.has(entry.at) ? " open" : ""}>
    <summary><strong>${escapeHtml(entry.query)}</strong>
      <small>${escapeHtml(new Date(entry.at).toLocaleTimeString())} · ${escapeHtml(entry.roles.map((role) => displayName(ROLE_NAMES, role)).join(", "))} · ${formatNumber(entry.latency_ms)} ms total · ${entry.results.length} chunk${entry.results.length === 1 ? "" : "s"}${entry.candidates ? ` from ${formatNumber(entry.candidates)} candidates` : ""}</small></summary>
    ${entry.typed ? `<p class="retrieval-reply-note">Rewritten. The user typed: ${escapeHtml(entry.typed)}</p>` : ""}
    <div class="retrieval-models">${model("Embedding", entry.embedding_model, entry.embedding_ms)}${model("Reranker", entry.reranker_model, entry.reranker_ms)}</div>
    <div class="retrieval-chunks">${entry.results.map((result, index) => `<details>
      <summary><b>${index + 1}</b><strong>${escapeHtml(result.source)}</strong>
        <small>${result.page ? `page ${formatNumber(result.page)} · ` : ""}passage ${formatNumber(result.chunk_index + 1)}</small>
        <code title="Reranker score (raw logit): higher is more relevant">${Number(result.score).toFixed(2)}</code></summary>
      <p>${escapeHtml(result.preview)}</p></details>`).join("") || "<p>No chunks were returned.</p>"}</div>
    ${retrievalReply(entry.llm)}
  </details>`).join("") || '<p class="analysis-empty">No searches yet.</p>';
}

let searchSettingDefaults = {};
let savedSearchSettings = {};
const settingForms = ["#search-settings", "#index-settings"].map((selector) => $(selector));
const settingInput = (name) => $(`#ss-${name}`);
const settingValue = (input) => (input.type === "checkbox" ? input.checked : Number(input.value));
const hybridShares = (bm25) => `BM25 ${bm25}% / Embedding ${100 - bm25}%`;

function showSearchSettings(values) {
  Object.entries(values).forEach(([name, value]) => {
    const input = settingInput(name);
    input[input.type === "checkbox" ? "checked" : "value"] = value;
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

function fillSlider(input) {
  const share = (value) => (value - input.min) / (input.max - input.min);
  const mark = share(input.dataset.default ?? searchSettingDefaults[input.name] ?? input.max);  // a dot shows where the default is
  input.style.setProperty("--fill", share(input.value));
  input.style.setProperty("--mark", mark);
  input.style.setProperty("--mark-color", mark <= share(input.value) ? "#fff8" : "#8888");
  input.classList.toggle("is-max", input.value === input.max && input.dataset.default !== input.max);
}

settingForms.forEach((form) => form.addEventListener("input", (event) => {
  if (event.target.name === "hybrid") {
    $("#hybrid-state").textContent = event.target.checked ? "On" : "Off";
    settingInput("bm25_share").disabled = !event.target.checked;
    settingInput("bm25_share").closest(".ss-card").classList.toggle("is-unused", !event.target.checked);
  }
  if (event.target.type !== "range") return;
  fillSlider(event.target);
  const off = event.target.name === "rerank_top" && event.target.value === "0";
  event.target.closest(".ss-card").querySelector("output").textContent = off ? "Off" : event.target.value;
  if (event.target.name === "bm25_share") {
    $('output[for="ss-bm25_share"]').textContent += "%";
    $("#hybrid-shares").textContent = hybridShares(event.target.value);
  }
  if (form.id === "index-settings") showChunking();
  // Only the settings the current mode uses stay lit.
  const reranking = $("#search-settings").elements.rerank_top.value !== "0";
  ["embedding_top", "direct_top"].forEach((name) => {
    const card = $(`#ss-${name}`).closest(".ss-card");
    card.classList.toggle("is-unused", (name === "embedding_top") !== reranking);
  });
}));

async function refreshSearchSettings() {
  if (currentUser?.role !== "admin") return;
  try {
    const data = await api("/api/admin/search-settings");
    searchSettingDefaults = data.defaults;
    Object.entries(data.limits).forEach(([name, [low, high]]) => {
      const input = settingInput(name);
      input.min = low;
      input.max = high;
      const card = input.closest(".ss-card");
      card.querySelector("[data-min]").textContent = low;
      card.querySelector("[data-max]").textContent = high;
      card.querySelector("[data-default]").textContent = data.defaults[name];
    });
    savedSearchSettings = data.values;
    showSearchSettings(data.values);
    showPipeline();
    settingForms.forEach((form) => { $(`#${form.id}-status`).textContent = ""; });
  } catch (error) {
    settingForms.forEach((form) => { $(`#${form.id}-status`).textContent = error.message; });
  }
}

settingForms.forEach((form) => {
  const names = () => Object.keys(searchSettingDefaults).filter((name) => form.elements[name]);
  const status = $(`#${form.id}-status`);
  $(`#${form.id}-reset`).addEventListener("click", () => showSearchSettings(Object.fromEntries(names().map((name) => [name, searchSettingDefaults[name]]))));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    // The server saves all values at once; the other form's unsaved edits stay out.
    const values = { ...savedSearchSettings, ...Object.fromEntries(names().map((name) => [name, settingValue(form.elements[name])])) };
    if (form.id === "index-settings") return void rechunk(values);
    try {
      await api("/api/admin/search-settings", { method: "PUT", body: JSON.stringify(values) });
      savedSearchSettings = values;
      showPipeline();
      status.textContent = "Saved for the whole system.";
    } catch (error) {
      status.textContent = error.message;
    }
  });
});

// One button puts back what the project report recommends.
const REPORT_LABELS = { chunk_size: "Chunk size", chunk_overlap: "Chunk overlap", embedding_model: "Embedding model", ocr_engine: "OCR", rewrite_question: "Rewrite the question",
  embedding_top: "Passages sent to the reranker", hybrid: "Hybrid search (BM25)", bm25_share: "BM25 share", reranker: "Reranker", rerank_top: "Passages kept", model: "Answer model" };

function reportValue(name, value) {
  if (typeof value === "boolean") return value ? "On" : "Off";
  if (name === "bm25_share") return `${value}%`;
  const option = { embedding_model: "#vector-model", reranker: "#reranker-model", ocr_engine: "#ocr-engine" }[name];
  const label = option && [...$(option).options].find((item) => item.value === value)?.textContent;
  return label || String(value).split("/").pop();
}

function showReportSettings({ settings }) {
  const differs = (item) => item.used !== item.report;
  const fixable = settings.filter((item) => differs(item) && !item.slow).length;
  $("#report-rows").innerHTML = settings.map((item) => `<tr class="${differs(item) ? "is-different" : ""}"><th scope="row">${escapeHtml(REPORT_LABELS[item.name])}</th><td>${escapeHtml(reportValue(item.name, item.used))}</td><td>${escapeHtml(reportValue(item.name, item.report))}</td></tr>`).join("");
  $("#report-slow").hidden = !settings.some((item) => differs(item) && item.slow);
  $("#report-apply").disabled = !fixable;
  $("#report-status").textContent = fixable ? `${fixable} ${fixable === 1 ? "setting differs" : "settings differ"} from the report.`
    : settings.some(differs) ? "" : "✓ Same as the report.";
}

async function loadReportSettings(method = "GET") {
  $("#report-apply").disabled = true;
  $("#report-status").textContent = method === "GET" ? "Loading…" : "Saving…";
  try {
    showReportSettings(await api("/api/admin/report-settings", { method }));
  } catch (error) {
    $("#report-status").textContent = error.message;
    $("#report-apply").disabled = method === "GET";
    return;
  }
  if (method === "PUT") await Promise.all([refreshSearchSettings(), refreshReranker(), refreshRewrite(), refreshAnswerModel(), refreshOcrEngine()]);
}
$("#report-open").addEventListener("click", (event) => {
  $("#report-rows").innerHTML = "";
  openConfig(event.currentTarget, false);
  void loadReportSettings();
});
$("#report-apply").addEventListener("click", () => void loadReportSettings("PUT"));

let defaultInstruction = "";

// Each node of the pipeline shows the value in use and opens its settings in a dialog.
const configDialog = $("#config-dialog");
let guardrails = null; // { enabled, model, backup_model, locked }
const GUARDRAIL_NAMES = { injection: "injection or jailbreak", harmful: "harmful content", self_harm: "self-harm" };
let pipelineRewrite = false;
let pipelineRewriteModel = "";
let pipelineKeys = "";
let vectorData = null;
let vectorOffset = 0;
let vectorTimer = 0;
let vectorChanged = false; // a run has finished since this page was opened

function showPipeline() {
  const { chunk_size, chunk_overlap, embedding_top, rerank_top, direct_top, hybrid } = savedSearchSettings;
  const jobShare = () => `${Math.floor(100 * job.done / (job.total || 1))}%`;
  const reranking = rerank_top !== 0;
  const { job, total, model, models } = vectorData || {};
  const modelName = models?.find((item) => item.id === model)?.label.replace(" Vietnamese", "") || "";
  const twoLines = (name) => name.replace(/ (?=\S+$)/, "\n"); // the last word goes under the name
  const instruction = $("#answer-instruction-text").defaultValue;
  const ready = knowledgeDocuments.filter(knowledgeDocumentIsRetrievable).length;
  const removed = knowledgeDocuments.filter((doc) => !doc.knowledge_base_active).length;
  const notReady = knowledgeDocuments.length - ready - removed;
  const values = {
    docs: `${formatNumber(ready)} ${ready === 1 ? "file" : "files"} ready${notReady ? `\n${formatNumber(notReady)} not ready` : removed ? `\n${formatNumber(removed)} off` : ""}`,
    ask: "from the chat",
    check: "required\n[S1] sources",
    done: "with sources",
    ocr: $("#ocr-engine").selectedOptions[0]?.textContent,
    chunk: job?.running && job.chunks ? `Re-chunking ${jobShare()}` : chunk_size && `${chunk_size} / ${chunk_overlap}\ntokens`,
    embed: job?.running && !job.chunks ? `Re-embedding\n${jobShare()}` : modelName && (vectorChanged && !job.chunks ? `✓ Re-embedded\n${modelName}` : twoLines(modelName)),
    store: vectorData && `${vectorChanged && job.chunks ? "✓ " : ""}${formatNumber(total)} chunks\nvectors + text`,
    keys: pipelineKeys,
    guard: guardrails && `${guardrails.enabled ? "On" : "Off"}\n${guardrails.model ? "rules + model" : "fixed rules"}`,
    rewrite: `${pipelineRewrite ? "On" : "Split only"}\n${offlineOnly() ? offlineName() : pipelineRewriteModel}`.trim(),
    find: chunk_size && `top ${reranking ? embedding_top : direct_top}\n${hybrid ? "hybrid" : "embedding only"}`,
    rank: chunk_size && (reranking ? `keeps ${rerank_top}\n${$("#reranker-model").selectedOptions[0]?.textContent || ""}`.trim() : "Off"),
    rules: instruction && `~${formatNumber(estimateTokens(instruction))} tokens`,
    model: offlineOnly() ? `${offlineName()}\non this server`
      : ($("#answer-model").value || defaultAnswerModel).split("/").pop(),
  };
  Object.entries(values).forEach(([name, value]) => { if (value) $(`[data-node="${name}"] span`).textContent = value; });
  $("#search-model").hidden = !modelName;
  $("#search-model b").textContent = modelName;
  $("#search-model a").hidden = !modelName.includes("distilled");
  $('[data-node="docs"]').classList.toggle("is-warn", notReady > 0);
  $('[data-node="guard"]').classList.toggle("is-off", guardrails?.enabled === false);
  $('[data-node="rewrite"]').classList.toggle("is-off", !pipelineRewrite);
  $('[data-node="rank"]').classList.toggle("is-off", !reranking);
  $('[data-node="store"]').classList.toggle("is-done", vectorChanged && !job?.running && Boolean(job?.chunks));
  $('[data-node="embed"]').classList.toggle("is-done", vectorChanged && !job?.running && !job?.chunks);
  drawPipelineWires();
}

// Each wire: from, to.
const PIPELINE_WIRES = [["docs", "ocr"], ["ocr", "chunk"], ["chunk", "embed"], ["embed", "store"], ["store", "find"], ["ask", "guard"], ["guard", "rewrite"], ["rewrite", "find"],
  ["find", "rank"], ["rank", "model"], ["rules", "model"], ["model", "check"], ["check", "done"]];

function drawPipelineWires() {
  const frame = $("#pipeline").getBoundingClientRect();
  if (!frame.width) return showTrial();
  const box = (name) => $(`[data-node="${name}"]`).getBoundingClientRect();
  const stacked = box("ocr").bottom <= box("chunk").top;
  const x = frame.left, y = frame.top;
  const noRerank = $('[data-node="rank"]').classList.contains("is-off");
  const noSearch = Boolean(trial?.steps.model && !trial.steps.find);
  const detour = !stacked && (noSearch || noRerank);
  $("#pipeline").classList.toggle("has-detour", detour); // one wire then leads past the nodes that were left out
  const line = (from, to, unused) => {
    const a = box(from), b = box(to);
    let start, end, path, heading;
    if (b.top >= a.bottom) {
      start = [a.left + a.width / 2 - x, a.bottom - y];
      end = [b.left + b.width / 2 - x, b.top - 2 - y];
      const side = Math.sign(end[0] - start[0]);
      // Nodes that do not stand above each other are joined through the space between the panels.
      path = Math.abs(end[0] - start[0]) < 24 ? `M${start}L${end[0] = start[0]} ${end[1]}`
        : `M${start}v18q0 12 ${12 * side} 12H${end[0] - 12 * side}q${12 * side} 0 ${12 * side} 12V${end[1]}`;
      heading = 90;
    } else {
      start = [a.right - x, a.top + a.height / 2 - y];
      end = [b.left - 2 - x, start[1]];
      path = `M${start}L${end}`;
      heading = 0;
    }
    return `<g data-from="${from}" data-to="${to}" class="${unused ? "is-unused" : ""}"><path class="wire" d="${path}"/><path class="pulse" pathLength="100" d="${path}"/><path class="head" d="M-7 -4.5L0 0L-7 4.5Z" transform="translate(${end}) rotate(${heading})"/></g>`;
  };
  const skipped = noSearch ? ["find", "rank"] : noRerank ? ["rank"] : [];
  const wires = PIPELINE_WIRES.filter(([from]) => !(stacked && ["store", "rules"].includes(from)))
    .map(([from, to]) => line(from, to, skipped.includes(from) || skipped.includes(to)));
  if (!stacked && noSearch) wires.push(line("rewrite", "model"));
  else if (!stacked && noRerank) wires.push(line("find", "model"));
  const drawing = wires.join("");
  const layer = $(".pipeline-wires");
  if (layer.dataset.drawing !== drawing) { // drawing again would restart the pulses
    layer.dataset.drawing = drawing;
    layer.innerHTML = drawing;
  }
  showTrial();
}

// Two readings of the server's counters give the CPU use between them.
const SERVER_COLORS = ["#a06bf0", "#e58a1f", "#17a398", "#3d8bff", "#d9588f", "#8a94a6", "#c2a83e"];
let serverReading = null;
let serverTimer = 0;

async function refreshServer() {
  window.clearTimeout(serverTimer);
  if (currentUser?.role !== "admin" || activeTab !== "configuration") return;
  const before = serverReading;
  if (!document.hidden) {
    try {
      serverReading = await api("/api/admin/server");
      showServer(before);
    } catch (error) {
      $("#server-strip").hidden = true;
      $("#server-body").innerHTML = `<p class="try-hint">${escapeHtml(error.message)}</p>`;
    }
  }
  window.clearTimeout(serverTimer);
  serverTimer = window.setTimeout(refreshServer, before ? 5000 : 1000);
}

function showServer(before) {
  const { at, cores, memory, cpu, disk, gpu, services } = serverReading;
  const size = (bytes) => bytes === null ? "–" : bytes >= 2 ** 30 ? `${(bytes / 2 ** 30).toFixed(1)} GB` : `${Math.round(bytes / 2 ** 20)} MB`;
  const share = (part, whole) => Math.max(0, Math.min(100, Math.round(100 * part / whole)));
  const age = (seconds) => seconds === null ? "–" : seconds < 3600 ? `${Math.floor(seconds / 60)} min` : seconds < 172800 ? `${Math.floor(seconds / 3600)} h` : `${Math.floor(seconds / 86400)} days`;
  const busy = before && cpu.total > before.cpu.total ? share(1 - (cpu.idle - before.cpu.idle) / (cpu.total - before.cpu.total), 1) : null;
  const meters = [["RAM", share(memory.used, memory.total), `${size(memory.used)} of ${size(memory.total)}`],
    ["CPU", busy, `${cores} cores`], ["Disk", share(disk.used, disk.total), `${size(disk.used)} of ${size(disk.total)}`],
    gpu ? ["GPU", gpu.percent, `${gpu.name}${gpu.total ? ` · ${size(gpu.used)} of ${size(gpu.total)}` : " · use not readable"}`, "–"] : ["GPU", null, "This server runs on its CPU", "none"]];
  const running = services.filter((service) => service.running).length;
  const strip = $("#server-strip");
  strip.hidden = false;
  strip.classList.toggle("is-failed", running < services.length);
  strip.querySelector("b").textContent = `${running} of ${services.length} services running`;
  $("#server-meters").innerHTML = meters.map(([name, value, , empty]) => value === null && empty ? `<span>${name} <b>${empty}</b></span>` : `<span>${name} <b>${value === null ? "…" : `${value}%`}</b><em class="${value >= 90 ? "is-high" : ""}"><i style="width:${value || 0}%"></i></em></span>`).join("");
  if ($("#server-status").hidden) return;
  const ring = ([name, value, note, empty = "…"]) => `<div class="server-ring"><svg viewBox="0 0 100 100" role="img" aria-label="${name} ${value === null ? empty : `${value}%`}"><circle cx="50" cy="50" r="42"/><circle class="is-value${value >= 90 ? " is-high" : ""}" cx="50" cy="50" r="42" pathLength="100" stroke-dasharray="${value || 0} 100" transform="rotate(-90 50 50)"/><text x="50" y="57" text-anchor="middle">${value === null ? empty : `${value}%`}</text></svg><b>${name}</b><small>${escapeHtml(note)}</small></div>`;
  const known = services.reduce((sum, service) => sum + (service.memory || 0), 0);
  const rows = services.map((service, index) => {
    const earlier = before?.services.find((item) => item.name === service.name);
    // A restarted service counts from zero again, so its first reading has no rate.
    const used = earlier && service.cpu_usec !== null && earlier.cpu_usec !== null && service.cpu_usec >= earlier.cpu_usec && at > before.at
      ? share((service.cpu_usec - earlier.cpu_usec) / 1e6, (at - before.at) * cores) : null;
    return `<li><i style="background:${SERVER_COLORS[index % SERVER_COLORS.length]}"></i><div><b>${escapeHtml(service.name)}</b><small>${escapeHtml(service.role)}</small></div>
      <span class="${service.running ? "is-up" : "is-down"}">${service.running ? "running" : "not answering"}</span><span>${size(service.memory)}</span><span>CPU ${used === null ? "–" : `${used}%`}</span><span>up ${age(service.uptime)}</span></li>`;
  }).join("");
  $("#server-body").innerHTML = `<div class="server-rings">${meters.map(ring).join("")}</div>
    <h4>Where the RAM goes</h4>
    <div class="server-memory" aria-hidden="true">${services.map((service, index) => `<i style="flex-grow:${service.memory || 0};background:${SERVER_COLORS[index % SERVER_COLORS.length]}"></i>`).join("")}<i class="is-other" style="flex-grow:${Math.max(0, memory.used - known)}"></i><i class="is-free" style="flex-grow:${memory.total - memory.used}"></i></div>
    <p class="try-hint">Grey is the system itself, the empty part is free. CPU is a share of the whole server.</p>
    <ul class="server-services">${rows}</ul>`;
}

$("#server-strip").addEventListener("click", (event) => {
  openConfig(event.currentTarget, false);
  void refreshServer();
});

// A trial question goes through the same chat route as everyone's; the nodes show each step as it happens.
const TRIAL_STAGES = { guardrail: "guard", knowledge_search_planning: "rewrite", embedding: "find", database_retrieval: "find", reranking: "rank", answer_generation: "model" };
const TRIAL_STEPS = [["guard", "Guardrails"], ["rewrite", "Rewrite + split"], ["find", "Search"], ["rank", "Rerank"], ["model", "Answer model"]];
let trial = null; // { question, steps: { node: { state, ms, since } }, result, abort }
let trialTimer = 0;

const trialSeconds = (ms) => `${(ms / 1000).toFixed(1)} s`;
const trialKept = () => trial.result.metadata.trace?.reduce((sum, search) => sum + Math.min(trial.keeps, search.passages.filter((passage) => passage.score !== null).length), 0) || 0;
const trialPassages = () => trial.result.metadata.trace?.reduce((sum, search) => sum + search.passages.length, 0) || 0;

function showTrial() {
  const running = Boolean(trial && !trial.result && !trial.failed);
  $("#pipeline").classList.toggle("is-running", running);
  document.querySelectorAll("#pipeline .pipeline-node").forEach((node) => {
    const step = trial?.steps[node.dataset.node];
    node.classList.toggle("is-now", step?.state === "now");
    node.classList.toggle("is-ran", step?.state === "ran");
    if (!step) return;
    node.classList.remove("is-off");
    const time = step.ms === undefined ? "" : trialSeconds(step.ms + (step.state === "now" ? performance.now() - step.since : 0));
    const blocked = trial.result?.metadata.guardrail;
    const done = trial.result && {
      guard: blocked ? "blocked" : "passed",
      rewrite: !trial.result.metadata.trace?.length ? "no search needed" : trial.result.metadata.trace.some((search) => search.query !== trial.question) ? "rewritten" : "kept as typed",
      find: `${formatNumber(trialPassages())} found`,
      rank: `${formatNumber(trialKept())} kept`,
      // Fewer than Rerank kept when long passages do not fit the model's context limit.
      model: `${formatNumber(trial.result.metadata.retrieved?.length || 0)} passages read`,
      check: trial.result.evidence.length ? "passed" : "no source",
      done: blocked ? "refused" : `${formatNumber(trial.result.evidence.length)} ${trial.result.evidence.length === 1 ? "source" : "sources"}`,
    }[node.dataset.node];
    node.querySelector("span").textContent = [done || (step.state === "again" && "runs again"), time].filter(Boolean).join("\n") || (step.state === "now" ? "working…" : "done");
  });
  document.querySelectorAll(".pipeline-wires g").forEach((wire) => {
    const from = trial?.steps[wire.dataset.from]?.state, to = trial?.steps[wire.dataset.to]?.state;
    const feeds = wire.dataset.from === "store";
    const used = !wire.classList.contains("is-unused");
    wire.classList.toggle("is-live", used && to === "now");
    wire.classList.toggle("is-past", used && to === "ran" && (from === "ran" || feeds));
  });
}

function trialStep(name, state) {
  const { steps } = trial;
  const now = performance.now();
  if (state === "started") {
    // Whatever comes before the step that has just begun is over.
    Object.values(steps).forEach((step) => { if (step.state === "now") step.state = "ran"; });
    // A second round (another search, or an answer that turned out to need documents) takes the ticks off the later steps.
    const order = TRIAL_STEPS.map(([step]) => step);
    order.slice(order.indexOf(name) + 1).forEach((later) => { if (steps[later]) steps[later].state = "again"; });
    if (name === "model") steps.rules ||= { state: "ran" };
    steps[name] = { state: "now", ms: steps[name]?.ms || 0, since: now };
  } else if (steps[name]?.state === "now") {
    steps[name] = { state: "ran", ms: steps[name].ms + now - steps[name].since };
  }
  drawPipelineWires();
}

function showTrialAnswer() {
  const { result, steps } = trial;
  const timed = TRIAL_STEPS.filter(([name]) => steps[name]?.ms);
  const total = timed.reduce((sum, [name]) => sum + steps[name].ms, 0);
  const sources = result.evidence.map((item) => `<li><b>${escapeHtml(item.citation_id)}</b> ${escapeHtml(item.source)}${item.metadata.page_number ? ` · page ${escapeHtml(item.metadata.page_number)}` : ""}</li>`).join("");
  $("#try-output").innerHTML = `<p class="try-answer">${escapeHtml(result.answer)}</p>${sources ? `<ul class="try-sources">${sources}</ul>` : ""}${timed.length ? `
    <div class="try-times" aria-hidden="true">${timed.map(([name]) => `<i data-step="${name}" style="flex-grow:${steps[name].ms / total}"></i>`).join("")}</div>
    <ul class="try-legend">${timed.map(([name, label]) => `<li data-step="${name}">${label} <b>${trialSeconds(steps[name].ms)}</b></li>`).join("")}<li>Total <b>${trialSeconds(total)}</b></li></ul>
    <p class="try-hint">Click a ticked node to see what it did.</p>` : '<p class="try-hint">A fixed reply, without a model.</p>'}`;
}

function clearTrial() {
  trial?.abort.abort();
  trial = null;
  window.clearInterval(trialTimer);
  $("#try-output").replaceChildren();
  $("#try-clear").hidden = true;
  $("#try-run").disabled = false;
  showPipeline();
}

$("#try-clear").addEventListener("click", () => { clearTrial(); $("#try-text").focus(); });
$("#try-question").addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = $("#try-text").value.trim();
  if (!question) return;
  clearTrial();
  const run = trial = { question, steps: { ask: { state: "ran" } }, abort: new AbortController() };
  $("#try-run").disabled = true;
  $("#try-clear").hidden = false;
  $("#try-output").innerHTML = '<p class="try-hint">Running…</p>';
  trialTimer = window.setInterval(showTrial, 100);
  showTrial();
  try {
    const result = await askAgentStream(JSON.stringify({
      question, agent_mode: "knowledge", retrieval_method: "dense_rerank", metadata: { trace: true },
    }), run.abort.signal, (stage, state) => { if (trial === run && TRIAL_STAGES[stage]) trialStep(TRIAL_STAGES[stage], state); });
    if (trial !== run) return;
    // The server's own timings replace what this page measured over the network.
    const times = result.metadata.latency?.stages_ms || {};
    Object.keys(run.steps).forEach((name) => { if (run.steps[name].ms !== undefined) run.steps[name] = { state: "ran", ms: 0 }; });
    Object.entries(TRIAL_STAGES).forEach(([stage, name]) => { if (times[stage] && run.steps[name]) run.steps[name].ms += times[stage]; });
    if (run.steps.model) run.steps.check = { state: "ran" }; // no timing of its own
    run.steps.done = { state: "ran" };
    run.keeps = savedSearchSettings.rerank_top; // read now: Run can be pressed before the settings have loaded
    run.result = result;
    showTrialAnswer();
  } catch (error) {
    if (trial !== run) return;
    run.failed = true;
    run.steps = {};
    $("#try-output").innerHTML = `<p class="try-hint">${escapeHtml(error.message)}</p>`;
    showPipeline();
  } finally {
    if (trial === run) {
      window.clearInterval(trialTimer);
      $("#try-run").disabled = false;
      showTrial();
    }
  }
});

// Lines from each passage's place in Search to its place after Rerank.
function rankChart(passages, kept, cited) {
  const step = 13, height = passages.length * step + 12, y = (index) => 12 + index * step;
  const after = [...passages].sort((a, b) => b.score - a.score);
  const lines = passages.map((passage, from) => {
    const to = after.indexOf(passage), keep = kept(passage);
    return { keep, svg: `<g class="${cited(passage) ? "is-cited" : keep ? "is-kept" : ""}"><path d="M52 ${y(from)}C300 ${y(from)} 300 ${y(to)} 548 ${y(to)}"/>${
      keep ? `<circle cx="52" cy="${y(from)}" r="4"/><circle cx="548" cy="${y(to)}" r="4"/><text x="40" y="${y(from) + 4}" text-anchor="end">#${from + 1}</text><text x="560" y="${y(to) + 4}">#${to + 1}</text>` : ""}</g>` };
  }).sort((a, b) => a.keep - b.keep).map((line) => line.svg).join("");
  return `<div class="rank-chart"><div><span>After Search</span><span>After Rerank</span></div><svg viewBox="0 0 600 ${height}" role="img" aria-label="How Rerank moved the passages it kept">${lines}</svg></div>`;
}

// The line of the instruction that spells out this very answer in quotes, if there is one.
function instructionRule(answer) {
  const plain = (text) => text.replace(/\[S\d+\]/gi, "").replace(/\s+/g, " ").trim().replace(/[.!\s]+$/, "").toLowerCase();
  return $("#answer-instruction-text").defaultValue.split("\n").find((line) =>
    [...line.matchAll(/["“]([^"”]{12,})["”]/g)].some((quote) => plain(quote[1]) === plain(answer)));
}

function modelDetails() {
  const { result } = trial;
  const { metadata } = result;
  const { reply, passages = [] } = metadata.model_step || {};
  const facts = [];
  if (!metadata.trace?.length) facts.push(["Answered without documents", "This message needed no search."]);
  else if (!reply) facts.push(["Stopped by the system", "No passage reached the answer model, so it was not called."]);
  else {
    const held = metadata.claim_verification && metadata.withheld_draft;
    if (held) facts.push(["Held back by the system", { uncited_answer: "The model answered without naming a source.", unknown_citation: "The model named a source it was not given." }[metadata.claim_verification.reason] || "The claim check did not accept the model's answer."], ["The model wrote", reply]);
    else if (metadata.insufficient_context) facts.push(["Refused by the model", "It said the passages do not answer this. The system shows its standard sentence."], ["The model wrote", reply]);
    else facts.push(["Written by the model", "The system did not block or replace this answer."]);
    facts.push([`Read ${passages.length} ${passages.length === 1 ? "passage" : "passages"}`, `From ${[...new Set(passages.map((passage) => passage.document))].join(", ")}`]);
    const rule = instructionRule(reply);
    if (rule) facts.push(["Matches your instruction", rule.replace(/^[-\s]+/, "")]);
    facts.push(result.evidence.length ? ["Cited", result.evidence.map((item) => item.citation_id).join(", ")]
      : ["Cited no passage", /\[S0\]/i.test(reply) ? "[S0] means it used no document." : "No source is shown with this answer."]);
  }
  const ask = reply && !result.evidence.length;
  return `<div class="try-rewrite is-single"><div><small>Answer</small><p>${escapeHtml(result.answer)}</p></div></div>
    <h4>What happened</h4><ul class="why-facts">${facts.map(([label, text]) => `<li><b>${escapeHtml(label)}</b><span>${escapeHtml(text)}</span></li>`).join("")}</ul>
    ${ask ? `<div id="why" aria-live="polite">${trial.why ? whyDetails() : `<div class="why-ask"><button id="why-ask" type="button" class="secondary-button">Ask the model why</button><small id="why-status">One more request, about ${formatNumber(Math.ceil(passages.reduce((sum, passage) => sum + passage.content.length, 1200) / 2400) * 1000)} tokens.</small></div>`}</div>` : ""}`;
}

function whyDetails() {
  const { reason, closest, store } = trial.why;
  const text = (id) => trial.result.metadata.model_step.passages.find((passage) => passage.source_id === id).content.slice(0, 300);
  return `<h4>Why, in the model's words</h4><p class="why-reason">${escapeHtml(reason)}</p>
    ${store.names.map(({ name, chunks }) => `<div class="why-count ${chunks ? "" : "is-none"}"><i>${formatNumber(chunks)}</i><div><b>“${escapeHtml(name)}” is in ${formatNumber(chunks)} of ${formatNumber(store.total)} chunks</b><small>${chunks ? "Counted in the store. If the passages above miss it, look at Search and Rerank." : "Counted in the store, not by the model. It may be misspelt or may not exist."}</small></div></div>`).join("")}
    ${closest.length ? `<ol class="try-passages">${closest.map((item) => `<li><b>${escapeHtml(item.source)}</b><div><p>${escapeHtml(text(item.source))}…</p><small>${escapeHtml(item.note)}</small></div></li>`).join("")}</ol>` : ""}
    <p class="try-hint">The model writes this after the answer, so treat it as a clue, not proof.</p>`;
}

$("#try-trace-body").addEventListener("click", async (event) => {
  if (event.target.id !== "why-ask") return;
  const run = trial;
  const { trace, model_step: { reply, passages } } = run.result.metadata;
  event.target.disabled = true;
  $("#why-status").textContent = "Asking…";
  try {
    const why = await api("/api/admin/explain-answer", { method: "POST", body: JSON.stringify({
      question: run.question, searched: trace.map((search) => search.query).slice(0, 3), reply,
      passages: passages.map(({ source_id, content }) => ({ source_id, content })),
    }) });
    run.why = why;
    if (trial === run && $("#why")) $("#why").innerHTML = whyDetails();
  } catch (error) {
    if (trial !== run || !$("#why-ask")) return;
    $("#why-ask").disabled = false;
    $("#why-status").textContent = error.message;
  }
});

function trialDetails(name) {
  const { result, question } = trial;
  const searches = result.metadata.trace || [];
  const same = (item, passage) => item.document_id === passage.document_id && Number(item.chunk_index) === passage.chunk_index;
  const cited = (passage) => result.evidence.some((item) => same(item.metadata, passage));
  const row = (rank, passage, note, extra = "") => `<li class="${cited(passage) ? "is-cited" : ""}"><b>${rank}</b><div><p>${escapeHtml(passage.text)}…</p><small>${note}${passage.page ? ` · page ${escapeHtml(passage.page)}` : ""}${cited(passage) ? " · <strong>cited in the answer</strong>" : ""}</small>${extra}</div></li>`;
  if (name === "guard") {
    const category = result.metadata.guardrail;
    return `<ul class="why-facts"><li><b>${category ? `Blocked: ${GUARDRAIL_NAMES[category]}` : "Passed"}</b><span>${category ? "The question stopped here. No document or sales data was read." : "Nothing in the question was refused, so it went on."}</span></li></ul>`;
  }
  if (name === "rewrite") {
    return `<div class="try-rewrite"><div><small>Typed</small><p>${escapeHtml(question)}</p></div><i aria-hidden="true">→</i><div><small>Searched for</small>${searches.map((search) => `<p>${escapeHtml(search.query)}</p>`).join("") || "<p>Nothing. This message needs no document, so Search and Rerank were skipped.</p>"}</div></div>`;
  }
  if (name === "model") return modelDetails();
  return searches.map((search) => {
    const title = searches.length > 1 ? `<h4>${escapeHtml(search.query)}</h4>` : "";
    if (name === "find") {
      const joined = search.bm25_share ? `<p class="try-hint">Hybrid search: ${hybridShares(search.bm25_share)}. The two lists are joined by rank, so the order does not follow the similarity.</p>` : "";
      return `${title}${joined}<p class="try-vector">The question as a vector <code>[ ${search.vector.join(", ")}, … ]</code></p><ol class="try-passages">${search.passages.map((passage, index) => row(index + 1, passage, `similarity ${passage.similarity.toFixed(3)}`, `<span class="try-bar"><i style="width:${Math.max(0, Math.min(100, passage.similarity * 100))}%"></i></span>`)).join("")}</ol>`;
    }
    const scored = search.passages.filter((passage) => passage.score !== null);
    const after = [...scored].sort((a, b) => b.score - a.score);
    const kept = after.slice(0, trial.keeps);
    const from = (passage) => search.passages.indexOf(passage) + 1;
    const moved = (passage, index) => row(index + 1, passage, `score ${passage.score.toFixed(2)} · was #${from(passage)} in Search`);
    return `${title}${rankChart(scored, (passage) => kept.includes(passage), cited)}<ol class="try-passages">${kept.map(moved).join("")}</ol>${
      after.length > kept.length ? `<details class="try-rest"><summary>${formatNumber(after.length - kept.length)} not kept</summary><ol class="try-passages">${after.slice(kept.length).map((passage, index) => moved(passage, index + kept.length)).join("")}</ol></details>` : ""}`;
  }).join("");
}
new ResizeObserver(drawPipelineWires).observe($("#pipeline"));

function hasUnsavedConfig() {
  const box = $("#answer-instruction-text");
  const rewrite = $("#rewrite-instruction");
  const guard = $("#guardrail-instruction");
  return box.value !== box.defaultValue || guard.value !== guard.defaultValue || rewrite.value !== rewrite.defaultValue || $("#groq-key-value").value !== ""
    || Object.entries(savedSearchSettings).some(([name, value]) => settingValue(settingInput(name)) !== value && !(name.startsWith("chunk_") && vectorData?.job.running));
}

function closeConfig() {
  if (hasUnsavedConfig() && !window.confirm("Close without saving your changes?")) return;
  configDialog.close();
}

$("#pipeline").addEventListener("click", (event) => {
  const node = event.target.closest("[data-panel]");
  if (node) openConfig(node, Boolean(trial?.result && trial.steps[node.dataset.node]?.ms !== undefined));
});
$("#try-settings").addEventListener("click", () => {
  openConfig($(`[data-node="${$("#try-trace").dataset.node}"]`), false);
  $("#config-close").focus();
});

function openConfig(node, showsTrial) {
  const shown = showsTrial ? "try-trace" : node.dataset.panel;
  configDialog.querySelectorAll(".search-settings").forEach((panel) => { panel.hidden = panel.id !== shown; });
  if (showsTrial) {
    const name = node.dataset.node;
    $("#try-trace").dataset.node = name;
    $("#try-trace h3").textContent = node.querySelector("b").textContent;
    $("#try-trace header p").textContent = `What this node did with your question, in ${trialSeconds(trial.steps[name].ms)}.`;
    $("#try-trace-body").innerHTML = trialDetails(name);
  }
  // Search and Rerank are saved together, so they share one form and each node shows its own part.
  $("#search-settings").dataset.show = node.dataset.node;
  $("#search-settings-title").textContent = node.dataset.node === "rank" ? "Rerank" : "Search";
  configDialog.setAttribute("aria-label", node.querySelector("b").textContent);
  const from = node.getBoundingClientRect();
  configDialog.style.setProperty("--from-x", `${from.left + from.width / 2 - window.innerWidth / 2}px`);
  configDialog.style.setProperty("--from-y", `${from.top + from.height / 2 - window.innerHeight / 2}px`);
  if (!configDialog.open) configDialog.showModal();
  configDialog.scrollTop = 0;
  if (showsTrial) return;
  if (["embed", "store", "chunk"].includes(node.dataset.node)) void refreshVectorStore();
  if (node.dataset.node === "chunk") void openChunking();
  if (node.dataset.node === "docs") void refreshKnowledgeDocuments().catch((error) => { $("#knowledge-documents-status").textContent = error.message; });
}
$("#config-close").addEventListener("click", closeConfig);
configDialog.addEventListener("cancel", (event) => { event.preventDefault(); closeConfig(); });
configDialog.addEventListener("mousedown", (event) => {
  const area = configDialog.getBoundingClientRect();
  if (event.target === configDialog && (event.clientX < area.left || event.clientX > area.right || event.clientY < area.top || event.clientY > area.bottom)) closeConfig();
});
configDialog.addEventListener("close", () => {
  // Whatever was not saved goes back to the saved values.
  showSearchSettings(savedSearchSettings);
  settingForms.forEach((form) => { $(`#${form.id}-status`).textContent = ""; });
  $("#answer-instruction-text").value = $("#answer-instruction-text").defaultValue;
  $("#rewrite-instruction").value = $("#rewrite-instruction").defaultValue;
  $("#rewrite-status").textContent = "";
  showRewriteSize();
  showInstructionSize();
  editGroqKey();
  $("#guardrail-text").value = "";
  $("#guardrail-instruction").value = $("#guardrail-instruction").defaultValue;
  showGuardrailSize();
  $("#guardrail-result").replaceChildren();
  $("#guardrail-status").textContent = "";
  showPipeline();
});

async function refreshReranker() {
  if (currentUser?.role !== "admin") return;
  try {
    const data = await api("/api/admin/reranker");
    $("#reranker-model").innerHTML = data.models.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`).join("");
    $("#reranker-model").value = data.model;
    showPipeline();
  } catch (error) {
    $("#reranker-status").textContent = error.message;
  }
}

$("#reranker-model").addEventListener("change", async (event) => {
  try {
    await api("/api/admin/reranker", { method: "PUT", body: JSON.stringify({ model: event.target.value }) });
    $("#reranker-status").textContent = "Saved. It applies within 30 seconds; the model loads in the background meanwhile.";
    showPipeline();
  } catch (error) {
    $("#reranker-status").textContent = error.message;
    void refreshReranker();
  }
});

function showGuardrailSize() {
  const box = $("#guardrail-instruction");
  $("#guardrail-size").textContent = `About ${formatNumber(estimateTokens(box.value))} tokens · ${formatNumber(box.value.length)} / ${formatNumber(box.maxLength)} characters. Sent with every question that no fixed rule has blocked.`;
}

function showGuardrails(data) {
  guardrails = data;
  const text = $("#guardrail-instruction");
  const editing = text.value !== text.defaultValue; // never overwrite text the administrator is still editing
  text.maxLength = data.max_chars;
  text.defaultValue = data.instruction;
  if (!editing) text.value = data.instruction;
  showGuardrailSize();
  $("#guardrail-enabled").checked = data.enabled;
  $("#guardrail-enabled").disabled = data.locked;
  $("#guardrail-state").textContent = data.locked ? "Off (set on the server)" : data.enabled ? "On" : "Off";
  $("#guardrail-model").textContent = data.model
    ? `Fixed rules first, then ${data.model}. ${data.backup_model ? `If it is busy, ${data.backup_model} takes over. If both fail, the question goes on.` : "It runs on this server, not at Groq. If it fails, the question goes on."}`
    : "Fixed rules only. Add a Groq key to use the moderation model as well.";
  showPipeline();
}

async function refreshGuardrails() {
  if (currentUser?.role !== "admin") return;
  try {
    showGuardrails(await api("/api/admin/guardrails"));
  } catch (error) {
    $("#guardrail-status").textContent = error.message;
  }
}

$("#guardrail-enabled").addEventListener("change", async (event) => {
  const enabled = event.target.checked;
  try {
    showGuardrails(await api("/api/admin/guardrails", { method: "PUT", body: JSON.stringify({ enabled }) }));
    $("#guardrail-status").textContent = "Saved for the whole system.";
  } catch (error) {
    await refreshGuardrails(); // the switch goes back to what is saved
    $("#guardrail-status").textContent = error.message;
  }
});

$("#guardrail-instruction").addEventListener("input", showGuardrailSize);
$("#guardrail-reset").addEventListener("click", () => {
  $("#guardrail-instruction").value = guardrails?.default_instruction || "";
  showGuardrailSize();
});
$("#guardrail-save").addEventListener("click", async () => {
  const box = $("#guardrail-instruction");
  try {
    const data = await api("/api/admin/guardrails", { method: "PUT", body: JSON.stringify({ instruction: box.value }) });
    box.value = box.defaultValue = data.instruction;
    showGuardrails(data);
    $("#guardrail-status").textContent = "Saved. It applies within 30 seconds.";
  } catch (error) {
    $("#guardrail-status").textContent = error.message;
  }
});

$("#guardrail-try").addEventListener("submit", async (event) => {
  event.preventDefault();
  const box = $("#guardrail-result");
  $("#guardrail-run").disabled = true;
  box.innerHTML = '<p class="try-hint">Checking…</p>';
  try {
    const result = await api("/api/admin/guardrails/check", { method: "POST", body: JSON.stringify({ question: $("#guardrail-text").value, instruction: $("#guardrail-instruction").value }) });
    const by = { rule: "a fixed rule", model: "the moderation model", unavailable: "" }[result.source];
    const title = result.category ? `Blocked: ${GUARDRAIL_NAMES[result.category]}` : by ? "Allowed" : "Not fully checked";
    const note = by ? `Decided by ${by}${result.elapsed_ms < 50 ? " at once" : ` in ${trialSeconds(result.elapsed_ms)}`}.` : "The moderation model did not answer. Only the fixed rules were checked, so the question would go on.";
    box.innerHTML = `<div class="guardrail-verdict ${result.category ? "is-blocked" : by ? "is-allowed" : ""}"><b>${title}</b><small>${note}</small>${result.reply ? `<p>${escapeHtml(result.reply)}</p>` : ""}</div>`;
  } catch (error) {
    box.innerHTML = `<p class="try-hint">${escapeHtml(error.message)}</p>`;
  } finally {
    $("#guardrail-run").disabled = false;
  }
});

let defaultRewrite = "";

function showRewriteSize() {
  const box = $("#rewrite-instruction");
  $("#rewrite-size").textContent = `About ${formatNumber(estimateTokens(box.value))} tokens · ${formatNumber(box.value.length)} / ${formatNumber(box.maxLength)} characters. Sent with every question while the switch is on.`;
}

function showRewrite(data) {
  const box = $("#rewrite-instruction");
  const editing = box.value !== box.defaultValue; // never overwrite text the administrator is still editing
  pipelineRewrite = data.enabled;
  $("#rewrite-question").checked = data.enabled;
  $("#rewrite-state").textContent = data.enabled ? "On" : "Off";
  $("#rewrite-model").innerHTML = `<option value="">Default · ${escapeHtml(data.default_model.split("/").pop())}</option>`
    + data.models.filter((model) => model !== data.default_model).map((model) => `<option value="${escapeHtml(model)}">${escapeHtml(model.split("/").pop())}</option>`).join("");
  $("#rewrite-model").value = data.model === data.default_model ? "" : data.model;
  pipelineRewriteModel = (data.model || data.default_model).split("/").pop();
  defaultRewrite = data.default_instruction;
  box.maxLength = data.max_chars;
  box.defaultValue = data.instruction;
  if (!editing) box.value = data.instruction;
  const glossary = $("#rewrite-glossary");
  const editingGlossary = glossary.value !== glossary.defaultValue;
  glossary.maxLength = data.glossary_max_chars;
  glossary.defaultValue = data.glossary;
  if (!editingGlossary) glossary.value = data.glossary;
  showRewriteSize();
  showPipeline();
}

async function refreshRewrite() {
  if (currentUser?.role !== "admin") return;
  try {
    showRewrite(await api("/api/admin/question-rewrite"));
  } catch (error) {
    $("#rewrite-status").textContent = error.message;
  }
}

async function saveRewrite(changes) {
  try {
    showRewrite(await api("/api/admin/question-rewrite", { method: "PUT", body: JSON.stringify(changes) }));
    $("#rewrite-status").textContent = "Saved for the whole system.";
  } catch (error) {
    await refreshRewrite(); // the controls go back to what is saved
    $("#rewrite-status").textContent = error.message;
  }
}

$("#rewrite-question").addEventListener("change", (event) => void saveRewrite({ enabled: event.target.checked }));
$("#rewrite-model").addEventListener("change", (event) => void saveRewrite({ model: event.target.value }));
$("#rewrite-instruction").addEventListener("input", showRewriteSize);
$("#rewrite-reset").addEventListener("click", () => {
  $("#rewrite-instruction").value = defaultRewrite;
  showRewriteSize();
});
$("#rewrite-settings").addEventListener("submit", (event) => {
  event.preventDefault();
  const box = $("#rewrite-instruction");
  const instruction = box.value;
  const glossaryBox = $("#rewrite-glossary");
  const glossary = glossaryBox.value;
  box.value = box.defaultValue; // not "being edited" any more, so the saved text is shown
  glossaryBox.value = glossaryBox.defaultValue;
  void saveRewrite({ instruction, glossary }).then(() => {
    if ($("#rewrite-status").textContent.startsWith("Saved")) return;
    box.value = instruction; // not saved: keep what was written
    glossaryBox.value = glossary;
    showRewriteSize();
  });
});

function showVectorState(title, note, look = "", box = $("#vector-state")) {
  box.className = `vector-state ${look}`;
  box.querySelector("b").textContent = title;
  box.querySelector("small").textContent = note;
}

function showVectorProgress(progress, running, job, total) {
  progress.max = running ? job.total || total || 1 : 1;
  progress.value = running ? job.done : 1;
  progress.classList.toggle("is-ready", !running && !job.error);
}

// Token length of each document's saved text; from it the page counts the chunks a setting would give.
let chunkLengths = null;

function showChunking() {
  const size = Number(settingInput("chunk_size").value), overlap = Number(settingInput("chunk_overlap").value);
  const { job, total } = vectorData || {};
  const running = Boolean(job?.running), allowed = overlap <= size - 32;
  const shared = Math.min(overlap, size), stride = size - shared, scale = 100 / Math.max(1024, size + 2 * stride);
  $("#chunk-bars").innerHTML = [0, 1, 2].map((index) => `<div style="margin-left:${index * stride * scale}%;width:${size * scale}%"><i style="width:${index ? 100 * shared / size : 0}%"></i><span>${index + 1}</span></div>`).join("");
  let after = "…";
  if (chunkLengths) {
    const window = Math.min(size, chunkLengths.window);
    after = formatNumber(chunkLengths.lengths.reduce((sum, length) => sum + (length <= window ? 1 : Math.ceil((length - window) / Math.min(window, stride)) + 1), 0));
  }
  const changed = size !== savedSearchSettings.chunk_size || overlap !== savedSearchSettings.chunk_overlap;
  $("#chunks-now").textContent = vectorData ? formatNumber(total) : "…";
  $("#chunks-now-setting").textContent = `chunks · ${savedSearchSettings.chunk_size} / ${savedSearchSettings.chunk_overlap}`;
  $("#chunks-after").textContent = allowed ? after : "–";
  $("#chunks-after").classList.toggle("is-new", changed);
  $("#chunks-after-setting").textContent = allowed ? `chunks · ${size} / ${overlap}` : "Overlap must be at least 32 tokens below the chunk size";
  $("#chunk-rerank").textContent = `${size > 448 ? "With the question added, a full chunk is too long for the reranker, so it reads each one in two parts." : "The reranker can usually read each chunk in one part, which is faster."} Chunks you turned off are turned on again.`;
  $("#rechunk").disabled = running || !allowed || !vectorData || Boolean(chunkLengths?.without_text);
  $("#rechunk").textContent = running && job.chunks ? "Re-chunking…" : "Re-chunk all";
  ["chunk_size", "chunk_overlap"].forEach((name) => { settingInput(name).disabled = running; });
  $("#index-settings-reset").disabled = running;
  if (!vectorData) return;
  const box = $("#chunk-state");
  if (running && !job.chunks) showVectorState("Re-embedding is running", "Wait until it is done, then re-chunk.", "is-running", box);
  else if (running) showVectorState(job.total ? `Embedding ${formatNumber(job.done)} of ${formatNumber(job.total)} new chunks` : "Cutting the saved text", "Search still uses the old chunks.", "is-running", box);
  else if (chunkLengths?.without_text) showVectorState("Some documents cannot be cut again", `${formatNumber(chunkLengths.without_text)} have no saved text. Remove them or upload them again first.`, "is-failed", box);
  else if (job.error && job.chunks) showVectorState("Re-chunking stopped", job.error, "is-failed", box);
  else showVectorState(`All documents use ${savedSearchSettings.chunk_size} / ${savedSearchSettings.chunk_overlap}`, "No upload or OCR needed: the text already read is kept.", "is-ready", box);
  showVectorProgress($("#chunk-progress"), running, job, total);
}

async function openChunking() {
  const job = vectorData?.job;
  if (job?.running && job.chunks) showSearchSettings({ chunk_size: job.chunks[0], chunk_overlap: job.chunks[1] });
  chunkLengths = null;
  showChunking();
  try {
    chunkLengths = await api("/api/admin/chunk-lengths");
  } catch (error) {
    $("#index-settings-status").textContent = error.message;
  }
  showChunking();
}

async function rechunk({ chunk_size, chunk_overlap }) {
  if (!window.confirm(`Cut every document again at ${chunk_size} / ${chunk_overlap} and embed it? All current chunks are replaced when it is done.`)) return;
  $("#rechunk").disabled = true;
  $("#index-settings-status").textContent = "";
  vectorChanged = false;
  try {
    const job = await api("/api/admin/re-chunk", { method: "POST", body: JSON.stringify({ chunk_size, chunk_overlap }) });
    vectorData = { ...vectorData, job: { ...job, running: true } }; // a very short run may already be over
    showChunking();
    await refreshVectorStore();
  } catch (error) {
    $("#rechunk").disabled = false;
    $("#index-settings-status").textContent = error.message;
  }
}

function showVectorStore() {
  const { job, total, documents, offset, chunks, model, models, embedded_at, supabase_url } = vectorData;
  $("#vector-supabase").hidden = !supabase_url;
  if (supabase_url) $("#vector-supabase").href = supabase_url;
  const select = $("#vector-model");
  const picked = job.running ? job.model : select.value || model;
  select.innerHTML = models.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`).join("");
  select.value = picked;
  select.disabled = $("#vector-reembed").disabled = job.running;
  $("#vector-reembed").textContent = job.running && !job.chunks ? "Re-embedding…" : "Re-embed all";
  const name = models.find((item) => item.id === model)?.label || model;
  if (job.running && job.chunks) showVectorState("Re-chunking is running", "Search still uses the old chunks.", "is-running");
  else if (job.running) showVectorState(`Re-embedding ${formatNumber(job.done)} of ${formatNumber(job.total || total)} chunks`, "Search still uses the old vectors.", "is-running");
  else if (job.error && !job.chunks) showVectorState("Re-embedding stopped", job.error, "is-failed");
  else showVectorState(`${formatNumber(total)} of ${formatNumber(total)} chunks embedded`,
    `${name} · ${formatNumber(documents)} document${documents === 1 ? "" : "s"}${embedded_at ? ` · ${formatDateTime(embedded_at)}` : ""}`, "is-ready");
  showVectorProgress($("#vector-progress"), job.running, job, total);
  const number = (value) => `${value < 0 ? "-" : " "}${Math.abs(value).toFixed(3)}`;
  $("#vector-chunks").innerHTML = chunks.map((chunk) => `<li class="${chunk.enabled ? "" : "is-off"}">
    <b>${formatNumber(chunk.chunk_index)}</b>
    <div><p title="${escapeHtml(chunk.title)}">${escapeHtml(chunk.text)}</p><code class="${chunk.is_new || (vectorChanged && !job.running) ? "is-new" : ""}">[${chunk.vector.map(number).join(", ")}, …]</code></div>
    <input type="checkbox" role="switch" class="chunk-switch" aria-label="Use chunk ${chunk.chunk_index} of ${escapeHtml(chunk.title)}" data-document="${escapeHtml(chunk.document_id)}" data-index="${chunk.chunk_index}"${chunk.enabled ? " checked" : ""}></li>`).join("");
  $("#vector-range").textContent = total ? `Page ${formatNumber(offset / 4 + 1)} of ${formatNumber(Math.ceil(total / 4))}. Each vector has ${formatNumber(vectorData.dimensions || 384)} numbers.` : "No chunks yet. Upload a document first.";
  $("#vector-previous").disabled = !offset;
  $("#vector-next").disabled = offset + chunks.length >= total;
}

async function refreshVectorStore() {
  if (currentUser?.role !== "admin") return;
  clearTimeout(vectorTimer);
  const offset = vectorOffset;
  try {
    const data = await api(`/api/admin/vector-database?offset=${offset}`);
    if (offset !== vectorOffset) return; // another page was asked for meanwhile
    const finished = vectorData?.job.running && !data.job.running;
    if (finished && !data.job.error) vectorChanged = true;
    vectorData = data;
    if (finished && data.job.chunks && !data.job.error) {
      await refreshSearchSettings();
      if (offset) { vectorOffset = 0; return void refreshVectorStore(); }
    }
    showVectorStore();
    showChunking();
    showPipeline();
  } catch (error) {
    showVectorState("Could not read the vector database", error.status === 404 ? "The server is still updating. Try again in a few minutes." : error.message, "is-failed");
  }
  if (vectorData?.job.running) {
    clearTimeout(vectorTimer);
    vectorTimer = setTimeout(refreshVectorStore, 2000);
  }
}

[["#vector-previous", -4], ["#vector-next", 4]].forEach(([selector, step]) => $(selector).addEventListener("click", () => {
  vectorOffset = Math.max(0, vectorOffset + step);
  void refreshVectorStore();
}));

$("#vector-reembed").addEventListener("click", async () => {
  $("#vector-reembed").disabled = true;
  vectorChanged = false;
  try {
    const job = await api("/api/admin/re-embed", { method: "POST", body: JSON.stringify({ model: $("#vector-model").value }) });
    vectorData = { ...vectorData, job: { ...job, running: true } }; // a very short run may already be over
    showVectorStore();
    await refreshVectorStore();
  } catch (error) {
    $("#vector-reembed").disabled = false;
    showVectorState("Re-embedding did not start", error.message, "is-failed");
  }
});

$("#vector-chunks").addEventListener("change", async (event) => {
  const input = event.target;
  try {
    await api(`/api/admin/knowledge-documents/${encodeURIComponent(input.dataset.document)}/chunks/${input.dataset.index}`,
      { method: "PUT", body: JSON.stringify({ enabled: input.checked }) });
    input.closest("li").classList.toggle("is-off", !input.checked);
  } catch (error) {
    input.checked = !input.checked;
    $("#vector-range").textContent = error.message;
  }
});

async function refreshOcrEngine() {
  if (currentUser?.role !== "admin") return;
  try {
    $("#ocr-engine").value = (await api("/api/admin/ocr-engine")).engine;
    showPipeline();
  } catch (error) {
    $("#ocr-engine-status").textContent = error.message;
  }
}

$("#ocr-engine").addEventListener("change", async (event) => {
  try {
    await api("/api/admin/ocr-engine", { method: "PUT", body: JSON.stringify({ engine: event.target.value }) });
    $("#ocr-engine-status").textContent = "Saved. It applies to files uploaded from now on.";
    showPipeline();
  } catch (error) {
    $("#ocr-engine-status").textContent = error.message;
  }
});

function showGroqKeys(data) {
  const count = data.server.length + data.web.length;
  pipelineKeys = `${count} key${count === 1 ? "" : "s"}`;
  showPipeline();
  const row = (name, hint, note, action = "") => `<li><strong>${escapeHtml(name)}</strong><code>…${escapeHtml(hint)}</code><small>${escapeHtml(note)}</small>${action}</li>`;
  $("#groq-key-list").innerHTML = data.server.map((hint, index) => row(`Server key ${index + 1}`, hint, "Set on the server")).join("")
    + data.web.map((key) => row(key.label, key.hint, key.readable ? `Added ${formatDateTime(key.added_at)}` : "This server cannot read this key. Remove it and add it again.",
      `<button type="button" class="secondary-button" data-edit-key="${escapeHtml(key.id)}" data-label="${escapeHtml(key.label)}" aria-label="Edit ${escapeHtml(key.label)}">Edit</button><button type="button" class="secondary-button" data-remove-key="${escapeHtml(key.id)}" aria-label="Remove ${escapeHtml(key.label)}">Remove</button>`)).join("")
    || "<li>No Groq key is set. Questions cannot be answered until one is added.</li>";
}

async function changeGroqKeys(path, options, done) {
  const status = $("#groq-keys-status");
  const button = $("#groq-keys").querySelector("[type=submit]");
  button.disabled = true;
  try {
    showGroqKeys(await api(path, options));
    status.textContent = done;
    return true;
  } catch (error) {
    status.textContent = error.message;
    return false;
  } finally {
    button.disabled = false;
  }
}

let editedGroqKey = "";

// The same form adds a key or, after Edit, changes one.
function editGroqKey(id = "", label = "") {
  editedGroqKey = id;
  $("#groq-key-heading").textContent = id ? `Edit ${label}` : "Add a key";
  $("#groq-key-label").value = label;
  $("#groq-key-value").value = "";
  $("#groq-key-value").required = !id;
  $("#groq-key-value").placeholder = id ? "Leave empty to keep the current key" : "gsk_…";
  $("#groq-key-cancel").hidden = !id;
  $("#groq-keys").querySelector("[type=submit]").textContent = id ? "Save key" : "Add key";
}

$("#groq-key-cancel").addEventListener("click", () => editGroqKey());

async function refreshGroqKeys() {
  if (currentUser?.role === "admin") await changeGroqKeys("/api/admin/groq-keys", {}, "");
}

$("#groq-keys").addEventListener("submit", async (event) => {
  event.preventDefault();
  const body = JSON.stringify({ label: $("#groq-key-label").value, key: $("#groq-key-value").value });
  $("#groq-keys-status").textContent = $("#groq-key-value").value ? "Checking the key with Groq…" : "";
  if (await (editedGroqKey
    ? changeGroqKeys(`/api/admin/groq-keys/${editedGroqKey}`, { method: "PUT", body }, "Saved. It applies within 30 seconds.")
    : changeGroqKeys("/api/admin/groq-keys", { method: "POST", body }, "Added. It is in use within 30 seconds."))) editGroqKey();
});

$("#groq-key-list").addEventListener("click", (event) => {
  const edit = event.target.closest("[data-edit-key]");
  if (edit) {
    editGroqKey(edit.dataset.editKey, edit.dataset.label);
    $("#groq-key-label").focus();
    return;
  }
  const button = event.target.closest("[data-remove-key]");
  if (!button || !window.confirm(`${button.getAttribute("aria-label")}? It cannot be shown again.`)) return;
  if (button.dataset.removeKey === editedGroqKey) editGroqKey();
  void changeGroqKeys(`/api/admin/groq-keys/${button.dataset.removeKey}`, { method: "DELETE" }, "Removed.");
});

const answerEfforts = ["", "low", "medium", "high"];
const answerSliders = ["#answer-temperature", "#answer-max-tokens", "#answer-top-p", "#answer-effort", "#answer-context", "#answer-session-limit"].map((selector) => $(selector));
let defaultAnswerModel = "";

let charsPerToken = 2.4;
const estimateTokens = (text) => Math.ceil(text.length / charsPerToken);

// The counter follows the text being typed; the split uses the saved text, which is what the model gets.
function showInstructionSize() {
  const box = $("#answer-instruction-text");
  if (!box.defaultValue) return;
  $("#answer-instruction-size").textContent = `About ${formatNumber(estimateTokens(box.value))} tokens · ${formatNumber(box.value.length)} / ${formatNumber(box.maxLength)} characters. Counted in the Input token limit of the Answer model.`;
  const instruction = estimateTokens(box.defaultValue);
  $("[data-input-split]").textContent = `Instruction ~${formatNumber(instruction)}, documents up to ~${formatNumber(Math.max(500, Number($("#answer-context").value) - instruction))}.`;
}

function showAnswerSlider(input) {
  const value = Number(input.value);
  const text = input.id === "answer-effort" ? ["Auto", "Low", "Medium", "High"][value]
    : input.id === "answer-session-limit" && !value ? "No limit" : formatNumber(value);
  fillSlider(input);
  input.setAttribute("aria-valuetext", text);
  input.closest(".ss-card").querySelector("output").textContent = text;
  if (input.id === "answer-context") {
    $("[data-context-note]").classList.toggle("is-warning", value > Number(input.dataset.default));
    showInstructionSize();
  }
}

function showEffortUse() {
  const unused = !($("#answer-model").value || defaultAnswerModel).includes("gpt-oss");
  $("#answer-effort").closest(".ss-card").classList.toggle("is-unused", unused);
}

let offlineModel = null;
const offlineOnly = () => Boolean(offlineModel?.installed && (offlineModel.mode === "always" || !offlineModel.has_keys));
const offlineName = () => offlineModel.model.split("/").pop().replace(/-GGUF.*$/, "");

function showOfflineModel(data) {
  offlineModel = data;
  const select = $("#local-model");
  select.disabled = !data.installed || !data.has_keys;
  select.value = !data.installed ? "off" : data.has_keys ? data.mode : "always";
  $("#local-model-name").textContent = data.model ? offlineName() : "this server";
  $("#local-model-note").textContent = !data.installed ? "Not installed on this server. The README explains how to add it."
    : !data.running ? "Its container is not answering. Start the llm service on the server."
      : !data.has_keys ? "There is no Groq key, so it answers every question."
        : { off: "Only Groq answers. Questions fail when it is down or every key is used up.",
          backup: "Groq answers. Qwen takes over when Groq is down or every key is used up, slower and less accurate.",
          always: "Qwen writes every chat answer. One takes 1 to 2 minutes and can miss details. Dashboards, reports and pictures still use Groq." }[data.mode];
  showPipeline();
}

async function refreshOfflineModel() {
  try {
    showOfflineModel(await api("/api/admin/local-model"));
  } catch (error) {
    $("#local-model-note").textContent = error.message;
  }
}

$("#local-model").addEventListener("change", async (event) => {
  try {
    showOfflineModel(await api("/api/admin/local-model", { method: "PUT", body: JSON.stringify({ mode: event.target.value }) }));
    $("#answer-model-status").textContent = "Saved. It applies from the next question.";
    refreshGuardrails();
  } catch (error) {
    await refreshOfflineModel(); // the list goes back to what is saved
    $("#answer-model-status").textContent = error.message;
  }
});

async function refreshAnswerModel() {
  if (currentUser?.role !== "admin") return;
  refreshOfflineModel();
  try {
    const data = await api("/api/admin/llm-usage");
    const select = $("#answer-model");
    select.innerHTML = [["", `Server default (${data.default_model})`], ...data.models.map((model) => [model, model])]
      .map(([value, label]) => `<option value="${escapeHtml(value)}">${escapeHtml(label)}</option>`).join("");
    select.value = data.model;
    $("#answer-temperature").value = data.temperature;
    $("#answer-max-tokens").value = data.max_output_tokens;
    $("#answer-top-p").value = data.top_p;
    $("#answer-effort").value = Math.max(0, answerEfforts.indexOf(data.reasoning_effort));
    $("#answer-context").value = data.max_context_tokens;
    $("#answer-session-limit").value = data.session_token_limit;
    defaultAnswerModel = data.default_model;
    answerSliders.forEach(showAnswerSlider);
    showEffortUse();
    showPipeline();
    $("#answer-model-status").textContent = "";
  } catch (error) {
    $("#answer-model-status").textContent = error.message;
  }
}

answerSliders.forEach((input) => input.addEventListener("input", () => showAnswerSlider(input)));
async function saveAnswerSliders() {
  const body = { temperature: Number($("#answer-temperature").value), max_output_tokens: Number($("#answer-max-tokens").value),
    top_p: Number($("#answer-top-p").value), reasoning_effort: answerEfforts[$("#answer-effort").value], max_context_tokens: Number($("#answer-context").value), session_token_limit: Number($("#answer-session-limit").value) };
  try {
    await api("/api/admin/answer-generation", { method: "PUT", body: JSON.stringify(body) });
    $("#answer-model-status").textContent = "Saved. It applies from the next question.";
  } catch (error) {
    $("#answer-model-status").textContent = error.message;
  }
}

// "change" fires when the knob is released, so dragging saves once.
answerSliders.forEach((input) => input.addEventListener("change", saveAnswerSliders));

$("#answer-model-reset").addEventListener("click", async () => {
  answerSliders.forEach((input) => {
    input.value = input.dataset.default;
    showAnswerSlider(input);
  });
  try {
    await api("/api/admin/answer-model", { method: "PUT", body: JSON.stringify({ model: "" }) });
    if (offlineModel?.mode === "always") showOfflineModel(await api("/api/admin/local-model", { method: "PUT", body: JSON.stringify({ mode: "backup" }) }));
    $("#answer-model").value = "";
    showEffortUse();
    showPipeline();
  } catch (error) {
    $("#answer-model-status").textContent = error.message;
    return;
  }
  await saveAnswerSliders();
});

async function refreshAnswerInstruction() {
  const box = $("#answer-instruction-text");
  // Never overwrite text the administrator is still editing.
  if (currentUser?.role !== "admin" || box.value !== box.defaultValue) return;
  try {
    const data = await api("/api/admin/answer-instruction");
    defaultInstruction = data.default;
    box.maxLength = data.max_chars;
    box.value = box.defaultValue = data.text;
    charsPerToken = data.chars_per_token || charsPerToken;
    showInstructionSize();
    showPipeline();
    $("#answer-instruction-status").textContent = "";
  } catch (error) {
    $("#answer-instruction-status").textContent = error.message;
  }
}

$("#answer-instruction-text").addEventListener("input", showInstructionSize);
$("#answer-instruction-reset").addEventListener("click", () => {
  $("#answer-instruction-text").value = defaultInstruction;
  showInstructionSize();
});
$("#answer-instruction").addEventListener("submit", async (event) => {
  event.preventDefault();
  const box = $("#answer-instruction-text");
  try {
    const data = await api("/api/admin/answer-instruction", { method: "PUT", body: JSON.stringify({ text: box.value }) });
    box.value = box.defaultValue = data.text;
    showInstructionSize();
    showPipeline();
    $("#answer-instruction-status").textContent = "Saved. It applies from the next question.";
  } catch (error) {
    $("#answer-instruction-status").textContent = error.message;
  }
});

function renderTokenUsage(data) {
  const table = (heads, rows) => `<div class="monitoring-table-wrap"><table class="monitoring-table"><thead><tr>${heads.map((head) => `<th>${head}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(String(cell))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  $("#monitoring-tokens").innerHTML = data.calls.length
    ? table(["Model", "Calls", "Input tokens", "Output tokens"], data.totals.map((row) => [row.model, formatNumber(row.calls), formatNumber(row.input_tokens), formatNumber(row.output_tokens)]))
      + table(["Time", "Model", "Input", "Output", "Latency"], data.calls.map((call) => [formatDateTime(call.at), call.model, formatNumber(call.input_tokens), formatNumber(call.output_tokens), formatSeconds(call.elapsed_ms)]))
    : '<p class="analysis-empty">No model calls yet.</p>';
}

$("#answer-model").addEventListener("change", async (event) => {
  showEffortUse();
  showPipeline();
  try {
    await api("/api/admin/answer-model", { method: "PUT", body: JSON.stringify({ model: event.target.value }) });
    $("#answer-model-status").textContent = "Saved. It applies from the next question.";
  } catch (error) {
    $("#answer-model-status").textContent = error.message;
  }
});

// Retrieval and Tokens follow new questions while one of them is on screen. Redrawn only on new data,
// so an entry someone has opened stays open.
const liveMonitors = [["#monitoring-retrieval", "/api/admin/retrieval-log", renderRetrievalLog],
  ["#monitoring-tokens", "/api/admin/llm-usage", renderTokenUsage]];
const liveMonitorData = {};
setInterval(async () => {
  for (const [selector, path, render] of liveMonitors) {
    if (document.hidden || !$(selector)?.offsetParent) continue;
    try {
      const data = await api(path);
      const text = JSON.stringify(data);
      if (liveMonitorData[path] !== text) render(data);
      liveMonitorData[path] = text;
    } catch {
      // the next tick tries again; the Refresh button reports errors
    }
  }
}, 5000);

async function refreshAgentMonitoring() {
  const button = $("#monitoring-refresh");
  button.disabled = true;
  try {
    renderAgentMonitoring(await api("/api/admin/agent-monitoring"));
  } catch (error) {
    $("#monitoring-runs").innerHTML = `<p class="error-message">${escapeHtml(error.message)}</p>`;
  }
  try {
    renderTokenUsage(await api("/api/admin/llm-usage"));
  } catch (error) {
    $("#monitoring-tokens").innerHTML = `<p class="error-message">${escapeHtml(error.message)}</p>`;
  }
  try {
    renderRetrievalLog(await api("/api/admin/retrieval-log"));
  } catch (error) {
    $("#monitoring-retrieval").innerHTML = `<p class="error-message">${escapeHtml(error.message)}</p>`;
  }
  try {
    renderAnswerFeedback(await api("/api/admin/answer-feedback"));
  } catch (error) {
    $("#monitoring-feedback").innerHTML = `<p class="error-message">${escapeHtml(error.message)}</p>`;
  } finally {
    button.disabled = false;
  }
}

// Source files (links and PDF previews) are fetched like invoice sources: through backendFetch, so they follow
// the fallback and carry the ngrok header (a plain link or iframe cannot), then shown from a blob URL.
async function loadApiFile(path) {
  const [url, hash = ""] = path.split("#");
  const response = await backendFetch(url, { credentials: "same-origin", headers: { "ngrok-skip-browser-warning": "1" } });
  if (response.status === 401) {
    clearExpiredSession();
    throw new Error("Sign in to continue");
  }
  if (!response.ok) throw new Error(`Could not open the source (HTTP ${response.status})`);
  // shortcut: blob URLs are not revoked, so each opened source stays in memory until the page reloads.
  return URL.createObjectURL(await response.blob()) + (hash ? `#${hash}` : "");
}

document.addEventListener("click", async (event) => {
  const link = event.target.closest?.('a[href^="/api/"]');
  if (!link || link.target !== "_blank" || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const path = link.getAttribute("href");
  const tab = window.open("about:blank", "_blank");  // opened now, while the click still counts
  if (!tab) {
    // A popup blocker refused the tab: let the browser open the link itself, on the backend in use. Never this tab.
    link.setAttribute("href", path.replace(/^\/api(?=\/)/, apiBase));
    setTimeout(() => link.setAttribute("href", path));
    return;
  }
  event.preventDefault();
  tab.opener = null;
  try {
    tab.location.replace(await loadApiFile(path));
  } catch (error) {
    tab.document.body.textContent = error.message;
  }
});

new MutationObserver((records) => records.forEach((record) => record.addedNodes.forEach((node) => {
  const frames = node.nodeType === 1 ? [...(node.matches("iframe[data-api-src]") ? [node] : []), ...node.querySelectorAll("iframe[data-api-src]")] : [];
  frames.forEach((frame) => {
    const path = frame.dataset.apiSrc;
    const docxStatus = frame.hasAttribute("data-docx-preview")
      ? frame.parentElement?.querySelector("[data-docx-preview-status]")
      : null;
    frame.removeAttribute("data-api-src");
    if (path) loadApiFile(path).then((url) => {
      if (!frame.isConnected) {
        URL.revokeObjectURL(url.split("#")[0]);
        return;
      }
      frame.src = url;
      if (docxStatus) {
        frame.hidden = false;
        docxStatus.textContent = "";
      }
    }).catch(() => {
      if (docxStatus) docxStatus.textContent = "Could not load the DOCX preview.";
    });
  });
}))).observe(document.documentElement, { childList: true, subtree: true });

// Two backends behind Vercel: /api is the primary (NGROK_URL), /api-fallback the second one (FALLBACK_URL).
// Signed in, the page times a real database round trip on both every few minutes and uses the faster one,
// preferring the primary unless the other is clearly faster. A request that cannot reach its backend at all
// (the proxy or tunnel answers instead of the app, which always answers JSON) moves once to the other backend.
// In order of preference: main backend (NGROK_URL), then FALLBACK_URL, then FALLBACK_2_URL (vercel.mjs).
const API_BASES = ["/api", "/api-fallback", "/api-fallback-2"];
let apiBase = "/api";
let backendTimer = null;

function backendUnreachable(response, method) {
  const type = response.headers.get("content-type") || "";
  if (type.includes("json") || type.includes("event-stream")) return false;
  // 502/530 and ngrok's offline 404 mean the request never reached the app; 503/504 might have, so only GETs move.
  return [502, 530, 404].includes(response.status) || (method === "GET" && [503, 504].includes(response.status));
}

async function backendFetch(path, init = {}) {
  const method = (init.method || "GET").toUpperCase();
  const at = (base) => fetch(path.replace(/^\/api(?=\/)/, base), init);
  if (!path.startsWith("/api/")) return fetch(path, init);
  // The backend in use first, then the others in order of preference; the first that answers becomes the one in use.
  const order = [apiBase, ...API_BASES.filter((base) => base !== apiBase)];
  let last;
  for (const base of order) {
    try {
      last = await at(base);
      if (!backendUnreachable(last, method)) {
        apiBase = base;
        return last;
      }
    } catch (error) {
      if (error.name === "AbortError" || error.name === "TimeoutError" || method !== "GET") throw error;
      last = error;
    }
  }
  if (last instanceof Error) throw last;
  return last;
}

async function chooseBackend() {
  const time = async (base) => {
    const started = performance.now();
    try {
      const response = await fetch(`${base}/health/db`, { credentials: "same-origin", cache: "no-store",
        headers: { "ngrok-skip-browser-warning": "1" }, signal: AbortSignal.timeout(10_000) });
      // 401 means the backend answered and only wants a sign-in; 404/502 mean the tunnel or proxy target is down.
      return response.ok || response.status === 401 ? performance.now() - started : Infinity;
    } catch {
      return Infinity;
    }
  };
  const times = await Promise.all(API_BASES.map(time));
  const fastest = times.indexOf(Math.min(...times));
  if (times[fastest] === Infinity) return;
  // shortcut: one sample per check; leaves the main backend only when another is >40% faster (or it is down),
  // upgrade to a rolling median if it flaps.
  apiBase = times[0] !== Infinity && times[fastest] >= times[0] * 0.6 ? API_BASES[0] : API_BASES[fastest];
}

// Large multipart bodies are slow or stall through the Vercel rewrite, so the file goes straight to the backend
// with a short-lived upload token. Any failure before the backend answers falls back to the proxied request.
async function uploadFile(endpoint, body) {
  let direct = null;
  try {
    const grant = await api("/api/auth/upload-token", { method: "POST", body: "{}" });
    if (grant.upload_base) direct = grant;
  } catch (error) {
    if (error.status) throw error;
  }
  if (!direct) return api(endpoint, { method: "POST", body, headers: {} });
  let response;
  try {
    response = await fetch(`${direct.upload_base}${endpoint}`, {
      method: "POST", body, headers: { Authorization: `Bearer ${direct.token}` },
    });
  } catch {
    return api(endpoint, { method: "POST", body, headers: {} });
  }
  let data;
  try { data = await response.json(); }
  catch { throw new Error(`Upload server returned a non-JSON response (HTTP ${response.status})`); }
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((issue) => [Array.isArray(issue.loc) ? issue.loc.at(-1) : "", issue.msg].filter(Boolean).join(": ")).join("; ")
      : data.detail;
    throw Object.assign(new Error(detail || "Upload failed"), { status: response.status });
  }
  return data;
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (!(options.body instanceof FormData)) headers["Content-Type"] = "application/json";
  headers["ngrok-skip-browser-warning"] = "1";
  const response = await backendFetch(path, { credentials: "same-origin", ...options, headers });
  if (response.status === 401 && path !== "/api/auth/login") {
    clearExpiredSession();
    throw new Error("Sign in to continue");
  }
  let data;
  try { data = await response.json(); }
  catch {
    throw new Error(`Server returned a non-JSON response (HTTP ${response.status}); check the backend tunnel and Vercel rewrite.`);
  }
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((issue) => {
        const field = Array.isArray(issue.loc) ? issue.loc.at(-1) : "";
        return [field, issue.msg].filter(Boolean).join(": ");
      }).filter(Boolean).join("; ")
      : data.detail;
    throw Object.assign(new Error(detail || "Request failed"), { status: response.status });
  }
  return data;
}

// Thumbs up/down next to Copy. A rating sends the question and the shown answer (see answer_feedback).
const ICONS = {
  copy: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2.5"/><path d="M16 8V6.5A2.5 2.5 0 0 0 13.5 4h-7A2.5 2.5 0 0 0 4 6.5v7A2.5 2.5 0 0 0 6.5 16H8"/></svg>',
  check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
  up: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 10v10H4.5A1.5 1.5 0 0 1 3 18.5v-7A1.5 1.5 0 0 1 4.5 10H7Zm0 0 4-7a2.5 2.5 0 0 1 2.5 2.5V9h5.2a2 2 0 0 1 2 2.4l-1.4 7A2 2 0 0 1 17.3 20H7"/></svg>',
  down: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17 14V4h2.5A1.5 1.5 0 0 1 21 5.5v7a1.5 1.5 0 0 1-1.5 1.5H17Zm0 0-4 7a2.5 2.5 0 0 1-2.5-2.5V15H5.3a2 2 0 0 1-2-2.4l1.4-7A2 2 0 0 1 6.7 4H17"/></svg>',
};
const FEEDBACK_REASONS = ["Wrong information", "Missing details", "Wrong or weak source", "Hard to understand"];

function attachFeedback(panel, turn) {
  const bar = panel.querySelector(".answer-actions-bar");
  if (!bar || !turn.result?.answer) return;
  const box = document.createElement("span");
  box.className = "feedback-buttons";
  box.innerHTML = ["up", "down"].map((rating) => `<button type="button" class="action-btn feedback-btn" data-rating="${rating}" aria-pressed="false" aria-label="${rating === "up" ? "Helpful" : "Not helpful"}" title="${rating === "up" ? "Helpful" : "Not helpful"}: sends this question and answer to the team for review">${ICONS[rating]}</button>`).join("")
    + '<span class="feedback-status" role="status" aria-live="polite"></span>';
  bar.append(box);
  const status = box.querySelector(".feedback-status");
  const say = (text, tone = "") => {
    status.textContent = text;
    status.dataset.tone = tone;
    status.classList.remove("show");
    void status.offsetWidth;
    status.classList.add("show");
  };
  const mark = (rating) => box.querySelectorAll(".feedback-btn").forEach((button) => {
    const chosen = button.dataset.rating === rating;
    button.setAttribute("aria-pressed", String(chosen));
    button.classList.toggle("chosen", chosen);
    button.disabled = true;
  });
  if (turn.feedback) mark(turn.feedback);
  const unmark = () => box.querySelectorAll(".feedback-btn").forEach((button) => {
    button.setAttribute("aria-pressed", "false");
    button.classList.remove("chosen");
    button.disabled = false;
  });
  // Optimistic: the choice shows at once and the database write happens in the background;
  // if the write fails the choice is undone and the reason is shown, so nothing looks saved that isn't.
  const send = async (rating, comment) => {
    turn.feedback = rating;
    mark(rating);
    say("Thanks for the feedback", "ok");
    try {
      await api("/api/agents/feedback", { method: "POST", body: JSON.stringify({
        rating, question: turn.question, answer: turn.result.answer, agent: turn.result.agent || "unknown",
        comment: comment || null, claim_status: turn.result.metadata?.claim_verification?.status ?? null,
      }) });
    } catch (error) {
      turn.feedback = null;
      unmark();
      say(`Not saved: ${error.message}. Try again.`, "error");
      throw error;
    }
  };

  // Inline card for 👎: reason chips and an optional note; it opens and closes with a height animation.
  const card = document.createElement("div");
  card.className = "feedback-card";
  card.hidden = true;
  card.innerHTML = `<div class="feedback-card-inner"><form class="feedback-form">
      <p class="feedback-title">What went wrong?</p>
      <div class="feedback-reasons" role="group" aria-label="Reasons">${FEEDBACK_REASONS.map((reason) =>
        `<button type="button" class="feedback-reason" aria-pressed="false">${escapeHtml(reason)}</button>`).join("")}</div>
      <label class="visually-hidden" for="fb-${turn.id ?? Date.now()}">Details (optional)</label>
      <textarea id="fb-${turn.id ?? Date.now()}" maxlength="900" rows="2" placeholder="Tell us what the answer should have said (optional)"></textarea>
      <div class="feedback-form-actions">
        <button type="button" class="secondary-button feedback-cancel">Cancel</button>
        <button type="submit" class="primary-button feedback-send">Send feedback</button>
      </div>
    </form></div>`;
  bar.after(card);
  const open = (show) => {
    if (show) {
      card.hidden = false;
      requestAnimationFrame(() => card.classList.add("open"));
      card.querySelector("textarea").focus({ preventScroll: true });
    } else {
      card.classList.remove("open");
      const done = () => { card.hidden = true; };
      window.matchMedia("(prefers-reduced-motion: reduce)").matches ? done() : card.addEventListener("transitionend", done, { once: true });
    }
  };
  card.querySelector(".feedback-reasons").addEventListener("click", (event) => {
    const chip = event.target.closest(".feedback-reason");
    if (chip) chip.setAttribute("aria-pressed", String(chip.getAttribute("aria-pressed") !== "true"));
  });
  card.querySelector(".feedback-cancel").addEventListener("click", () => {
    open(false);
    box.querySelector('[data-rating="down"]').focus();
  });
  card.querySelector(".feedback-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const reasons = [...card.querySelectorAll('.feedback-reason[aria-pressed="true"]')].map((chip) => chip.textContent);
    const note = card.querySelector("textarea").value.trim();
    open(false);
    try {
      await send("down", [reasons.join(", "), note].filter(Boolean).join(" — ").slice(0, 1000));
    } catch {
      open(true);  // keep the typed note so the reader can resend
    }
  });

  box.addEventListener("click", async (event) => {
    const button = event.target.closest(".feedback-btn");
    if (!button || turn.feedback) return;
    if (button.dataset.rating === "down") {
      const opening = card.hidden;
      button.setAttribute("aria-expanded", String(opening));
      open(opening);
      return;
    }
    send("up", null).catch(() => {});
  });
}

function renderAnswerFeedback(data) {
  const summary = data.summary || {};
  const items = data.recent || [];
  $("#monitor-count-feedback").textContent = formatNumber((summary.up ?? 0) + (summary.down ?? 0));
  $("#monitoring-feedback").innerHTML = `<p class="rating-totals"><span>Last 30 days</span><span class="rating-pill up">${ICONS.up}${formatNumber(summary.up ?? 0)} helpful</span><span class="rating-pill down">${ICONS.down}${formatNumber(summary.down ?? 0)} not helpful</span></p>${items.length ? `<div class="monitoring-table-wrap"><table class="monitoring-table"><thead><tr><th>Time</th><th>Rating</th><th>Role</th><th>Agent</th><th>Question</th><th>Comment</th></tr></thead><tbody>${items.map((item) => `<tr><td>${escapeHtml(formatDateTime(item.created_at))}</td><td><span class="rating-icon ${item.rating === "up" ? "up" : "down"}" title="${item.rating === "up" ? "Helpful" : "Not helpful"}">${ICONS[item.rating === "up" ? "up" : "down"]}<span class="visually-hidden">${item.rating === "up" ? "Helpful" : "Not helpful"}</span></span></td><td>${escapeHtml(displayName(ROLE_NAMES, item.actor_role))}</td><td>${escapeHtml(displayName(AGENT_NAMES, item.agent_name))}</td><td><details><summary>${escapeHtml(item.question.slice(0, 80))}</summary><p>${escapeHtml(item.answer)}</p></details></td><td>${escapeHtml(item.comment || "")}</td></tr>`).join("")}</tbody></table></div>` : '<p class="analysis-empty">No feedback yet.</p>'}`;
}

// Fades the old stage message out and the new one in; a newer stage cancels a fade still running.
function swapStageText(heading, text) {
  if (heading.textContent === text) return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    heading.textContent = text;
    return;
  }
  heading.getAnimations().filter((animation) => animation.id === "stage-swap").forEach((animation) => animation.cancel());
  const out = heading.animate([{ opacity: 1, transform: "translateY(0)" }, { opacity: 0, transform: "translateY(-4px)" }],
    { duration: 180, easing: "ease-in", fill: "forwards", id: "stage-swap" });
  out.finished.then(() => {
    heading.textContent = text;
    out.cancel();
    heading.animate([{ opacity: 0, transform: "translateY(4px)" }, { opacity: 1, transform: "translateY(0)" }],
      { duration: 260, easing: "ease-out", id: "stage-swap" });
  }).catch(() => { heading.textContent = text; });
}

// Reveals an already verified, fully rendered answer; markup and citation links stay intact
// because only the text nodes are filled in. About 60 characters a second, 3–10 s in total;
// `revealAfter` (the source panel, then each card) appears one by one after the text is complete.
// Skipped for reduced motion.
function typeOutText(element, revealAfter = []) {
  // Word reveal after 21st.dev AI Response (SmoothUI): each word blurs in as it "arrives"; a citation
  // chip or a formula is one token and pops in. 2–6 s in total, punctuation and whitespace stay plain text.
  if (!element || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  const tokens = [];
  const chips = new Set();
  for (const node of nodes) {
    const chip = node.parentElement?.closest(".cite-ref, .katex"); // a formula breaks when its letters are wrapped one by one
    if (chip) {
      if (!chips.has(chip)) { chips.add(chip); chip.classList.add("ai-pending"); tokens.push([chip, "ai-pop"]); }
      continue;
    }
    const fragment = document.createDocumentFragment();
    for (const part of node.nodeValue.split(/(\s+)/)) {
      if (!part) continue;
      if (/^\s+$/.test(part) || !/[\p{L}\p{N}]/u.test(part)) { fragment.append(part); continue; }
      const word = document.createElement("span");
      word.className = "ai-word ai-pending";
      word.textContent = part;
      fragment.append(word);
      tokens.push([word, "ai-in"]);
    }
    node.replaceWith(fragment);
  }
  if (!tokens.length) return;
  for (const item of revealAfter) item.hidden = true;
  element.setAttribute("aria-busy", "true");
  const perFrame = Math.max(1, Math.ceil(tokens.length / (Math.min(6, Math.max(2, tokens.length / 25)) * 60)));
  let index = 0;
  const step = () => {
    for (const end = Math.min(tokens.length, index + perFrame); index < end; index += 1) {
      const [token, name] = tokens[index];
      token.classList.remove("ai-pending");
      token.classList.add(name);
    }
    if (index < tokens.length && element.isConnected) requestAnimationFrame(step);
    else {
      for (const [token] of tokens) token.classList.remove("ai-pending");
      element.removeAttribute("aria-busy");
      revealAfter.forEach((item, position) => setTimeout(() => { item.hidden = false; requestAnimationFrame(() => pruneCitationToggles(item.closest(".answer-panel") || item)); }, 500 + position * 400));
    }
  };
  requestAnimationFrame(step);
}

const STAGE_STATUS = {
  guardrail: "Đang kiểm tra câu hỏi",
  routing: "Đang chọn agent phù hợp",
  knowledge_search_planning: "Đang chuẩn bị tìm tài liệu",
  query_translation: "Đang chuyển câu hỏi để tìm kiếm song ngữ",
  embedding: "Đang tìm tài liệu liên quan",
  database_retrieval: "Đang truy xuất dữ liệu",
  retrieval_fusion: "Đang hợp nhất kết quả tìm kiếm",
  reranking: "Đang xếp hạng nguồn phù hợp",
  answer_generation: "Đang soạn câu trả lời có trích dẫn",
  claim_verification: "Đang kiểm tra câu trả lời với nguồn",
  sql_ambiguity_check: "Đang kiểm tra câu hỏi có mơ hồ không",
  sql_planning: "Đang lập truy vấn SQL",
  sql_execution: "Đang chạy truy vấn SQL",
  answer_synthesis: "Đang tổng hợp kết quả",
};

// Streams stage progress; the answer arrives only after the claim verifier, never as draft tokens.
// Throws { streamUnavailable: true } before any answer is received so the caller can retry on /chat.
async function askAgentStream(body, signal, onStatus, onAlive = () => {}) {
  const unavailable = (message) => Object.assign(new Error(message), { streamUnavailable: true });
  let response;
  try {
    response = await backendFetch("/api/agents/chat/stream", {
      method: "POST", credentials: "same-origin", body, signal,
      headers: { "Content-Type": "application/json", "ngrok-skip-browser-warning": "1" },
    });
  } catch (error) {
    if (error.name === "TimeoutError" || error.name === "AbortError") throw error;
    throw unavailable(error.message);
  }
  if (response.status === 401) {
    clearExpiredSession();
    throw new Error("Sign in to continue");
  }
  if (!response.ok || !response.body || !(response.headers.get("content-type") || "").includes("text/event-stream")) {
    throw unavailable(`Streaming unavailable (HTTP ${response.status})`);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    let chunk;
    try { chunk = await reader.read(); }
    catch (error) {
      if (error.name === "TimeoutError" || error.name === "AbortError") throw error;
      throw unavailable(error.message);
    }
    if (chunk.done) throw unavailable("The stream ended before the answer");
    onAlive();
    buffer += chunk.value;
    let end;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const kind = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (!kind || data === undefined) continue;
      const payload = JSON.parse(data);
      if (kind === "stage") {
        if (STAGE_STATUS[payload.stage]) onStatus(payload.stage, payload.state);
      } else if (kind === "result") {
        reader.cancel().catch(() => {});
        return payload;
      } else if (kind === "error") {
        throw Object.assign(new Error(payload.detail || "Request failed"), { status: payload.status });
      }
    }
  }
}

function resetConversationState() {
  clearTrial();
  $("#try-text").value = "";
  window.businessOverview?.clear();
  window.dashboardWorkspace?.clear();
  window.reportWorkspace?.clear();
  agentConversationId = crypto.randomUUID();
  reportConversationId = crypto.randomUUID();
  sessionTurns = [];
  generalConversationId = crypto.randomUUID();
  generalTurns = [];
  $("#answer-panel").replaceChildren();
  $("#answer-panel").hidden = true;
  $("#general-chat-transcript").replaceChildren();
  $("#general-chat-transcript").hidden = true;
  $("#general-chat-welcome").hidden = false;
  $("#report-agent-question").value = "";
  $("#sales-report-output").replaceChildren();
  $("#sales-report-output").hidden = true;
  $("#report-agent-status").textContent = "";
  delete $("#report-agent-status").dataset.state;
  $("#question").value = "";
}

function clearExpiredSession() {
  sessionGeneration += 1;
  sessionSubject = null;
  currentUser = null;
  window.clearTimeout(pdfJobsTimer);
  $("#pdf-jobs").hidden = true;
  $("#pdf-job-list").replaceChildren();
  $("#pdf-jobs-status").textContent = "";
  $("#quick-pdf-preview").hidden = true;
  $("#quick-pdf-chunks").replaceChildren();
  clearInvoiceReviewCaches();
  resetConversationState();
  $("#login-view").hidden = false;
  $("#workspace").hidden = true;
  $("#login-brand-sidebar").hidden = false;
  $("#user-badge").hidden = true;
  $("#logout-button").hidden = true;
}

async function loadWorkspace(user) {
  chooseBackend();
  backendTimer ||= setInterval(chooseBackend, 180_000);
  if (sessionSubject !== user.username) {
    sessionGeneration += 1;
    clearInvoiceReviewCaches();
    sessionSubject = user.username;
    resetConversationState();
    activeTab = "home";
  }
  currentUser = user;
  const generation = sessionGeneration;
  $("#login-view").hidden = true;
  $("#login-brand-sidebar").hidden = true;
  $("#workspace").hidden = false;
  $("#upload-section").hidden = true;
  $("#processing-upload-status").hidden = true;
  $("#processing-upload-status").textContent = "";
  delete $("#processing-upload-status").dataset.state;
  $("#admin-section").hidden = true;
  $("#monitoring-section").hidden = true;
  syncWorkspaceTabs();
  if (hasPermission(user, "upload_documents")) {
    const roles = SHARED_ROLE_CHOICES;
    const canClassify = hasPermission(user, "classify_documents");
    $("#upload-access-step").hidden = !canClassify;
    if (canClassify) {
      $("#upload-role-options").innerHTML = roles.map((role) => {
        const [label] = UPLOAD_ROLE_LABELS[role];
        const locked = role === "admin";
        return `<label class="upload-role-option"${locked ? ' style="opacity:.5" title="Administrators can always read every active document"' : ""}><input type="checkbox" name="allowed_roles" value="${escapeHtml(role)}"${locked ? " checked disabled" : ""}><span><strong>${escapeHtml(label)}</strong></span></label>`;
      }).join("");
      $("#upload-role-options").querySelectorAll('input[name="allowed_roles"]').forEach((input) => {
        input.addEventListener("change", updateUploadRoleSelection);
      });
      updateUploadRoleSelection();
    }
    $("#upload-section").hidden = false;
    $("#upload-button").disabled = false;
    const canSaveParserOutput = hasPermission(user, "process_documents");
    $("#parser-handoff-button").hidden = !canSaveParserOutput;
    $("#parser-handoff-button").disabled = !canSaveParserOutput;
    updateQuickPdfButton();
  }
  if (hasPermission(user, "manage_knowledge") || hasPermission(user, "list_processing_documents")) {
    void refreshKnowledgeDocuments().catch((error) => {
      $("#knowledge-documents-status").textContent = `Could not load knowledge-base files: ${error.message}`;
    });
  }
  if (hasPermission(user, "upload_documents")) {
    void refreshInvoiceReview().catch((error) => {
      $("#invoice-review-status").textContent = `Could not load invoices: ${error.message}`;
    });
  }
  $("#access-matrix").replaceChildren();
  $("#connection-status").textContent = "Knowledge base connected";
  $("#user-badge").textContent = `${user.username} (${user.role})`;
  $("#account-initial").textContent = (user.username || "?").charAt(0).toUpperCase();
  $("#user-badge").hidden = false;
  $("#logout-button").hidden = false;
  const canUseAnalytics = hasPermission(user, "view_analytics");
  $("#reports-workspace").hidden = !canUseAnalytics;
  ["#analytics-agent-card", "#inventory-agent-card", "#report-agent-card", "#report-agent-form-section"].forEach((selector) => {
    $(selector).hidden = !canUseAnalytics;
  });
  const salesRoute = $("#general-chat-mode option[value='sql']");
  const canUseSales = canUseAnalytics && user.role === "admin";
  salesRoute.hidden = user.role !== "admin";
  salesRoute.disabled = !canUseSales;
  salesRoute.title = canUseSales ? "" : "Requires analytics access";
  if (!canUseSales && $("#general-chat-mode").value === "sql") {
    $("#general-chat-mode").value = "auto";
    $("#general-chat-mode").dispatchEvent(new Event("change"));
  }
  $("#general-chat-question").placeholder = "Ask about your documents…";
  if (!canUseAnalytics && $("#agent-mode").value === "sql") {
    $("#agent-mode").value = "knowledge";
  }
  if (hasPermission(user, "view_corpus")) {
    await loadCorpusStats();
  }
  if (generation !== sessionGeneration || currentUser !== user) return;
  try {
    if (hasPermission(user, "manage_access")) {
      const access = await api("/api/admin/access-matrix");
      if (generation !== sessionGeneration || currentUser !== user) return;
      renderAccessMatrix(access);
      $("#admin-section").hidden = false;
    }
    if (hasPermission(user, "view_agent_monitoring")) {
      $("#monitoring-section").hidden = false;
      await refreshAgentMonitoring();
    }
    if (hasPermission(user, "review_upload_tests")) {
      await loadOcrTestRuns();
    }
    if (generation !== sessionGeneration || currentUser !== user) return;
    $("#login-error").hidden = true;
  } catch (error) {
    if (generation !== sessionGeneration || currentUser !== user) return;
    if (error.message !== "Sign in to continue") {
      $("#connection-status").textContent = `Workspace loaded with an error: ${error.message}`;
    }
  }
}

function renderAccessMatrix(access) {
  const permissions = access.permissions || [...new Set(access.roles.flatMap((role) => role.permissions))];
  $("#access-matrix").innerHTML = `<div class="access-table-wrap"><table class="access-table">
    <caption class="visually-hidden">Workspace permissions by role</caption>
    <thead><tr><th scope="col">Role</th>${permissions.map((permission) => `<th scope="col"${MATRIX_HIDDEN_PERMISSIONS.includes(permission) ? " hidden" : ""}>${escapeHtml(displayName(PERMISSION_NAMES, permission))}</th>`).join("")}</tr></thead>
    <tbody>${access.roles.map((role) => `<tr data-access-role="${escapeHtml(role.role)}"${MATRIX_HIDDEN_ROLES.includes(role.role) ? " hidden" : ""}><th scope="row">${escapeHtml(displayName(ROLE_NAMES, role.role))}</th>${permissions.map((permission) => {
      const checked = role.permissions.includes(permission);
      const protectedGrant = role.role === "admin" && permission === "manage_access";
      return `<td class="${checked ? "is-allowed" : "is-denied"}"${MATRIX_HIDDEN_PERMISSIONS.includes(permission) ? " hidden" : ""}><input type="checkbox" data-access-permission="${escapeHtml(permission)}" aria-label="${escapeHtml(displayName(ROLE_NAMES, role.role))}: ${escapeHtml(displayName(PERMISSION_NAMES, permission))}"${checked ? " checked" : ""}${protectedGrant ? ' disabled title="The admin role must retain access management"' : ""}></td>`;
    }).join("")}</tr>`).join("")}</tbody>
  </table></div>`;
  $("#access-matrix-save").disabled = true;
  $("#access-matrix-status").textContent = "No unsaved changes.";
}

$("#access-matrix").addEventListener("change", (event) => {
  const input = event.target.closest("input[data-access-permission]");
  if (!input) return;
  const cell = input.closest("td");
  cell.classList.toggle("is-allowed", input.checked);
  cell.classList.toggle("is-denied", !input.checked);
  $("#access-matrix-save").disabled = false;
  $("#access-matrix-status").textContent = "Unsaved permission changes.";
});

$("#access-matrix-save").addEventListener("click", async () => {
  const button = $("#access-matrix-save");
  button.disabled = true;
  $("#access-matrix-status").textContent = "Saving permissions…";
  const roles = [...$("#access-matrix tbody").rows].map((row) => ({
    role: row.dataset.accessRole,
    permissions: [...row.querySelectorAll("input[data-access-permission]:checked")]
      .map((input) => input.dataset.accessPermission),
  }));
  try {
    await api("/api/admin/access-matrix", { method: "PUT", body: JSON.stringify({ roles }) });
    const user = await api("/api/auth/me");
    await loadWorkspace(user);
    $("#access-matrix-status").textContent = "Permissions saved.";
  } catch (error) {
    button.disabled = false;
    $("#access-matrix-status").textContent = `Could not save permissions: ${error.message}`;
  }
});

$("#workspace-tabs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-tab-target]");
  if (button) selectWorkspaceTab(button.dataset.tabTarget);
});

const workspaceTabsAreHorizontal = window.matchMedia("(max-width: 780px)");
const syncWorkspaceTabOrientation = () => $("#workspace-tabs").setAttribute(
  "aria-orientation", workspaceTabsAreHorizontal.matches ? "horizontal" : "vertical",
);
syncWorkspaceTabOrientation();
workspaceTabsAreHorizontal.addEventListener("change", syncWorkspaceTabOrientation);
$("#workspace-tabs").addEventListener("keydown", (event) => {
  const tabs = [...document.querySelectorAll(".workspace-tab:not([hidden])")];
  const current = tabs.indexOf(event.target);
  if (current < 0) return;
  const forward = workspaceTabsAreHorizontal.matches ? "ArrowRight" : "ArrowDown";
  const backward = workspaceTabsAreHorizontal.matches ? "ArrowLeft" : "ArrowUp";
  const next = { [forward]: (current + 1) % tabs.length, [backward]: (current - 1 + tabs.length) % tabs.length,
    Home: 0, End: tabs.length - 1 }[event.key];
  if (next === undefined) return;
  event.preventDefault();
  tabs[next].focus();
  selectWorkspaceTab(tabs[next].dataset.tabTarget);
});

$("#knowledge-documents-search").addEventListener("input", renderKnowledgeDocuments);
$("#knowledge-domain-filter").addEventListener("change", renderKnowledgeDocuments);
$("#knowledge-state-filter").addEventListener("change", renderKnowledgeDocuments);
$("#knowledge-upload").addEventListener("click", () => {
  configDialog.close();
  selectWorkspaceTab("upload");
});
$("#knowledge-documents-list").addEventListener("click", async (event) => {
  const deleteButton = event.target.closest("[data-knowledge-delete]");
  if (deleteButton) {
    const documentId = deleteButton.dataset.knowledgeDelete;
    const title = deleteButton.dataset.title;
    if (!(await confirmDialog({ title: `Delete “${title}” permanently?`, message: "This removes the original file, its parser output and its indexed passages. It cannot be undone.", confirmLabel: "Delete permanently", danger: true }))) return;
    deleteButton.disabled = true;
    try {
      const result = await api(`/api/admin/knowledge-documents/${encodeURIComponent(documentId)}`, { method: "DELETE" });
      await refreshKnowledgeDocuments();
      void refreshVectorStore();
      $("#knowledge-documents-status").textContent = result.source_file_removed
        ? `Permanently deleted “${title}” and its source file.`
        : `Deleted “${title}” from the knowledge base, but private-file cleanup failed. Check application logs.`;
    } catch (error) {
      $("#knowledge-documents-status").textContent = error.message;
      deleteButton.disabled = false;
    }
    return;
  }
  if (event.target.closest("[data-close-knowledge-review]")) {
    activeKnowledgeReview = null;
    renderKnowledgeDocuments();
    return;
  }
  const reviewButton = event.target.closest("[data-review-elements]");
  if (reviewButton) {
    const documentId = reviewButton.dataset.reviewElements;
    if (activeKnowledgeReview?.document_id === documentId) {
      activeKnowledgeReview = null;
      renderKnowledgeDocuments();
      return;
    }
    activeKnowledgeReview = { document_id: documentId, status: "loading" };
    renderKnowledgeDocuments();
    try {
      const output = await api(`/api/admin/knowledge-documents/${encodeURIComponent(documentId)}/chunks`);
      if (activeKnowledgeReview?.document_id === documentId) {
        activeKnowledgeReview = { document_id: documentId, output };
        renderKnowledgeDocuments();
      }
    } catch (error) {
      if (activeKnowledgeReview?.document_id === documentId) {
        activeKnowledgeReview = { document_id: documentId, error: error.message };
        renderKnowledgeDocuments();
      }
    }
    return;
  }
  const retryButton = event.target.closest("[data-retry-embedding]");
  if (retryButton) {
    const documentId = retryButton.dataset.retryEmbedding;
    retryButton.disabled = true;
    retryButton.textContent = "Retrying embedding…";
    try {
      const result = await api(`/api/admin/processing/${encodeURIComponent(documentId)}/retry-embedding`, {
        method: "POST",
      });
      await refreshKnowledgeDocuments();
      $("#knowledge-documents-status").textContent = `Embedding recovered · ${formatNumber(result.indexed_chunk_count)} passages indexed`;
    } catch (error) {
      $("#knowledge-documents-status").textContent = error.message;
      retryButton.disabled = false;
      retryButton.textContent = "Retry embedding";
    }
    return;
  }
});

$("#knowledge-documents-list").addEventListener("change", async (event) => {
  const form = event.target.closest(".knowledge-access-form");
  if (form) {
    const roles = [...form.querySelectorAll('input[name="allowed_roles"]:checked')].map((input) => input.value);
    const { value } = event.target;
    const { documentId } = form.dataset;
    form.querySelectorAll("input").forEach((input) => { input.disabled = true; });
    let message = "Saved who can read it.";
    try {
      await api(`/api/admin/knowledge-documents/${encodeURIComponent(documentId)}/access`, {
        method: "PATCH", body: JSON.stringify({allowed_roles: roles}),
      });
      await refreshKnowledgeDocuments();
    } catch (error) {
      message = error.message;
      renderKnowledgeDocuments(); // the boxes go back to what is saved
    }
    $("#knowledge-documents-status").textContent = message;
    $(`.knowledge-access-form[data-document-id="${CSS.escape(documentId)}"] input[value="${CSS.escape(value)}"]`)?.focus();
    return;
  }
  const documentSwitch = event.target.closest("[data-document-switch]");
  if (documentSwitch) {
    const documentId = documentSwitch.dataset.documentSwitch;
    documentSwitch.disabled = true;
    let message = "";
    try {
      await api(`/api/admin/knowledge-documents/${encodeURIComponent(documentId)}`, {
        method: "PATCH", body: JSON.stringify({active: documentSwitch.checked}),
      });
      // Not reloaded: the server lists files that are off last, and the row would jump away from the pointer.
      knowledgeDocuments.find((doc) => doc.document_id === documentId).knowledge_base_active = documentSwitch.checked;
    } catch (error) {
      message = error.message;
    }
    renderKnowledgeDocuments(); // after an error the switch goes back to what is saved
    if (message) $("#knowledge-documents-status").textContent = message;
    $(`[data-document-switch="${CSS.escape(documentId)}"]`)?.focus();
    return;
  }
  const box = event.target.closest("[data-chunk-switch]");
  if (!box || !activeKnowledgeReview?.output) return;
  const { document_id: documentId, output } = activeKnowledgeReview;
  const chunk = output.chunks.find((item) => String(item.chunk_index) === box.dataset.chunkSwitch);
  box.disabled = true;
  try {
    const saved = await api(`/api/admin/knowledge-documents/${encodeURIComponent(documentId)}/chunks/${chunk.chunk_index}`, {
      method: "PUT", body: JSON.stringify({ enabled: box.checked }),
    });
    chunk.enabled = saved.enabled;
  } catch (error) {
    $("#knowledge-documents-status").textContent = error.message;
  }
  // Only this row changes, so chunks someone has opened stay open.
  box.checked = chunk.enabled !== false;
  box.disabled = false;
  box.closest(".knowledge-chunk").classList.toggle("is-off", !box.checked);
  const label = box.closest(".knowledge-output-review")?.querySelector("[data-chunks-off]");
  if (label) label.textContent = chunksOffLabel(output.chunks);
});

$("#parsed-chunk-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const documentId = $("#parsed-document").value;
  const offset = Math.max(0, Number.parseInt($("#parsed-offset").value || "0", 10));
  const focusChunkIndex = Number.parseInt(event.currentTarget.dataset.focusChunk || "", 10);
  const stage = event.currentTarget.dataset.stage || "parser";
  const sourceChunkId = Number.parseInt(event.currentTarget.dataset.sourceChunkId || "", 10);
  delete event.currentTarget.dataset.focusChunk;
  delete event.currentTarget.dataset.stage;
  delete event.currentTarget.dataset.sourceChunkId;
  $("#parsed-chunk-list").innerHTML = '<p class="loading-card">Loading saved parser output…</p>';
  try {
    const sourceChunkParameter = Number.isInteger(sourceChunkId) && sourceChunkId > 0
      ? `&source_chunk_id=${sourceChunkId}` : "";
    const result = await api(`/api/admin/processing/${encodeURIComponent(documentId)}/chunks?offset=${offset}&limit=25&stage=${stage}${sourceChunkParameter}`);
    renderParsedChunks(result.chunks, documentId);
    $("#parsed-chunk-list").insertAdjacentHTML("afterbegin", `<p class="corpus-note">Showing ${result.stage === "parser" ? "saved parser output before embeddings" : "indexed retrieval chunks after embeddings"}.</p>`);
    if (Number.isInteger(focusChunkIndex)) {
      requestAnimationFrame(() => document.getElementById(`document-chunk-${focusChunkIndex}`)?.scrollIntoView({behavior: "smooth", block: "center"}));
    }
  } catch (error) {
    $("#parsed-chunk-list").innerHTML = `<p class="loading-card">${escapeHtml(error.message)}</p>`;
  }
});

$("#ocr-test-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = $("#ocr-test-button");
  button.disabled = true;
  const intent = form.elements.namedItem("intent").value;
  const parserLabel = intent === "document" ? "Docling" : "Docling OCR + configured invoice extraction";
  $("#ocr-test-status").textContent = `Running ${parserLabel}…`;
  try {
    let result = await api("/api/upload-tests", {method:"POST", body:new FormData(form)});
    if (result.status === "processing") {
      const runId = result.run_id;
      const startedAt = Date.now();
      while (result.status === "processing") {
        await new Promise((resolve) => window.setTimeout(resolve, 3000));
        result = await api(`/api/upload-tests/${encodeURIComponent(runId)}`);
        if (result.status === "processing") {
          const elapsedSeconds = Math.floor((Date.now() - startedAt) / 1000);
          const runningLabel = intent === "invoice"
            ? "Docling OCR + configured invoice extraction"
            : "Docling";
          $("#ocr-test-status").textContent = `${runningLabel} is still processing (${formatDuration(elapsedSeconds * 1000)})…`;
        } else if (result.status === "failed") {
          throw new Error(result.error || "Upload Test processing failed");
        }
      }
    }
    $("#ocr-test-status").textContent = `Saved isolated run ${result.run_id}: ${result.page_count} pages, ${result.element_count} parser elements, ${result.table_count} tables. No production document was created.`;
    await loadOcrTestRuns();
    await openOcrTestRun(result.run_id);
    form.reset();
    updateUploadTestParserSettings();
  } catch (error) {
    $("#ocr-test-status").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

$("#ocr-test-runs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-ocr-run-id]");
  if (button) openOcrTestRun(button.dataset.ocrRunId);
});

$("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("#login-error").hidden = true;
  try {
    const user = await api("/api/auth/login", { method: "POST", body: JSON.stringify({ username: $("#username").value, password: $("#password").value }) });
    await loadWorkspace(user);
  } catch (error) {
    $("#login-error").textContent = error.message;
    $("#login-error").hidden = false;
  }
});

$("#logout-button").addEventListener("click", async () => {
  clearExpiredSession();
  await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  $("#workspace").hidden = true;
  $("#login-view").hidden = false;
  $("#login-brand-sidebar").hidden = false;
  $("#user-badge").hidden = true;
  $("#logout-button").hidden = true;
  activeTab = "home";
  syncWorkspaceTabs();
});

async function loadCorpus() {
  try {
    const user = await api("/api/auth/me");
    await loadWorkspace(user);
  } catch (error) {
    if (error.message !== "Sign in to continue") $("#login-error").textContent = error.message;
  }
}

// The fixed pipeline a user sees while waiting. Raw server stages map onto these steps, so the list
// keeps its shape from the first second instead of growing line by line.
const PROGRESS_PHASES = [
  { label: "Choosing the right agent", stages: ["routing"], modes: ["auto"] },
  { label: "Searching your documents in Vietnamese and English",
    stages: ["knowledge_search_planning", "query_translation", "embedding", "database_retrieval", "retrieval_fusion"],
    modes: ["auto", "knowledge"] },
  { label: "Ranking the best passages", stages: ["reranking"], modes: ["auto", "knowledge"] },
  { label: "Querying the sales data", stages: ["sql_ambiguity_check", "sql_planning", "sql_execution"], modes: ["sql"], whenSeen: true },
  { label: "Writing a cited answer", stages: ["answer_generation", "answer_synthesis"], modes: ["auto", "knowledge", "sql"] },
  { label: "Checking every claim against its source", stages: ["claim_verification"], modes: ["auto", "knowledge"] },
];
const PHASE_STATE_TEXT = { done: "done", active: "in progress", failed: "failed", skipped: "skipped", pending: "waiting" };

function progressPhases(progress = [], mode = "auto") {
  const flow = ["auto", "knowledge", "sql"].includes(mode) ? mode : "auto";
  const seen = new Map(progress.map((item) => [item.stage, item.state]));
  const phases = PROGRESS_PHASES.filter((phase) => phase.modes.includes(flow)
    || (phase.whenSeen && phase.stages.some((stage) => seen.has(stage))));
  const reached = phases.map((phase) => phase.stages.filter((stage) => seen.has(stage)).map((stage) => seen.get(stage)));
  const furthest = reached.reduce((last, states, index) => (states.length ? index : last), -1);
  return phases.map((phase, index) => {
    const states = reached[index];
    let state = "pending";
    if (states.includes("failed")) state = "failed";
    else if (index < furthest) state = states.length ? "done" : "skipped";
    else if (index === furthest) state = states.every((value) => value === "completed") ? "done" : "active";
    return { label: phase.label, state };
  });
}

// The visible headline stays steady (the list already shows the step); the live text names the step.
function progressHeadline(phases, note) {
  if (note) return note;
  if (phases.some((phase) => phase.state === "failed")) return "A step failed; finishing what it can";
  if (phases.length && phases.every((phase) => phase.state === "done" || phase.state === "skipped")) return "Finishing the answer";
  return phases.some((phase) => phase.state !== "pending") ? "Working on your answer" : "Sending your question";
}

function progressAnnouncement(phases, note) {
  return phases.find((phase) => phase.state === "active")?.label || progressHeadline(phases, note);
}

function elapsedNote(startedAt) {
  const seconds = Math.max(0, Math.floor((Date.now() - (startedAt || Date.now())) / 1000));
  return `${seconds} s · ${seconds > 25 ? "taking longer than usual" : "usually 10–20 s"}`;
}

// The headline is the only live text; the step list and the per-second clock stay silent for screen readers.
function renderSkeletonAnswer(panel, turn) {
  const phases = progressPhases(turn.progress, turn.mode);
  panel.hidden = false;
  panel.innerHTML = `
    <section class="agent-progress" aria-busy="true">
      <div class="agent-progress-head">
        <strong class="stage-status">${escapeHtml(progressHeadline(phases, turn.note))}</strong>
        <span class="visually-hidden agent-progress-live" role="status">${escapeHtml(progressAnnouncement(phases, turn.note))}</span>
        <span class="agent-progress-time" aria-hidden="true">${escapeHtml(elapsedNote(turn.startedAt))}</span>
        ${turn.abort ? '<button type="button" class="secondary-button agent-progress-stop">Stop</button>' : ""}
      </div>
      <ol class="agent-progress-steps" aria-live="off" aria-label="Answer progress">${renderProgressSteps(phases)}</ol>
    </section>
  `;
}

function renderProgressSteps(phases) {
  return phases.map((phase) => `
    <li class="agent-progress-step is-${phase.state}"${phase.state === "active" ? ' aria-current="step"' : ""}>
      <span class="agent-progress-marker" aria-hidden="true"></span>
      <span class="agent-progress-label">${escapeHtml(phase.label)}<span class="visually-hidden">, ${PHASE_STATE_TEXT[phase.state]}</span></span>
    </li>`).join("");
}

// Steps change state in place, so a finished step's tick animates once rather than on every event.
function updatePendingProgress(turn) {
  const entry = document.querySelector(`[data-turn-id="${turn.id}"]`);
  if (!entry) return;
  const phases = progressPhases(turn.progress, turn.mode);
  const heading = entry.querySelector(".stage-status");
  const steps = entry.querySelector(".agent-progress-steps");
  const live = entry.querySelector(".agent-progress-live");
  if (heading) swapStageText(heading, progressHeadline(phases, turn.note));
  if (live && live.textContent !== progressAnnouncement(phases, turn.note)) live.textContent = progressAnnouncement(phases, turn.note);
  if (!steps) return;
  if (steps.children.length !== phases.length) {
    steps.innerHTML = renderProgressSteps(phases);
    return;
  }
  phases.forEach((phase, index) => {
    const item = steps.children[index];
    const className = `agent-progress-step is-${phase.state}`;
    if (item.className === className) return;
    item.className = className;
    item.toggleAttribute("aria-current", phase.state === "active");
    if (phase.state === "active") item.setAttribute("aria-current", "step");
    const hint = item.querySelector(".visually-hidden");
    if (hint) hint.textContent = `, ${PHASE_STATE_TEXT[phase.state]}`;
  });
}

function updatePendingElapsed(turn) {
  const clock = document.querySelector(`[data-turn-id="${turn.id}"] .agent-progress-time`);
  if (clock) clock.textContent = elapsedNote(turn.startedAt);
}

// Stop ends the wait in the browser; a request the server already accepted may still finish there.
document.addEventListener("click", (event) => {
  const stop = event.target.closest(".agent-progress-stop");
  if (!stop) return;
  const id = stop.closest("[data-turn-id]")?.dataset.turnId;
  const turn = [...sessionTurns, ...generalTurns].find((item) => item.id === id);
  if (!turn?.abort) return;
  turn.stopped = true;
  stop.disabled = true;
  turn.abort.abort(new DOMException("Stopped by the user", "AbortError"));
});

// A withheld or uncovered answer offers the next step: the same question back in the box to narrow it.
document.addEventListener("click", (event) => {
  const button = event.target.closest(".answer-rephrase");
  if (!button) return;
  const id = button.closest("[data-turn-id]")?.dataset.turnId;
  const turn = [...sessionTurns, ...generalTurns].find((item) => item.id === id);
  const inChat = Boolean(button.closest("#general-chat-transcript"));
  const input = inChat ? $("#general-chat-question") : $("#question");
  if (!input) return;
  if (turn?.question) input.value = turn.question;
  if (inChat) resizeGeneralChatComposer();
  input.scrollIntoView({ behavior: "smooth", block: "center" });
  input.focus({ preventScroll: true });
  input.setSelectionRange(input.value.length, input.value.length);
});

$(".agent-grid").addEventListener("click", (event) => {
  const card = event.target.closest("[data-agent-mode]");
  if (card) {
    $("#agent-mode").value = card.dataset.agentMode;
    $("#question").value = card.dataset.agentPrompt;
    $("#ask-form").requestSubmit();
  } else if (event.target.closest("[data-open-report]")) {
    $("#report-agent-form-section").hidden = false;
    $("#report-fold").open = true;
    $("#report-agent-question").focus();
  }
});

function renderSessionTranscript(shouldScroll = false) {
  renderChatTranscript($("#answer-panel"), sessionTurns, shouldScroll);
}

function renderGeneralChatTranscript(shouldScroll = false) {
  renderChatTranscript($("#general-chat-transcript"), generalTurns, shouldScroll);
  $("#general-chat-welcome").hidden = generalTurns.length > 0;
  showChatMemory();
}

// Pointing at a citation marks the sentence of its source passage that best matches the claim.
const citeWords = (text) => text.toLowerCase().normalize("NFC").match(/[\p{L}\p{N}]+/gu) || [];
function citedClaim(ref) {
  let text = "";
  let node = ref.closest(".cite-glue") || ref;
  for (node = node.previousSibling; node && node.nodeName !== "BR" && !node.classList?.contains("cite-glue"); node = node.previousSibling) {
    text = (node.textContent || "") + text;
  }
  return text;
}
function clearCitedSentence(turn) {
  turn.querySelectorAll(".citation.is-cited").forEach((card) => {
    card.classList.remove("is-cited");
    const passage = card.querySelector(":scope > p");
    if (passage?.dataset.plain !== undefined) { passage.innerHTML = passage.dataset.html ?? escapeHtml(passage.dataset.plain); delete passage.dataset.plain; delete passage.dataset.html; }
  });
  turn.querySelectorAll(".cite-ref.is-pointed").forEach((ref) => ref.classList.remove("is-pointed"));
}
function markCitedSentence(ref) {
  const turn = ref.closest(".chat-turn");
  const card = turn?.querySelector(`.citation[data-cite-id="${CSS.escape(ref.dataset.cite)}"]`);
  const passage = card?.querySelector(":scope > p");
  if (!passage || card.closest("[hidden]")) return;
  clearCitedSentence(turn);
  const plain = passage.textContent;
  const sentences = plain.match(/[^.;!?]+[.;!?]*\s*/g) || [plain];
  const claim = new Set(citeWords(citedClaim(ref)));
  let best = 0;
  let bestScore = 0;
  sentences.forEach((sentence, index) => {
    const words = citeWords(sentence);
    const score = words.filter((word) => claim.has(word)).length / Math.sqrt(words.length || 1);
    if (score > bestScore) { bestScore = score; best = index; }
  });
  if (!bestScore) return;
  passage.dataset.plain = plain;
  passage.dataset.html = passage.innerHTML;
  passage.innerHTML = sentences.map((sentence, index) => index === best ? `<mark class="cited-sentence">${escapeHtml(sentence)}</mark>` : escapeHtml(sentence)).join("");
  card.classList.add("is-cited");
  ref.classList.add("is-pointed");
}
for (const [on, off] of [["mouseover", "mouseout"], ["focusin", "focusout"]]) {
  $("#general-chat-transcript").addEventListener(on, (event) => {
    const ref = event.target.closest(".cite-ref");
    if (ref) markCitedSentence(ref);
  });
  $("#general-chat-transcript").addEventListener(off, (event) => {
    const ref = event.target.closest(".cite-ref");
    if (ref && !ref.contains(event.relatedTarget)) clearCitedSentence(ref.closest(".chat-turn"));
  });
}

function renderChatTranscript(root, turns, shouldScroll) {
  root.replaceChildren();
  root.hidden = turns.length === 0;
  for (const turn of turns) {
    const entry = document.createElement("article");
    entry.className = "chat-turn";
    entry.dataset.turnId = turn.id;
    entry.innerHTML = `<div class="chat-turn-question"><span>${escapeHtml(displayName({ auto: "Auto", knowledge: "Knowledge", sql: "Analytics" }, turn.mode))}</span><p>${escapeHtml(turn.question)}</p></div>`;
    const response = document.createElement("div");
    response.className = "answer-panel chat-turn-response";
    entry.append(response);
    root.append(entry);
    if (turn.state === "pending") renderSkeletonAnswer(response, turn);
    else if (turn.state === "stopped") response.innerHTML = '<p class="answer-stopped">You stopped this answer. Ask again whenever you are ready.</p>';
    else if (turn.state === "error") response.innerHTML = turn.errorStatus === 403
      ? `<p class="answer-stopped answer-denied">Bạn không có quyền xem dữ liệu này.</p>`
      : `<p class="error-message" role="alert">${escapeHtml(turn.error)}. Please check service configuration or connection.</p>`;
    else if (turn.result) {
      renderAgentResult(turn.result, response, false);
      if (turn.clarificationResponded) {
        response.querySelectorAll(".clarification-option").forEach((button) => { button.disabled = true; });
      }
      attachFeedback(response, turn);
      // Generation stats: only what this browser measured and what the answer itself carries.
      if (turn.elapsedMs) {
        const sources = (turn.result.citations?.length) || (turn.result.evidence?.length) || 0;
        const stats = document.createElement("p");
        stats.className = "gen-stats";
        stats.textContent = [`Answered in ${(turn.elapsedMs / 1000).toFixed(1)} s`, sources ? `${sources} source${sources === 1 ? "" : "s"} cited` : ""].filter(Boolean).join(" · ");
        response.append(stats);
      }
      if (turn.typeOut) {
        turn.typeOut = false;
        typeOutText(response.querySelector(".answer-text"),
          [...response.querySelectorAll(".citations, .citations .citation")]);
      }
    }
  }
  if (shouldScroll) root.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "start" });
}

$("#new-conversation").addEventListener("click", () => {
  agentConversationId = crypto.randomUUID();
  sessionTurns = [];
  $("#answer-panel").replaceChildren();
  $("#answer-panel").hidden = true;
  $("#question").value = "";
});

let clearedChat = null;
let clearedChatTimer = null;
$("#chat-undo-button").addEventListener("click", () => {
  if (!clearedChat) return;
  ({ id: generalConversationId, turns: generalTurns } = clearedChat);
  clearedChat = null;
  clearTimeout(clearedChatTimer);
  $("#chat-undo").hidden = true;
  renderGeneralChatTranscript();
});
$("#new-general-chat").addEventListener("click", () => {
  if (generalTurns.length && !generalTurns.some((turn) => turn.state === "pending")) {
    clearedChat = { id: generalConversationId, turns: generalTurns };
    $("#chat-undo").hidden = false;
    clearTimeout(clearedChatTimer);
    clearedChatTimer = setTimeout(() => { clearedChat = null; $("#chat-undo").hidden = true; }, 8000);
  }
  generalConversationId = crypto.randomUUID();
  generalTurns = [];
  $("#general-chat-question").value = "";
  resizeGeneralChatComposer();
  renderGeneralChatTranscript();
  $("#general-chat-question").focus();
});

function showChatMemory() {
  const note = chatMemoryNote(generalTurns, $("#general-chat-mode").value, Date.now());
  $("#general-chat-memory").textContent = note;
  $("#general-chat-memory").hidden = !note;
  const usage = contextUsage(generalTurns);
  $("#context-arc").setAttribute("stroke-dasharray", `${Math.min(100, usage.percent)} 100`);
  $("#context-ring").setAttribute("aria-label", `Context used: ${usage.percent}%`);
  $("#context-ring").classList.toggle("is-high", usage.percent >= 80);
  if ($("#context-card").innerHTML !== usage.html) $("#context-card").innerHTML = usage.html;
}
$("#general-chat-mode").addEventListener("change", showChatMemory);
setInterval(showChatMemory, 30_000);

async function sendChatMessage({ question, displayQuestion, requestMetadata, mode, button, input, state, render }) {
  const requestConversationId = state.getId();
  const requestGeneration = sessionGeneration;
  const requestSubject = sessionSubject;
  if (!question) return;
  const turn = { id: crypto.randomUUID(), mode, question: displayQuestion || question, state: "pending", startedAt: Date.now(), abort: new AbortController() };
  state.turns.push(turn);
  state.turns = state.turns.slice(-20);
  input.value = "";
  if (input.id === "general-chat-question") resizeGeneralChatComposer();
  render(true);
  const initialButton = button.innerHTML;
  button.disabled = true;
  if (button.id === "general-chat-send") {
    button.setAttribute("aria-busy", "true");
    button.setAttribute("aria-label", "Sending…");
  } else {
    button.innerHTML = "<span>Working…</span>";
  }
  // Counts silence, not the whole wait: the server sends a sign of life every 15 s while a slow reranker works.
  let timeout;
  const alive = () => {
    clearTimeout(timeout);
    timeout = setTimeout(() => turn.abort?.abort(new DOMException("The request timed out", "TimeoutError")), 135_000);
  };
  alive();
  const ticker = setInterval(() => updatePendingElapsed(turn), 1000);
  try {
    const body = JSON.stringify({
      question, agent_mode: mode, retrieval_method: "dense_rerank",
      conversation_id: requestConversationId,
      ...(requestMetadata ? { metadata: requestMetadata } : {}),
    });
    const signal = turn.abort.signal;
    const showStage = (stage, state) => {
      turn.progress ||= [];
      const step = turn.progress.find((item) => item.stage === stage);
      if (step) step.state = state;
      else turn.progress.push({ stage, state });
      updatePendingProgress(turn);
    };
    let data;
    try {
      data = await askAgentStream(body, signal, showStage, alive);
    } catch (error) {
      if (!error.streamUnavailable) throw error;
      turn.note = "Waiting for the agent to finish";
      updatePendingProgress(turn);
      data = await api("/api/agents/chat", { method: "POST", body, signal });
    }
    if (state.getId() !== requestConversationId || sessionGeneration !== requestGeneration || sessionSubject !== requestSubject) return;
    $("#connection-status").textContent = "Services connected";
    $(".status-dot").classList.add("connected");
    turn.result = { ...data, answer: inQuestionLanguage(data.answer, turn.question) };
    turn.state = "complete";
    turn.elapsedMs = Date.now() - turn.startedAt;
    turn.typeOut = true;
  } catch (error) {
    if (state.getId() !== requestConversationId || sessionGeneration !== requestGeneration || sessionSubject !== requestSubject) return;
    if (turn.stopped) turn.state = "stopped";
    else {
      turn.error = error.name === "TimeoutError" ? "The request timed out. No answer was received; try again or choose a specialist" : error.message;
      turn.errorStatus = error.status;
      turn.state = "error";
    }
  } finally {
    clearTimeout(timeout);
    clearInterval(ticker);
    turn.abort = null;
    button.disabled = false;
    if (button.id === "general-chat-send") {
      button.removeAttribute("aria-busy");
      button.setAttribute("aria-label", "Send message");
    } else button.innerHTML = initialButton;
    if (state.turns.includes(turn)) render(false);
    // A reply that arrived after the conversation was reset stays pending and is never announced.
    if (state.turns.includes(turn) && turn.state !== "pending") announceTurn(turn);
  }
}

// One short status line per answer (the panel itself is not a live region, so sources are not read out in bulk).
function announceTurn(turn) {
  const announcer = $("#answer-announcer");
  if (!announcer) return;
  const entry = document.querySelector(`[data-turn-id="${turn.id}"]`);
  const outcome = entry?.querySelector(".answer-verified, .answer-status")?.textContent;
  const sources = entry?.querySelectorAll(".citation").length || 0;
  announcer.textContent = turn.state === "stopped" ? "Answer stopped"
    : turn.state === "error" ? (turn.errorStatus === 403 ? "Bạn không có quyền xem dữ liệu này." : "The answer could not be completed")
      : `Answer ready${outcome ? `. ${outcome}` : ""}${sources ? `. ${sources} source${sources === 1 ? "" : "s"}` : ""}`;
}

// Enter sends, as in a chat; Shift + Enter keeps a new line, and IME composition is left alone.
$("#question").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  if (!$("#ask-button").disabled) $("#ask-form").requestSubmit();
});

$("#ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  return sendChatMessage({
    question: $("#question").value.trim(), mode: $("#agent-mode").value,
    button: $("#ask-button"), input: $("#question"),
    state: { getId: () => agentConversationId, get turns() { return sessionTurns; }, set turns(value) { sessionTurns = value; } }, render: renderSessionTranscript,
  });
});

$("#general-chat-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("#general-chat-question");
  sendChatMessage({
    question: input.value.trim(), mode: $("#general-chat-mode").value, button: $("#general-chat-send"), input,
    state: { getId: () => generalConversationId, get turns() { return generalTurns; }, set turns(value) { generalTurns = value; } },
    render: renderGeneralChatTranscript,
  });
});

$("#general-chat-transcript").addEventListener("click", (event) => {
  const button = event.target.closest("[data-clarification-choice-index]");
  if (!button || button.disabled) return;
  const entry = button.closest("[data-turn-id]");
  const clarificationTurn = generalTurns.find((turn) => turn.id === entry?.dataset.turnId);
  const options = clarificationTurn?.result?.metadata?.clarification_options
    || clarificationTurn?.result?.clarification_options;
  const index = Number(button.dataset.clarificationChoiceIndex);
  if (!clarificationTurn || !Array.isArray(options) || !Number.isInteger(index)
      || index < 0 || index >= options.length || typeof options[index] !== "string") return;
  const clarificationQuestion = clarificationTurn.result?.metadata?.clarification_question
    || clarificationTurn.result?.clarification_question || clarificationTurn.question;
  clarificationTurn.clarificationResponded = true;
  sendChatMessage({
    question: options[index], displayQuestion: options[index],
    requestMetadata: { clarification_choice: { question: clarificationQuestion, index } },
    mode: clarificationTurn.mode, button: $("#general-chat-send"), input: $("#general-chat-question"),
    state: { getId: () => generalConversationId, get turns() { return generalTurns; }, set turns(value) { generalTurns = value; } },
    render: renderGeneralChatTranscript,
  });
});

function resizeGeneralChatComposer() {
  const input = $("#general-chat-question");
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 180)}px`;
}

$("#general-chat-question").addEventListener("input", resizeGeneralChatComposer);

$("#general-chat-question").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    $("#general-chat-form").requestSubmit();
  }
});

$("#report-agent-form").addEventListener("submit", (event) => {
  event.preventDefault();
  void window.reportWorkspace.generate($("#report-agent-question").value.trim());
});
$("#monitoring-refresh").addEventListener("click", refreshAgentMonitoring);

function updateUploadRoleSelection() {
  const selectedRoles = [...$("#upload-role-options").querySelectorAll('input[name="allowed_roles"]:checked')]
    .filter((input) => input.value !== "admin");  // administrators can always read, so they are not counted
  const summary = $("#upload-role-selection");
  summary.textContent = selectedRoles.length ? "" : "Only administrators can read it until you pick a role.";
}

const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;
const SUPPORTED_UPLOAD_EXTENSIONS = new Set(DOCUMENT_UPLOAD_EXTENSIONS);
const INVOICE_UPLOAD_EXTENSIONS = new Set([".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"]);

function validateUploadFile(file, invoiceMode = false) {
  if (!file) return "Choose a document to upload.";
  const extension = "." + file.name.split(".").pop().toLocaleLowerCase();
  const supported = invoiceMode ? INVOICE_UPLOAD_EXTENSIONS : SUPPORTED_UPLOAD_EXTENSIONS;
  if (!supported.has(extension)) return invoiceMode
    ? "Invoice extraction supports PDF, PNG, JPG and TIF files."
    : "Choose a supported PDF, Office document, spreadsheet, text file or image.";
  if (file.size > MAX_UPLOAD_BYTES) return "The file is larger than the 50 MiB upload limit.";
  return "";
}

function updateQuickPdfButton() {
  const file = $("#upload-file").files[0];
  $("#quick-pdf-button").hidden = !hasPermission(currentUser, "classify_documents") || !/\.pdf$/i.test(file?.name || "");
}

$("#invoice-upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const generation = sessionGeneration;
  const form = event.currentTarget;
  const file = $("#invoice-upload-file").files[0];
  const status = $("#invoice-upload-status");
  const fileError = validateUploadFile(file, true);
  if (fileError) { status.textContent = fileError; return; }
  const body = new FormData();
  body.append("file", file);
  body.append("model_provider", $("#invoice-model").value);
  const controls = [...form.querySelectorAll("input, select, button")];
  controls.forEach((control) => { control.disabled = true; });
  const startedAt = Date.now();
  status.textContent = "Uploading invoice and running OCR and extraction. Keep this tab open.";
  let result;
  try {
    result = await api("/api/invoices/upload", { method: "POST", body, headers: {} });
    while (generation === sessionGeneration && result.processing_status === "processing") {
      status.textContent = `Invoice ${result.invoice_id} is running OCR and extraction (${formatDuration(Date.now() - startedAt)}).`;
      await new Promise((resolve) => window.setTimeout(resolve, 3000));
      result = await api(`/api/invoices/${encodeURIComponent(result.invoice_id)}`);
    }
    if (generation !== sessionGeneration) return;
    status.textContent = result.processing_status === "failed"
      ? `Invoice ${result.invoice_id} was saved, but extraction failed: ${result.error_message || "check backend logs"}`
      : `Invoice ${result.invoice_id} saved for review. Model: ${result.extraction_model || "unknown"}.`;
    if (result.processing_status !== "failed") form.reset();
    await refreshInvoiceReview(result.invoice_id);
  } catch (error) {
    if (generation !== sessionGeneration) return;
    status.textContent = result?.invoice_id
      ? `Invoice ${result.invoice_id} was saved, but the page could not refresh: ${error.message}`
      : `Invoice upload failed: ${error.message}`;
  } finally {
    controls.forEach((control) => { control.disabled = false; });
  }
});

$("#upload-file").addEventListener("change", (event) => {
  const file = event.currentTarget.files[0];
  const title = $("#upload-title");
  if (file && title.dataset.userEdited !== "true") {
    title.value = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
  }
  const error = validateUploadFile(file);
  $("#upload-file-info").textContent = error || file.name + " · " + (file.size / 1024 / 1024).toFixed(1) + " MiB";
  $("#upload-file-info").setAttribute("role", error ? "alert" : "status");
  updateQuickPdfButton();
});

const uploadDropzone = $("#upload-dropzone");
uploadDropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
  if ($("#upload-form").getAttribute("aria-busy") === "true") return;
  uploadDropzone.classList.add("is-dragging");
});
uploadDropzone.addEventListener("dragleave", (event) => {
  if (!event.relatedTarget || !uploadDropzone.contains(event.relatedTarget)) {
    uploadDropzone.classList.remove("is-dragging");
  }
});
uploadDropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  uploadDropzone.classList.remove("is-dragging");
  if ($("#upload-form").getAttribute("aria-busy") === "true") return;
  const files = event.dataTransfer?.files;
  if (!files?.length) return;
  if (files.length !== 1) {
    $("#upload-file").value = "";
    updateQuickPdfButton();
    $("#upload-file-info").textContent = "Upload one file at a time.";
    $("#upload-file-info").setAttribute("role", "alert");
    return;
  }
  const input = $("#upload-file");
  input.files = files;
  input.dispatchEvent(new Event("change", { bubbles: true }));
});

$("#upload-title").addEventListener("input", (event) => {
  event.currentTarget.dataset.userEdited = "true";
});

function pdfJobProgress(job) {
  if (job.page_count === 1) {
    return job.processing_status === "failed" ? "Processing failed" : job.pages_processed ? "Finalizing" : "Reading the file";
  }
  const progress = `${formatNumber(job.pages_processed)} of ${formatNumber(job.page_count)} pages saved`;
  if (job.processing_status === "failed") {
    return job.pages_processed === job.page_count
      ? `${progress} · Finalizing failed`
      : `${progress} · Stopped in the batch starting at page ${formatNumber(job.failed_page ?? job.pages_processed + 1)}`;
  }
  return job.pages_processed === job.page_count ? `${progress} · Finalizing` : progress;
}

async function refreshPdfJobs() {
  window.clearTimeout(pdfJobsTimer);
  const request = ++pdfJobsRequest;
  const generation = sessionGeneration;
  const list = $("#pdf-job-list");
  const section = $("#pdf-jobs");
  const active = () => generation === sessionGeneration && request === pdfJobsRequest;
  try {
    const { documents } = await api("/api/documents/pdf-jobs");
    if (!active()) return;
    section.hidden = documents.length === 0 && !$("#pdf-jobs-status").textContent;
    list.innerHTML = documents.map((job) => `<li>
      <strong>${escapeHtml(job.title)}</strong> · ${pdfJobProgress(job)}
      ${job.processing_status === "failed"
        ? `<button class="secondary-button" type="button" data-retry-pdf="${escapeHtml(job.document_id)}">Retry processing</button>`
        : ""}
      ${job.processing_status === "failed" || job.pages_processed < job.page_count
        ? `<button class="secondary-button" type="button" data-stop-pdf="${escapeHtml(job.document_id)}" data-title="${escapeHtml(job.title)}">${job.processing_status === "failed" ? "Delete" : "Stop"}</button>`
        : ""}
    </li>`).join("");
    if (documents.some((job) => job.processing_status === "processing")) {
      pdfJobsTimer = window.setTimeout(() => {
        if (active()) void refreshPdfJobs();
      }, 3000);
    }
  } catch (error) {
    if (!active()) return;
    section.hidden = false;
    $("#pdf-jobs-status").textContent = `Could not load PDF progress: ${error.message}`;
  }
}

const stoppedPdfJobs = new Set();
const stoppedPdfError = () => new Error("Stopped. The file was deleted and nothing was added to the knowledge base.");

async function waitForPdfJob(job, onProgress = () => {}, quickPdf = false) {
  const url = `/api/documents/pdf-jobs/${encodeURIComponent(job.document_id)}`;
  const generation = sessionGeneration;
  let hasPreview = false;
  let parsedAt = null;
  while (job.processing_status === "processing" || (quickPdf && job.processing_status === "parsed")) {
    if (job.processing_status === "parsed") {
      parsedAt ??= Date.now();
      if (Date.now() - parsedAt >= 30_000) break;
    }
    onProgress(job);
    hasPreview ||= Boolean(job.preview_chunks?.length);
    await new Promise((resolve) => window.setTimeout(resolve, quickPdf ? 1000 : 3000));
    if (generation !== sessionGeneration) throw new Error("Session changed during PDF processing.");
    if (stoppedPdfJobs.has(job.document_id)) throw stoppedPdfError();
    try {
      job = await api(url + (quickPdf && !hasPreview ? "?include_preview=true" : ""));
    } catch (error) {
      throw error.status === 404 ? stoppedPdfError() : error; // stopped here or in another tab
    }
    if (generation !== sessionGeneration) throw new Error("Session changed during PDF processing.");
  }
  return job;
}

function renderQuickPdfChunks(chunks, append = false) {
  const list = $("#quick-pdf-chunks");
  if (!append) list.replaceChildren();
  for (const chunk of chunks) {
    const item = document.createElement("li");
    item.textContent = `Page ${chunk.page_number} · ${chunk.text}`;
    list.append(item);
  }
  $("#quick-pdf-preview").hidden = list.childElementCount === 0;
}

async function loadQuickPdfChunks(documentId, offset = 0) {
  const generation = sessionGeneration;
  const result = await api(`/api/documents/pdf-jobs/${encodeURIComponent(documentId)}/chunks?offset=${offset}`);
  if (generation !== sessionGeneration) return;
  $("#quick-pdf-heading").textContent = "Text chunks";
  renderQuickPdfChunks(result.chunks, offset > 0);
  const more = $("#quick-pdf-more");
  more.hidden = result.next_offset === null;
  more.dataset.documentId = documentId;
  more.dataset.offset = result.next_offset;
}

$("#quick-pdf-more").addEventListener("click", async (event) => {
  const more = event.currentTarget;
  const generation = sessionGeneration;
  more.disabled = true;
  try {
    await loadQuickPdfChunks(more.dataset.documentId, Number(more.dataset.offset));
  } catch (error) {
    if (generation === sessionGeneration) $("#upload-status").textContent = error.message;
  } finally {
    more.disabled = false;
  }
});

$("#pdf-job-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-stop-pdf]");
  if (!button) return;
  const id = button.dataset.stopPdf;
  const label = button.textContent;
  if (!window.confirm(`${label} "${button.dataset.title}"? The file and its saved pages will be deleted.`)) return;
  button.disabled = true;
  const status = $("#pdf-jobs-status");
  const generation = sessionGeneration;
  try {
    await api(`/api/documents/pdf-jobs/${encodeURIComponent(id)}`, { method: "DELETE" });
    stoppedPdfJobs.add(id);
    if (generation === sessionGeneration) status.textContent = `"${button.dataset.title}" was ${label === "Stop" ? "stopped and deleted" : "deleted"}.`;
  } catch (error) {
    if (generation === sessionGeneration) status.textContent = error.message;
  }
  if (generation === sessionGeneration) void refreshPdfJobs();
});

$("#pdf-job-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-retry-pdf]");
  if (!button) return;
  button.disabled = true;
  const status = $("#pdf-jobs-status");
  const generation = sessionGeneration;
  try {
    const job = await api(`/api/documents/pdf-jobs/${encodeURIComponent(button.dataset.retryPdf)}/retry`, { method: "POST" });
    if (generation !== sessionGeneration) return;
    void refreshPdfJobs();
    const result = await waitForPdfJob(job);
    if (generation !== sessionGeneration) return;
    status.textContent = result.processing_status === "failed"
      ? `Document ${result.document_id} · ${pdfJobProgress(result)}`
      : `Document ${result.document_id} · ${result.searchable ? "Indexed for document Q&A" : "Parser output saved"}`;
    await refreshPdfJobs();
    if (result.processing_status !== "failed" && (hasPermission(currentUser, "manage_knowledge") || hasPermission(currentUser, "list_processing_documents"))) {
      void refreshKnowledgeDocuments().catch(() => {});
    }
  } catch (error) {
    if (generation !== sessionGeneration) return;
    status.textContent = error.message;
    void refreshPdfJobs();
  }
});

$("#knowledge-documents-list").addEventListener("click", (event) => {
  if (!event.target.closest("[data-open-pdf-jobs]")) return;
  configDialog.close();
  selectWorkspaceTab("upload");
  $("#pdf-jobs").scrollIntoView({ block: "nearest" });
});

$("#upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const generation = sessionGeneration;
  const form = event.currentTarget;
  const quickPdf = event.submitter?.dataset.uploadMode === "quick-pdf";
  const parserHandoff = quickPdf || event.submitter?.dataset.uploadMode === "parser-handoff";
  const file = $("#upload-file").files[0];
  const roles = [...form.querySelectorAll('input[name="allowed_roles"]:checked')].map((input) => input.value);
  const fileError = validateUploadFile(file);
  const canClassify = hasPermission(currentUser, "classify_documents");
  if (fileError || !canClassify || !roles.length) {
    const status = $("#upload-status");
    $("#upload-status-wrap").hidden = false;
    $("#upload-progress").hidden = true;
    status.dataset.state = "error";
    status.textContent = fileError || (!canClassify
      ? "Document classification permission is required to assign access roles."
      : "Select at least one role authorized to retrieve this document.");
    return;
  }
  const body = new FormData();
  body.append("file", file);
  for (const name of ["title"]) {
    const value = form.elements[name].value.trim();
    if (value) body.append(name, value);
  }
  body.append("document_type", "knowledge_document");
  body.append("domain", "general_knowledge");
  roles.forEach((role) => body.append("allowed_roles", role));
  const controls = [...form.querySelectorAll("input, select, textarea, button")];
  const controlsWereDisabled = controls.map((control) => control.disabled);
  controls.forEach((control) => { control.disabled = true; });
  form.setAttribute("aria-busy", "true");
  const status = $("#upload-status");
  const progress = $("#upload-progress");
  const elapsedLabel = $("#upload-elapsed");
  $("#quick-pdf-preview").hidden = true;
  $("#quick-pdf-chunks").replaceChildren();
  $("#quick-pdf-heading").textContent = "First chunks";
  $("#quick-pdf-more").hidden = true;
  $("#upload-status-wrap").hidden = false;
  progress.hidden = false;
  elapsedLabel.hidden = false;
  const processingStartedAt = Date.now();
  const updateProcessingTime = () => {
    const elapsedSeconds = Math.floor((Date.now() - processingStartedAt) / 1000);
    elapsedLabel.textContent = "Elapsed: " + (elapsedSeconds < 60
      ? `${elapsedSeconds}s`
      : `${Math.floor(elapsedSeconds / 60)}m ${String(elapsedSeconds % 60).padStart(2, "0")}s`);
  };
  status.dataset.state = "processing";
  status.textContent = quickPdf
    ? "Preparing text chunks from the PDF."
    : parserHandoff
    ? "Uploading, extracting and saving parser output. Chunking and indexing run downstream. Keep this tab open."
    : "Uploading, extracting text/OCR, chunking and indexing. Keep this tab open.";
  updateProcessingTime();
  const processingTimer = window.setInterval(updateProcessingTime, 1000);
  let result;
  try {
    const endpoint = quickPdf ? "/api/documents/quick-pdf"
      : parserHandoff ? "/api/documents/parser-handoff" : "/api/documents/upload";
    result = await uploadFile(endpoint, body);
    if (generation !== sessionGeneration) return;
    if (result.processing_status === "processing") {
      void refreshPdfJobs();
      result = await waitForPdfJob(result, (job) => {
        status.textContent = `Document ${job.document_id} · ${pdfJobProgress(job)}. You can return to Upload to check progress.`;
        if (quickPdf && job.preview_chunks?.length) {
          renderQuickPdfChunks(job.preview_chunks);
        }
      }, quickPdf);
      if (result.processing_status === "failed") {
        throw new Error(`Document ${result.document_id} · ${pdfJobProgress(result)}. Use Retry processing to continue from the saved pages.`);
      }
    }
    const referenceStatus = quickPdf
      ? " Text preview for document processing."
      : parserHandoff
      ? " Parser output is saved in public for the chunking worker; this document is not searchable yet."
      : " Indexed for document Q&A.";
    const pageSummary = result.page_count ? `${formatNumber(result.page_count)} pages` : "File processed";
    const extractionSummary = quickPdf && result.processing_status === "chunked"
      ? "Text chunks ready"
      : parserHandoff
      ? `${formatNumber(result.element_count)} parser elements · ${formatNumber(result.table_count)} tables · queued for chunking`
      : `${formatNumber(result.parser_chunk_count)} parser passages · ${formatNumber(result.indexed_chunk_count)} indexed passages · ${formatNumber(result.ocr_chunk_count)} OCR passages · ${formatNumber(result.table_count)} tables`;
    const uploadedTitle = form.elements.title.value || file.name;
    status.dataset.state = "success";
    progress.hidden = true;
    elapsedLabel.hidden = true;
    status.textContent = `Processed ${result.document_id}; status: ${result.processing_status}; ${pageSummary}; ${extractionSummary}.${referenceStatus}`;
    form.reset();
    $("#upload-title").dataset.userEdited = "false";
    updateUploadRoleSelection();
    updateQuickPdfButton();
      $("#upload-file-info").textContent = "Choose one file. Scanned PDFs and images use OCR; Admins can review extracted text and tables in Document Processing.";
    $("#upload-file-info").setAttribute("role", "status");
    if (quickPdf) {
      if (result.processing_status === "chunked") await loadQuickPdfChunks(result.document_id);
      return;
    }
    try {
      if (hasPermission(currentUser, "manage_knowledge") || hasPermission(currentUser, "list_processing_documents")) await refreshKnowledgeDocuments();
    } catch (error) {
      status.dataset.state = "warning";
      status.textContent = `The file was processed successfully as ${result.document_id}, but the admin document list could not refresh: ${error.message}`;
    }
    const parsedDocument = $("#parsed-document");
    if (hasPermission(currentUser, "process_documents")) {
      const processingStatus = $("#processing-upload-status");
      processingStatus.dataset.state = status.dataset.state || "success";
      processingStatus.textContent = status.textContent;
      processingStatus.hidden = false;
      if (![...parsedDocument.options].some((option) => option.value === result.document_id)) {
        parsedDocument.add(new Option(`${uploadedTitle} · ${result.processing_status}`, result.document_id));
      }
      parsedDocument.value = result.document_id;
      selectWorkspaceTab("processing");
      $("#parsed-chunk-form").requestSubmit();
    } else {
      selectWorkspaceTab("upload");
    }
  } catch (error) {
    if (generation !== sessionGeneration) return;
    progress.hidden = true;
    elapsedLabel.hidden = true;
    status.dataset.state = result ? "warning" : "error";
    status.textContent = result?.processing_status === "failed" || stoppedPdfJobs.has(result?.document_id)
      ? error.message
      : result?.processing_status === "processing"
      ? `The PDF was saved as ${result.document_id}. Check PDF processing for its current status.`
      : result
      ? `The file was processed successfully as ${result.document_id}, but the workspace could not refresh: ${error.message}`
      : error.message;
  } finally {
    window.clearInterval(processingTimer);
    controls.forEach((control, index) => { control.disabled = controlsWereDisabled[index]; });
    form.removeAttribute("aria-busy");
  }
});

// Saved dashboards are sandboxed documents that cannot see the page theme, so the theme is stamped into their markup.
window.themedDoc = html => html.replace("<html ", `<html data-embed="1"${document.documentElement.getAttribute("data-theme") === "dark" ? ' data-theme="dark"' : ""} `);
function restyleDashboardFrames() {
  for (const id of ["home-overview-preview", "dw-preview"]) {
    const frame = document.getElementById(id);
    if (frame && frame._raw && frame.getAttribute("srcdoc") !== null) frame.srcdoc = window.themedDoc(frame._raw);
  }
}

// Dashboard frames grow to their document's height, so the page scrolls rather than a box inside it.
// sandbox="allow-same-origin" lets the page read that height; scripts stay blocked by the sandbox and the document's CSP.
function fitDashboardFrame(frame) {
  const doc = frame.contentDocument;
  if (!doc || !doc.documentElement) return;
  // A frame loaded while hidden measures 0; keep the CSS height until it is shown and its window resizes.
  const fit = () => { const height = doc.documentElement.offsetHeight; if (height) frame.style.height = `${Math.ceil(height)}px`; };
  fit();
  doc.addEventListener("toggle", fit, true); // a "Source observations" block opened inside the frame
  frame.contentWindow?.addEventListener("resize", fit);
  doc.fonts?.ready.then(fit);
}
for (const id of ["home-overview-preview", "dw-preview"]) document.getElementById(id)?.addEventListener("load", event => fitDashboardFrame(event.currentTarget));

function themeGlass(apply) {
  const glass = document.createElement("div");
  glass.className = "theme-glass";
  glass.setAttribute("aria-hidden", "true");
  document.body.append(glass);
  glass.getBoundingClientRect(); // commit the clear state so the frost fades in
  glass.classList.add("in");
  // Timers, not animation events, drive the steps so the theme always changes and the pane is always removed.
  setTimeout(() => { apply(); glass.classList.replace("in", "out"); }, 300);
  setTimeout(() => glass.remove(), 900);
}

function setupThemeToggle() {
  const button = $("#theme-toggle");
  if (!button) return;
  button.addEventListener("click", () => {
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const nextTheme = isDark ? "light" : "dark";
    const apply = () => {
      if (nextTheme === "dark") {
        document.documentElement.setAttribute("data-theme", "dark");
      } else {
        document.documentElement.removeAttribute("data-theme");
      }
      restyleDashboardFrames();
    };
    // A pane of frosted glass fades in, the theme swaps behind it, and the glass clears (liquid-glass style).
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches && document.body.animate) themeGlass(apply);
    else apply();
    try {
      localStorage.setItem("app_theme", nextTheme);
    } catch {}
  });
}

setupThemeToggle();
loadCorpus();

// Confirmations use the app's own dialog instead of the browser's "localhost says" box.
function confirmDialog({ title, message, confirmLabel = "Confirm", danger = false }) {
  const dialog = $("#app-dialog");
  $("#app-dialog-title").textContent = title;
  $("#app-dialog-message").textContent = message;
  const confirm = $("#app-dialog-confirm");
  confirm.textContent = confirmLabel;
  confirm.className = danger ? "danger-button" : "primary-button";
  dialog.returnValue = "";
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "confirm"), { once: true });
    dialog.showModal();
    // A destructive choice never sits under the default focus.
    (danger ? dialog.querySelector('[value="cancel"]') : confirm).focus();
  });
}
$("#app-dialog").addEventListener("click", (event) => {
  if (event.target === event.currentTarget) event.currentTarget.close("cancel");
});

// Sidebar width: drag the edge (or use arrow keys on it); double-click resets. Kept per browser.
const SIDEBAR_WIDTH = { min: 220, max: 420, default: 272 };
function setSidebarWidth(width, save = false) {
  const value = Math.round(Math.min(SIDEBAR_WIDTH.max, Math.max(SIDEBAR_WIDTH.min, width)));
  $("#workspace").style.setProperty("--sidebar-w", `${value}px`);
  $("#sidebar-resizer").setAttribute("aria-valuenow", String(value));
  if (save) try { localStorage.setItem("sidebar_width", String(value)); } catch {}
  return value;
}
try { setSidebarWidth(Number(localStorage.getItem("sidebar_width")) || SIDEBAR_WIDTH.default); } catch { setSidebarWidth(SIDEBAR_WIDTH.default); }
$("#sidebar-resizer").setAttribute("aria-valuemin", String(SIDEBAR_WIDTH.min));
$("#sidebar-resizer").setAttribute("aria-valuemax", String(SIDEBAR_WIDTH.max));
$("#sidebar-resizer").addEventListener("pointerdown", (event) => {
  if ($("#workspace").classList.contains("sidebar-collapsed")) return;
  event.preventDefault();
  const handle = event.currentTarget;
  handle.setPointerCapture(event.pointerId);
  $("#workspace").classList.add("is-resizing");
  const move = (e) => setSidebarWidth(e.clientX - $("#workspace").getBoundingClientRect().left);
  const stop = (e) => {
    handle.removeEventListener("pointermove", move);
    $("#workspace").classList.remove("is-resizing");
    setSidebarWidth(e.clientX - $("#workspace").getBoundingClientRect().left, true);
  };
  handle.addEventListener("pointermove", move);
  handle.addEventListener("pointerup", stop, { once: true });
  handle.addEventListener("pointercancel", stop, { once: true });
});
$("#sidebar-resizer").addEventListener("dblclick", () => setSidebarWidth(SIDEBAR_WIDTH.default, true));
$("#sidebar-resizer").addEventListener("keydown", (event) => {
  const step = event.shiftKey ? 40 : 12;
  const now = Number($("#sidebar-resizer").getAttribute("aria-valuenow"));
  const next = { ArrowLeft: now - step, ArrowRight: now + step, Home: SIDEBAR_WIDTH.min, End: SIDEBAR_WIDTH.max }[event.key];
  if (next === undefined) return;
  event.preventDefault();
  setSidebarWidth(next, true);
});

// Keep this preference local to the browser; storage may be disabled.
function setSidebarCollapsed(collapsed) {
  $("#workspace").classList.toggle("sidebar-collapsed", collapsed);
  const toggle = $("#sidebar-toggle");
  toggle.setAttribute("aria-expanded", String(!collapsed));
  toggle.setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
  toggle.title = collapsed ? "Expand sidebar" : "Collapse sidebar";
  toggle.firstElementChild.textContent = collapsed ? "›" : "‹";
}
try { setSidebarCollapsed(localStorage.getItem("sidebar_collapsed") === "true"); } catch {}
$("#sidebar-toggle").addEventListener("click", () => {
  const collapsed = !$("#workspace").classList.contains("sidebar-collapsed");
  setSidebarCollapsed(collapsed);
  try { localStorage.setItem("sidebar_collapsed", String(collapsed)); } catch {}
});

// Text Reveal (21st.dev): the sign-in and welcome headings rise word by word once. Plain text stays readable for
// screen readers through aria-label; skipped for reduced motion.
(() => {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  document.querySelectorAll(".login-card h1, #general-chat-welcome h3").forEach((heading) => {
    const text = heading.textContent.trim();
    if (!text || heading.children.length) return;
    heading.setAttribute("aria-label", text);
    heading.textContent = "";
    text.split(/\s+/).forEach((word, index, words) => {
      const span = document.createElement("span");
      span.className = "reveal-word";
      span.setAttribute("aria-hidden", "true");
      span.style.animationDelay = `${index * 60}ms`;
      span.textContent = word;
      heading.append(span, index < words.length - 1 ? " " : "");
    });
  });
})();

// AI Prompt Composer (21st.dev, hellocloud.webdev): the "Route to" select becomes a 38 px pill whose menu lists the
// other routes first and the current one last with a check, like the composer's mode menu; the native select stays
// as the form value. The send button turns dark once there is text to send.
(() => {
  const select = document.getElementById("general-chat-mode");
  const input = document.getElementById("general-chat-question");
  const send = document.getElementById("general-chat-send");
  if (!select || !input || !send) return;
  const label = select.closest("label");
  const wrap = document.createElement("div");
  wrap.className = "route-pill-wrap";
  wrap.innerHTML = `<button type="button" class="route-pill" aria-haspopup="menu" aria-expanded="false"><span class="route-pill-text"></span><svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M4 6L8 10L12 6" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/></svg></button><div class="route-menu" role="menu" hidden></div>`;
  label.after(wrap);
  label.classList.add("visually-hidden");
  const pill = wrap.querySelector(".route-pill");
  const menu = wrap.querySelector(".route-menu");
  const text = () => select.options[select.selectedIndex]?.textContent || "";
  const sync = () => { wrap.querySelector(".route-pill-text").textContent = text(); pill.setAttribute("aria-label", `Route to: ${text()}`); };
  const close = () => { menu.hidden = true; pill.setAttribute("aria-expanded", "false"); pill.classList.remove("is-open"); };
  const open = () => {
    const options = [...select.options].filter((option) => !option.hidden);
    const ordered = [...options.filter((option) => !option.selected), ...options.filter((option) => option.selected)];
    menu.innerHTML = ordered.map((option) => `<button type="button" role="menuitemradio" aria-checked="${option.selected}" data-value="${escapeHtml(option.value)}"${option.disabled ? ` disabled aria-disabled="true" title="${escapeHtml(option.title)}"` : ""}><span>${escapeHtml(option.textContent)}</span>${option.selected ? '<svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M3.2 8.5L6.5 11.8L13 4.5" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/></svg>' : ""}</button>`).join("");
    menu.hidden = false;
    pill.setAttribute("aria-expanded", "true");
    pill.classList.add("is-open");
    menu.querySelector('[aria-checked="true"]')?.focus();
  };
  pill.addEventListener("click", (event) => { event.stopPropagation(); menu.hidden ? open() : close(); });
  menu.addEventListener("click", (event) => {
    const item = event.target.closest("[data-value]");
    if (!item || item.disabled) return;
    event.stopPropagation();
    select.value = item.dataset.value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    sync();
    close();
    pill.focus();
  });
  menu.addEventListener("keydown", (event) => {
    const items = [...menu.querySelectorAll("[data-value]:not(:disabled)")];
    const at = items.indexOf(document.activeElement);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") { event.preventDefault(); items[(at + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]?.focus(); }
    if (event.key === "Escape") { event.preventDefault(); close(); pill.focus(); }
  });
  document.addEventListener("click", (event) => { if (!wrap.contains(event.target)) close(); });
  select.addEventListener("change", sync);
  const ready = () => send.classList.toggle("is-ready", input.value.trim().length > 0);
  input.addEventListener("input", ready);
  new MutationObserver(ready).observe(send, { attributes: true, attributeFilter: ["disabled"] });
  document.getElementById("general-chat-form")?.addEventListener("submit", () => setTimeout(ready));
  sync();
  ready();
})();

// Prompt Input with Actions: a picture whose words go into the box, Clear, a length counter that shows near the limit,
// "/" to focus the box, and Esc to leave it. Nothing here sends anything by itself.
(() => {
  const form = document.getElementById("general-chat-form");
  const input = document.getElementById("general-chat-question");
  const pillWrap = form?.querySelector(".route-pill-wrap");
  if (!form || !input || !pillWrap) return;
  const icon = (d) => `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
  const bar = document.createElement("div");
  bar.className = "composer-actions";
  bar.innerHTML = `<button type="button" class="composer-action composer-picture" title="Read a picture into the question. It is sent to Groq.">${icon('<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m4 18 5.5-5.5 3.5 3.5 3-3 5 5"/>')}<span>Picture</span></button><input type="file" accept="image/*" aria-label="Picture to read" hidden>
    <button type="button" class="composer-action composer-clear" aria-label="Clear message" hidden>${icon('<path d="M18 6 6 18M6 6l12 12"/>')}<span>Clear</span></button>
    <span class="composer-count" aria-live="off" hidden></span>`;
  pillWrap.before(bar);
  const clear = bar.querySelector(".composer-clear");
  const count = bar.querySelector(".composer-count");
  const update = () => {
    const length = input.value.length, limit = Number(input.maxLength) || 2000;
    clear.hidden = length === 0;
    count.hidden = length < limit * 0.8;
    count.textContent = `${length}/${limit}`;
  };
  const picture = bar.querySelector(".composer-picture");
  const pictureFile = bar.querySelector('input[type="file"]');
  const readPicture = async (file) => {
    if (!file || picture.disabled) return;
    const label = picture.querySelector("span");
    const generation = sessionGeneration;
    const tell = (message, kind) => { toast(message, kind); $("#answer-announcer").textContent = message; };
    picture.disabled = true;
    label.textContent = "Reading…";
    try {
      // A smaller copy: large uploads stall on the Vercel proxy, and the model reads no finer detail anyway.
      const image = await createImageBitmap(file).catch(() => { throw new Error("Không mở được ảnh này. Hãy dùng ảnh PNG, JPG hoặc WebP."); });
      const scale = Math.min(1, 1600 / Math.max(image.width, image.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(image.width * scale));
      canvas.height = Math.max(1, Math.round(image.height * scale));
      const context = canvas.getContext("2d");
      context.fillStyle = "#fff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      const body = new FormData();
      body.append("picture", await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85)), "picture.jpg");
      const { text } = await api("/api/agents/picture-question", { method: "POST", body, signal: AbortSignal.timeout(90_000) });
      if (sessionGeneration !== generation) return;
      const full = [input.value.trim(), text].filter(Boolean).join("\n");
      input.value = full.slice(0, input.maxLength);
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.focus();
      tell(full.length > input.maxLength ? "Ảnh có nhiều chữ nên đã bị cắt bớt. Hãy kiểm tra lại rồi gửi." : "Đã đọc ảnh. Hãy kiểm tra lại rồi gửi.");
    } catch (error) {
      tell(error.name === "TimeoutError" ? "Đọc ảnh quá lâu, bạn thử lại nhé." : error.message, "error");
    } finally {
      picture.disabled = false;
      label.textContent = "Picture";
    }
  };
  picture.addEventListener("click", () => pictureFile.click());
  pictureFile.addEventListener("change", () => { void readPicture(pictureFile.files[0]); pictureFile.value = ""; });
  input.addEventListener("paste", (event) => {
    const file = [...event.clipboardData.files].find((item) => item.type.startsWith("image/"));
    if (!file || event.clipboardData.getData("text/plain")) return; // copied from Word: text comes with a picture of it
    event.preventDefault();
    void readPicture(file);
  });
  clear.addEventListener("click", () => { input.value = ""; input.dispatchEvent(new Event("input", { bubbles: true })); input.focus(); });
  input.addEventListener("input", update);
  form.addEventListener("submit", () => setTimeout(update));
  document.addEventListener("keydown", (event) => {
    const editing = event.target.closest?.("input, textarea, select, [contenteditable]");
    if (event.key === "/" && !editing && !event.metaKey && !event.ctrlKey && form.offsetParent !== null) { event.preventDefault(); input.focus(); }
    else if (event.key === "Escape" && event.target === input) input.blur();
  });
  update();
})();

// Toasts: short confirmations that fade away. They mirror the pages' own status lines (which stay as the live region),
// so success messages and errors from Dashboard and Reports are seen even when the line has scrolled out of view.
window.toast = (message, kind = "ok") => {
  if (!message) return;
  let stack = document.getElementById("toast-stack");
  if (!stack) {
    stack = document.createElement("div");
    stack.id = "toast-stack";
    stack.setAttribute("aria-hidden", "true");
    document.body.append(stack);
  }
  const item = document.createElement("div");
  item.className = `toast toast-${kind}`;
  item.textContent = message;
  // errors stay longer, because the status line that also carries them is hidden while a toast shows it
  const stay = kind === "error" ? 8000 : 3200;
  item.style.setProperty("--toast-ms", `${stay}ms`); // drives the draining timer line
  stack.append(item);
  while (stack.children.length > 3) stack.firstChild.remove();
  const leave = () => { item.classList.add("is-leaving"); setTimeout(() => item.remove(), 500); };
  item.addEventListener("click", leave);
  setTimeout(leave, stay);
};
(() => {
  const done = /\b(saved|generated|downloaded|refreshed|deleted|created|copied|opened)\b|đã (lưu|tạo|tải|xóa|xoá|mở)/i;
  const working = /^(saving|generating|preparing|opening|deleting|loading|refreshing|đang)/i;
  for (const id of ["dw-status", "report-workspace-status"]) {
    const line = document.getElementById(id);
    if (!line) continue;
    let last = "";
    new MutationObserver(() => {
      const message = line.textContent.trim();
      if (!message || message === last) return;
      last = message;
      const toasted = line.dataset.error === "true" || (done.test(message) && !working.test(message));
      if (toasted) window.toast(message, line.dataset.error === "true" ? "error" : "ok");
      // a message shown as a toast is not repeated on the page; the line stays for screen readers (the toast is aria-hidden)
      line.classList.toggle("is-toasted", toasted);
    }).observe(line, { childList: true, characterData: true, subtree: true });
  }
})();

// Auto-hide sidebar: the sidebar leaves the layout (the page uses the full width) and slides over the page while the
// pointer is on the left edge or inside it, or while focus is inside it. The choice is kept in this browser only.
(() => {
  const root = document.getElementById("workspace"), side = document.getElementById("workspace-sidebar");
  const edge = document.getElementById("sidebar-edge"), button = document.getElementById("sidebar-autohide");
  if (!root || !side || !edge || !button) return;
  const label = button.querySelector(".autohide-label");
  const hidden = () => root.classList.contains("sidebar-autohide");
  let timer = 0;
  const peek = (on) => {
    clearTimeout(timer);
    if (on) root.classList.add("is-peek");
    else timer = setTimeout(() => root.classList.remove("is-peek"), 260);
  };
  const set = (on, save) => {
    root.classList.toggle("sidebar-autohide", on);
    root.classList.toggle("is-peek", on && save); // switched on from inside the sidebar: stay open until the pointer leaves
    button.setAttribute("aria-pressed", String(on));
    label.textContent = on ? "Keep sidebar open" : "Auto-hide sidebar";
    button.title = on ? "Show the sidebar all the time" : "Hide the sidebar until the pointer touches the left edge";
    if (save) try { localStorage.setItem("sidebar_autohide", String(on)); } catch {}
  };
  edge.addEventListener("pointerenter", () => peek(true));
  edge.addEventListener("pointerleave", () => peek(false));
  side.addEventListener("pointerenter", () => { if (hidden()) peek(true); });
  side.addEventListener("pointerleave", () => { if (hidden()) peek(false); });
  side.addEventListener("focusin", () => { if (hidden()) peek(true); });
  side.addEventListener("focusout", (event) => { if (hidden() && !side.contains(event.relatedTarget)) peek(false); });
  button.addEventListener("click", () => set(!hidden(), true));
  try { set(localStorage.getItem("sidebar_autohide") === "true", false); } catch {}
})();
