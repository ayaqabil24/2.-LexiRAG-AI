"use strict";
const $ = (id) => document.getElementById(id);
const copy = {
  fr: {
    scope: "Droit marocain", title: "Le droit, avec ses sources.",
    intro: "Interrogez le corpus réglementaire marocain en français ou en arabe et vérifiez les articles cités.",
    chat: "Assistant juridique", clear: "Effacer l’historique", label: "Votre question", send: "Envoyer",
    notice: "Assistance documentaire. LexiRAG AI ne remplace pas un professionnel du droit.",
    checking: "Connexion…", ready: "Services disponibles", down: "Services indisponibles", offline: "Hors ligne",
    loading: "Recherche et rédaction en cours…", timeout: "Délai dépassé. Réessayez dans un instant.",
    error: "La requête a échoué. Vérifiez la disponibilité puis réessayez.", invalid: "Vérifiez la question saisie.",
    sources: "Sources juridiques", article: "Article", score: "Similarité", version: "Modèle", refusal: "Réponse refusée",
    reasons: { below_threshold: "Sources insuffisantes dans le corpus.", outside_jurisdiction: "Juridiction hors corpus.",
      evidence_not_verified: "La réponse n’a pas pu être vérifiée.", translation_not_verified: "Source insuffisante dans la langue demandée." },
    examples: ["Selon le Code de commerce marocain, que régit cette loi ?", "Que dit l’article 143 du Code du travail sur l’âge minimum ?"]
  },
  ar: {
    scope: "القانون المغربي", title: "القانون المغربي بمراجعه",
    intro: "اطرح سؤالك بالعربية أو الفرنسية وراجع النصوص القانونية المستشهد بها.",
    chat: "المساعد القانوني", clear: "مسح السجل", label: "سؤالك", send: "إرسال",
    notice: "هذه مساعدة وثائقية ولا تغني عن استشارة مختص في القانون.",
    checking: "جارٍ الاتصال…", ready: "الخدمات متاحة", down: "الخدمات غير متاحة", offline: "غير متصل",
    loading: "جارٍ البحث وإعداد الإجابة…", timeout: "انتهت مهلة الطلب. حاول مجدداً.",
    error: "تعذر إتمام الطلب. تحقق من توفر الخدمة ثم حاول مجدداً.", invalid: "تحقق من صياغة السؤال.",
    sources: "المصادر القانونية", article: "المادة", score: "التشابه", version: "النموذج", refusal: "تعذر تقديم إجابة",
    reasons: { below_threshold: "لا توجد مصادر كافية في المجموعة.", outside_jurisdiction: "الاختصاص خارج نطاق المجموعة.",
      evidence_not_verified: "تعذر التحقق من الإجابة.", translation_not_verified: "لا يوجد مصدر كافٍ باللغة المطلوبة." },
    examples: ["ما تعريف المعطيات ذات الطابع الشخصي وفق المادة الأولى من القانون 09-08؟"]
  }
};
const storageKey = "lexirag-history-v1";
let language = "fr";
let service = "checking";
let feedback = "";
let busy = false;
let checking = false;
let history = [];
try {
  const saved = JSON.parse(localStorage.getItem(storageKey));
  if (Array.isArray(saved)) history = saved;
} catch { /* The current session remains usable without browser storage. */ }

function append(parent, tag, value, className) {
  const child = document.createElement(tag);
  child.textContent = value;
  if (className) child.className = className;
  parent.append(child);
  return child;
}

function link(parent, label, value) {
  try {
    const url = new URL(value);
    if (!["https:", "http:"].includes(url.protocol)) return;
    const anchor = append(parent, "a", label);
    anchor.href = url.href;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
  } catch { /* Ignore malformed references. */ }
}

function renderHistory() {
  $("history").replaceChildren();
  for (const item of history) {
    const { question, result } = item;
    if (!result || !copy[result.language] || !Array.isArray(result.citations)) continue;
    const words = copy[result.language];
    const card = append($("history"), "article", "");
    card.lang = result.language;
    card.dir = result.language === "ar" ? "rtl" : "ltr";
    append(card, "h3", question).dir = "auto";
    if (result.status === "refused") {
      append(card, "strong", words.refusal);
      append(card, "p", words.reasons[result.reason] || result.answer, "meta");
    }
    append(card, "p", result.answer, "answer");
    append(card, "p", words.version + " " + result.model_version + " · " +
      Number(result.api_seconds).toFixed(2) + " s" +
      (result.best_similarity == null ? "" : " · " + words.score + " " + Number(result.best_similarity).toFixed(3)), "meta");
    if (result.citations.length) {
      const details = append(card, "details", "");
      details.open = true;
      append(details, "summary", words.sources);
      for (const citation of result.citations) {
        append(details, "p", citation.title + " · " + words.article + " " + citation.article +
          " · " + words.score + " " + Number(citation.similarity).toFixed(3));
        append(details, "blockquote", citation.quote).dir = "auto";
        const pages = append(details, "ul", "");
        for (const page of citation.pages) link(append(pages, "li", ""), page.label, page.url);
      }
      for (const note of result.notes || []) link(append(details, "p", ""), note.text, note.url);
    }
    append(card, "p", result.disclaimer || words.notice, "meta");
  }
  $("clear").disabled = busy || history.length === 0;
}

function displayStatus() {
  $("service").textContent = copy[language][service];
  $("feedback").textContent = feedback ? copy[language][feedback] : "";
  $("send").disabled = busy || service === "offline";
  $("clear").disabled = busy || history.length === 0;
  $("form").setAttribute("aria-busy", String(busy));
}

function localize() {
  document.documentElement.lang = language;
  document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
  document.querySelectorAll("[data-copy]").forEach((el) => { el.textContent = copy[language][el.dataset.copy]; });
  $("locale").textContent = language === "ar" ? "Français" : "العربية";
  $("locale").lang = language === "ar" ? "fr" : "ar";
  $("examples").replaceChildren();
  for (const sample of copy[language].examples) {
    const button = append($("examples"), "button", sample);
    button.type = "button";
    button.onclick = () => { $("question").value = sample; $("question").focus(); };
  }
  displayStatus();
}

async function refreshStatus() {
  if (checking && navigator.onLine) return;
  if (!navigator.onLine) service = 'offline';
  else {
    try {
      checking = true;
      const response = await fetch("/chat/status", { signal: AbortSignal.timeout(45000) });
      service = response.ok ? "ready" : "down";
    } catch { service = navigator.onLine ? "down" : "offline"; }
    finally { checking = false; }
    if (!navigator.onLine) service = "offline";
  }
  displayStatus();
}

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = $("question").value.trim();
  if (!question || busy || !navigator.onLine) return;
  busy = true;
  feedback = "loading";
  displayStatus();
  try {
    const response = await fetch("/chat/predict", { method: "POST",
      headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(220000),
      body: JSON.stringify({ question, language }) });
    if (!response.ok) {
      feedback = response.status === 504 ? "timeout" : response.status === 422 ? "invalid" : "error";
      if (response.status === 503) service = "down";
      return;
    }
    history.push({ question, result: await response.json() });
    history = history.slice(-30);
    try { localStorage.setItem(storageKey, JSON.stringify(history)); } catch { /* Session history stays available. */ }
    if ($("question").value.trim() === question) $("question").value = "";
    feedback = "";
    service = "ready";
    renderHistory();
  } catch (error) {
    feedback = error.name === "TimeoutError" ? "timeout" : "error";
    if (checking && navigator.onLine) return;
  if (!navigator.onLine) service = 'offline';
  } finally {
    busy = false;
    displayStatus();
  }
});
$("clear").onclick = () => {
  history = [];
  try { localStorage.removeItem(storageKey); } catch { /* Browser storage is disabled. */ }
  renderHistory();
};
$("locale").onclick = () => { language = language === "fr" ? "ar" : "fr"; localize(); };
addEventListener("online", refreshStatus);
addEventListener("offline", refreshStatus);
setInterval(() => { if (!busy) refreshStatus(); }, 20000);
localize();
renderHistory();
refreshStatus();
