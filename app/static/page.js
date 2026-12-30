const databases = { sqlite: "SQLite", mongodb: "MongoDB" };

function storage(action) {
  try {
    return action(localStorage);
  } catch {
    // blocked storage only means that the choice is not remembered
    return null;
  }
}

function detectLanguage() {
  const requested = new URLSearchParams(location.search).get("lang");
  if (requested === "es" || requested === "en") {
    storage((store) => store.setItem("lang", requested));
    return requested;
  }
  const languages = [storage((store) => store.getItem("lang")), ...navigator.languages];
  return languages.map((tag) => tag?.slice(0, 2)).find((code) => code === "es" || code === "en") ?? "es";
}

const language = detectLanguage();
const catalog =
  language === "en"
    ? await fetch("locales/en.json")
        .then((response) => response.json())
        .catch(() => ({}))
    : {};
const translate = (text) => catalog[text] ?? text;

document.documentElement.lang = language;
for (const element of document.querySelectorAll("[data-i18n]")) {
  element.textContent = translate(element.textContent.trim().replace(/\s+/g, " "));
}
for (const link of document.querySelectorAll("[data-href]")) {
  link.href = link.dataset.href.replace("{lang}", language);
}
if (language === "en") {
  const link = document.getElementById("language");
  link.href = "?lang=es";
  link.lang = link.hreflang = "es";
  link.textContent = "Español";
}

const badge = document.getElementById("status");
async function showStatus() {
  // the exported site has no API to ask
  if ("static" in document.documentElement.dataset) {
    badge.textContent = translate("Vista estática");
    return;
  }
  try {
    const { status, database } = await fetch("/api/v1/status").then((response) => response.json());
    badge.dataset.state = status;
    badge.textContent =
      status === "ok" ? `${translate("En línea")} · ${databases[database]}` : translate("La base de datos no responde");
  } catch {
    badge.dataset.state = "error";
    badge.textContent = translate("La API no responde");
  }
}
await showStatus();
