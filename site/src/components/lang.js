// The page language: German first, English second. The inline script in observablehq.config.js (head) decides
// before the page renders, so that static bilingual text (data-lang) never flickers; this module reads it.
// Order: ?lang= in the URL (remembered), then the remembered choice, then the browser's languages, then German.
export const LANGS = ["de", "en"];
export const DEFAULT_LANG = "de";
const page = typeof document === "undefined" ? null : document; // null in the formula tests (Node)
export const lang = LANGS.includes(page?.documentElement.lang) ? page.documentElement.lang : DEFAULT_LANG;
export const locale = lang === "de" ? "de-CH" : "en-GB";

// The language buttons in the header: the same page and state in the other language.
page?.addEventListener("click", (e) => {
  const button = e.target.closest?.("button.lang-switch");
  if (!button) return;
  const q = new URLSearchParams(location.search);
  if (button.dataset.to === DEFAULT_LANG) q.delete("lang");
  else q.set("lang", button.dataset.to);
  try {
    localStorage.setItem("vbz-lang", button.dataset.to);
  } catch {}
  const s = q.toString();
  location.href = location.pathname + (s ? `?${s}` : "") + location.hash;
});
