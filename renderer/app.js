const API = "http://127.0.0.1:8000";
const $ = (id) => document.getElementById(id);
let selectedFile = null;
let language = "cs";

const translations = {
  cs: {
    eyebrow:"VIDEO ANALYSIS · PROTOTYPE 0.1",headline:"Rozhodujme na základě důkazů.",subhead:"Nahraj fotbalový záznam, prohlédni si jej a připrav podklady pro analýzu podle pravidel IFAB.",
    videoTitle:"Video situace",chooseVideo:"Vyber video nebo ho sem přetáhni",fileHint:"Zatím podporujeme jeden videosoubor · max. 200 MB",noVideo:"Není vybráno žádné video",remove:"Odebrat",
    analysisTitle:"Rozhodovací analýza",analysisCopy:"Analýza bude pracovat s konkrétním videem a oddělí pozorovatelná fakta od jejich pravidlové interpretace.",
    scope1:"Fauly a osobní tresty",scope2:"Ofsajd a hra rukou",scope3:"Pokutové kopy a další situace",analyze:"Analyzovat situaci",
    disclaimer:"Prototyp zatím používá demonstrační odpověď. Nejde o skutečný AI verdikt ani certifikovaný VAR systém.",resultTitle:"Výstup analýzy",
    footer:"Rozhodovací podpora, nikoli náhrada rozhodčího.",checking:"Kontroluji backend…",online:"Backend dostupný",offline:"Backend nedostupný",working:"Připravuji demo analýzu…",
    empty:"Nejdříve vyber video.",fileError:"Tento typ souboru není podporován.",tooLarge:"Soubor je větší než 200 MB.",failed:"Analýza se nepodařila. Zkontroluj, zda běží backend.",
    demoTitle:"Demonstrační výstup – bez skutečného vyhodnocení videa",demoBody:"Backend přijal videosoubor, ale AI rozhodovací jádro zatím není připojeno. Tento výstup neobsahuje posouzení konkrétní situace.",
    facts:"Zjištěná fakta",factsText:"V této verzi nebyla provedena automatická detekce hráčů, kontaktů, míče ani časování událostí.",
    rules:"Pravidlové posouzení",rulesText:"Pro skutečný verdikt je nutné analyzovat obrazové důkazy a aplikovat relevantní ustanovení aktuálních Pravidel fotbalu IFAB.",
    next:"Další krok",nextText:"Napojit multimodální AI analýzu, extrakci snímků a verzovanou databázi pravidel IFAB."
  },
  en: {
    eyebrow:"VIDEO ANALYSIS · PROTOTYPE 0.1",headline:"Decisions grounded in evidence.",subhead:"Upload a football clip, review it and prepare evidence for analysis under the IFAB Laws of the Game.",
    videoTitle:"Match footage",chooseVideo:"Choose a video or drop it here",fileHint:"One video file supported for now · max. 200 MB",noVideo:"No video selected",remove:"Remove",
    analysisTitle:"Decision analysis",analysisCopy:"The analysis will use the selected video and distinguish observable facts from their interpretation under the Laws.",
    scope1:"Fouls and disciplinary sanctions",scope2:"Offside and handball",scope3:"Penalty kicks and other incidents",analyze:"Analyze incident",
    disclaimer:"This prototype currently returns a demonstration response. It is not a real AI verdict or a certified VAR system.",resultTitle:"Analysis report",
    footer:"Decision support, not a replacement for the referee.",checking:"Checking backend…",online:"Backend online",offline:"Backend unavailable",working:"Preparing demo analysis…",
    empty:"Select a video first.",fileError:"This file type is not supported.",tooLarge:"The file exceeds 200 MB.",failed:"Analysis failed. Check whether the backend is running.",
    demoTitle:"Demonstration output – video not actually assessed",demoBody:"The backend received the video file, but the AI decision engine is not connected yet. This output does not assess the incident shown.",
    facts:"Observed facts",factsText:"This version has not performed automatic player, contact, ball or event-timing detection.",
    rules:"Laws assessment",rulesText:"A real verdict requires analysis of the visual evidence and application of the relevant provisions of the current IFAB Laws of the Game.",
    next:"Next step",nextText:"Connect multimodal AI analysis, frame extraction and a versioned IFAB rules database."
  }
};

function t(key) { return translations[language][key] || key; }
function setLanguage() {
  document.documentElement.lang = language;
  document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
  $("languageBtn").textContent = language === "cs" ? "EN" : "CZ";
  $("selectionText").textContent = selectedFile ? selectedFile.name : t("noVideo");
}
$("languageBtn").addEventListener("click", () => { language = language === "cs" ? "en" : "cs"; setLanguage(); });

async function checkApi() {
  const status = $("apiStatus");
  try {
    const response = await fetch(API + "/health");
    if (!response.ok) throw new Error("offline");
    status.textContent = t("online");
    status.parentElement.classList.add("online");
  } catch {
    status.textContent = t("offline");
    status.parentElement.classList.remove("online");
  }
}

function chooseFile(file) {
  if (!file) return;
  if (!file.type.startsWith("video/")) return alert(t("fileError"));
  if (file.size > 200 * 1024 * 1024) return alert(t("tooLarge"));
  selectedFile = file;
  $("video").src = URL.createObjectURL(file);
  $("videoWrap").classList.remove("hidden");
  $("clearBtn").classList.remove("hidden");
  $("selectionText").textContent = file.name;
  $("fileMeta").textContent = (file.size / 1024 / 1024).toFixed(1) + " MB";
  $("analyzeBtn").disabled = false;
  $("resultPanel").classList.add("hidden");
}
$("videoInput").addEventListener("change", e => chooseFile(e.target.files[0]));
$("dropzone").addEventListener("dragover", e => { e.preventDefault(); });
$("dropzone").addEventListener("drop", e => { e.preventDefault(); chooseFile(e.dataTransfer.files[0]); });
$("clearBtn").addEventListener("click", () => {
  selectedFile = null; $("video").removeAttribute("src"); $("video").load(); $("videoWrap").classList.add("hidden");
  $("clearBtn").classList.add("hidden"); $("selectionText").textContent = t("noVideo"); $("videoInput").value = "";
  $("analyzeBtn").disabled = true; $("resultPanel").classList.add("hidden");
});
$("analyzeBtn").addEventListener("click", async () => {
  if (!selectedFile) return alert(t("empty"));
  const button = $("analyzeBtn"); button.disabled = true; button.querySelector("span").textContent = t("working");
  try {
    const form = new FormData(); form.append("file", selectedFile); form.append("language", language);
    const response = await fetch(API + "/api/analyze", { method:"POST", body:form });
    if (!response.ok) throw new Error("request failed");
    const result = await response.json();
    const copy = result.report;
    $("resultContent").innerHTML = "";
    const callout = document.createElement("div"); callout.className = "result-callout"; callout.textContent = t("demoTitle") + ". " + t("demoBody");
    $("resultContent").appendChild(callout);
    const grid = document.createElement("div"); grid.className = "result-grid";
    for (const [heading, body] of [[t("facts"),t("factsText")],[t("rules"),t("rulesText")],[t("next"),t("nextText")]]) {
      const card = document.createElement("div"); card.className = "result-card";
      const strong = document.createElement("strong"); strong.textContent = heading;
      const p = document.createElement("p"); p.textContent = body;
      card.append(strong,p); grid.appendChild(card);
    }
    $("resultContent").appendChild(grid);
    $("resultPanel").classList.remove("hidden");
    $("resultPanel").scrollIntoView({behavior:"smooth",block:"start"});
  } catch (error) {
    alert(t("failed"));
  } finally {
    button.disabled = !selectedFile; button.querySelector("span").textContent = t("analyze");
  }
});
setLanguage(); checkApi(); setInterval(checkApi, 10000);
