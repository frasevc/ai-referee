let API = null;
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
    facts:"Zjištěná obrazová fakta",factsText:"Lokální model označuje osoby a objekty podobné fotbalovému míči ve vybraných snímcích.",
    rules:"Rozhodnutí podle IFAB",rulesText:"Fauly, pokutové kopy, ofsajd a hru rukou tato vývojová verze ještě nevyhodnocuje.",
    next:"Omezení analýzy",nextText:"Samotná detekce objektů nedokazuje kontakt, úmysl, okamžik přihrávky ani porušení pravidel."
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
    facts:"Detected visual evidence",factsText:"The local model marks people and objects resembling a football in selected frames.",
    rules:"IFAB decision",rulesText:"This development build does not yet assess fouls, penalties, offside or handball.",
    next:"Analysis limits",nextText:"Object detection alone cannot prove contact, intent, the exact pass moment or a breach of the Laws."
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
    if (!response.ok) throw new Error("HTTP " + response.status);
    const health = await response.json();
    if (!health.api_version) throw new Error("Neznámá verze backendu");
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
    if (!response.ok) {
      let detail = "HTTP " + response.status;
      try { const body = await response.json(); detail = body.detail || detail; } catch {}
      throw new Error(detail);
    }
    const result = await response.json();
    if (!result || !result.video || !Number.isFinite(Number(result.video.width)) ||
        !Number.isFinite(Number(result.video.height)) || !Array.isArray(result.keyframes) ||
        result.keyframes.length === 0) {
      throw new Error("Backend returned incomplete video data. API version: " + (result?.api_version || "unknown"));
    }
    $("resultContent").innerHTML = "";
    const callout = document.createElement("div"); callout.className = "result-callout";
    callout.textContent = language === "cs"
      ? "Technická kontrola videa dokončena. Nejde o AI verdikt ani posouzení rozhodcovské situace."
      : "Technical video inspection completed. This is not an AI verdict or refereeing decision.";
    $("resultContent").appendChild(callout);

    const meta = document.createElement("div"); meta.className = "result-grid";
    const video = result.video || {};
    const metaItems = language === "cs"
      ? [["Rozlišení", (video.width || "—") + " × " + (video.height || "—")], ["Délka", video.duration_label || "—"], ["Snímková frekvence", (video.fps || "—") + " FPS"], ["Počet snímků", video.frame_count ?? "—"], ["Vytažené náhledy", result.sampling?.frames_extracted ?? 0]]
      : [["Resolution", (video.width || "—") + " × " + (video.height || "—")], ["Duration", video.duration_label || "—"], ["Frame rate", (video.fps || "—") + " FPS"], ["Frame count", video.frame_count ?? "—"], ["Preview frames", result.sampling?.frames_extracted ?? 0]];
    for (const [heading, value] of metaItems) {
      const card = document.createElement("div"); card.className = "result-card";
      const strong = document.createElement("strong"); strong.textContent = heading;
      const p = document.createElement("p"); p.textContent = String(value);
      card.append(strong,p); meta.appendChild(card);
    }
    $("resultContent").appendChild(meta);

    const vision = result.object_detection || {};
    const visionCard = document.createElement("div"); visionCard.className = "result-card";
    visionCard.style.marginTop = "12px";
    const visionHeading = document.createElement("strong");
    visionHeading.textContent = language === "cs" ? "Lokální počítačové vidění – hráči, míč, části těla a týmy" : "Local computer vision – players, ball, body parts and teams";
    const visionText = document.createElement("p");
    const counts = vision.detections || {};
    const allPlayers = (result.keyframes || []).flatMap(frame => frame.players || []);
    const teamACount = allPlayers.filter(player => player.team === "team_a").length;
    const teamBCount = allPlayers.filter(player => player.team === "team_b").length;
    visionText.textContent = language === "cs"
      ? "Analyzované snímky: " + (vision.frames_analyzed || 0) + " · detekce osob: " + (counts.person || 0) + " · míč: " + (counts.sports_ball || 0) + " · odhady postavy: " + (vision.players_detected_total || 0) + " · tým A/B: " + teamACount + "/" + teamBCount + (vision.error ? " · Chyba modelu: " + vision.error : "")
      : "Frames analyzed: " + (vision.frames_analyzed || 0) + " · person detections: " + (counts.person || 0) + " · ball: " + (counts.sports_ball || 0) + " · pose estimates: " + (vision.players_detected_total || 0) + " · team A/B: " + teamACount + "/" + teamBCount + (vision.error ? " · Model error: " + vision.error : "");
    visionCard.append(visionHeading, visionText);
    $("resultContent").appendChild(visionCard);

    const frameTitle = document.createElement("h3");
    frameTitle.className = "frames-heading";
    frameTitle.textContent = language === "cs" ? "Časová osa – automaticky vybrané snímky" : "Timeline – automatically sampled frames";
    $("resultContent").appendChild(frameTitle);
    const frames = document.createElement("div"); frames.className = "keyframe-grid";
    for (const frame of (result.keyframes || [])) {
      const item = document.createElement("figure"); item.className = "keyframe";
      const img = document.createElement("img"); img.alt = "Frame at " + frame.time_seconds + " seconds";
      img.src = "data:image/jpeg;base64," + frame.image_jpeg_base64;
      const caption = document.createElement("figcaption");
      const countsForFrame = (frame.detections || []).reduce((acc, item) => { acc[item.label] = (acc[item.label] || 0) + 1; return acc; }, {});
      const framePlayers = frame.players || [];
      const frameA = framePlayers.filter(player => player.team === "team_a").length;
      const frameB = framePlayers.filter(player => player.team === "team_b").length;
      const detectionLabel = language === "cs"
        ? " · osoby " + (countsForFrame.person || 0) + " · míč " + (countsForFrame.sports_ball || 0) + " · postavy " + framePlayers.length + " · A/B " + frameA + "/" + frameB
        : " · people " + (countsForFrame.person || 0) + " · ball " + (countsForFrame.sports_ball || 0) + " · poses " + framePlayers.length + " · A/B " + frameA + "/" + frameB;
      caption.textContent = (frame.time_seconds == null ? "—" : frame.time_seconds.toFixed(2) + " s") + detectionLabel;
      item.append(img, caption); frames.appendChild(item);
    }
    $("resultContent").appendChild(frames);
    const limitation = document.createElement("p"); limitation.className = "disclaimer result-limitation";
    limitation.textContent = language === "cs"
      ? "Omezení: odhad částí těla a rozdělení týmů podle barvy dresů může selhat u malých, zakrytých nebo vzdálených hráčů, podobných dresů či špatného osvětlení. Sledovací ID se mohou při zakrytí změnit. Tato funkce zatím nerozhoduje o faulu, penaltě, ofsajdu ani ruce a nevydává verdikt podle IFAB."
      : "Limitations: body landmarks and jersey-color team grouping can fail for small, occluded or distant players, similar kits or poor lighting. Tracking IDs may change after occlusion. This feature does not yet decide fouls, penalties, offside or handball and does not issue IFAB verdicts.";
    $("resultContent").appendChild(limitation);
    $("resultPanel").classList.remove("hidden");
    $("resultPanel").scrollIntoView({behavior:"smooth",block:"start"});
  } catch (error) {
    const detail = error?.message || t("failed");
    alert(t("failed") + "\n\n" + detail);
  } finally {
    button.disabled = !selectedFile; button.querySelector("span").textContent = t("analyze");
  }
});
setLanguage();
window.backendApi.getUrl().then(url => {
  API = url;
  checkApi();
  setInterval(checkApi, 10000);
}).catch(error => {
  $("apiStatus").textContent = "Backend nedostupný: " + error.message;
});

/* Screen capture test: live preview and user-triggered still frames only. */
let screenStream = null;
const screenSource = $("screenSource");
const screenStatus = $("screenStatus");
async function refreshScreenSources() {
  try {
    const sources = await window.screenCapture.listSources();
    screenSource.replaceChildren();
    for (const source of sources) {
      const option = document.createElement("option");
      option.value = source.id;
      option.textContent = (source.kind === "screen" ? "Monitor · " : "Okno · ") + source.name;
      screenSource.appendChild(option);
    }
    screenStatus.textContent = sources.length ? "Nalezeno zdrojů: " + sources.length + ". Vyber zdroj a spusť zachytávání." : "Nebyla nalezena žádná dostupná okna ani monitory.";
  } catch (error) {
    screenStatus.textContent = "Seznam zdrojů obrazovky se nepodařilo načíst: " + error.message;
  }
}
$("refreshSources").addEventListener("click", refreshScreenSources);
$("startScreen").addEventListener("click", async () => {
  if (!screenSource.value) return alert("Nejdříve vyber okno nebo monitor.");
  try {
    await window.screenCapture.setSource(screenSource.value);
    screenStream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
    $("screenPreview").srcObject = screenStream;
    $("screenPreviewWrap").classList.remove("hidden");
    $("startScreen").disabled = true;
    $("stopScreen").disabled = false;
    $("captureFrame").disabled = false;
    screenStatus.textContent = "Zachytávání běží. Snímky pořizuješ ručně tlačítkem Uložit snímek.";
    screenStream.getVideoTracks()[0].addEventListener("ended", stopScreenCapture, { once: true });
  } catch (error) {
    screenStatus.textContent = "Zachytávání nebylo spuštěno: " + error.message;
  }
});
function stopScreenCapture() {
  if (screenStream) screenStream.getTracks().forEach(track => track.stop());
  screenStream = null;
  $("screenPreview").srcObject = null;
  $("screenPreviewWrap").classList.add("hidden");
  $("startScreen").disabled = false;
  $("stopScreen").disabled = true;
  $("captureFrame").disabled = true;
  screenStatus.textContent = "Zachytávání je zastaveno.";
}
$("stopScreen").addEventListener("click", stopScreenCapture);
$("captureFrame").addEventListener("click", () => {
  const video = $("screenPreview");
  if (!screenStream || !video.videoWidth) return;
  const canvas = document.createElement("canvas");
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext("2d").drawImage(video, 0, 0);
  const image = document.createElement("img");
  image.src = canvas.toDataURL("image/jpeg", 0.88);
  image.alt = "Kontrolní snímek obrazovky";
  const figure = document.createElement("figure");
  figure.className = "keyframe";
  const caption = document.createElement("figcaption");
  caption.textContent = new Date().toLocaleTimeString("cs-CZ") + " · " + canvas.width + " × " + canvas.height;
  figure.append(image, caption);
  $("screenFrames").prepend(figure);
  screenStatus.textContent = "Kontrolní snímek uložen v náhledu aplikace. Není automaticky vyhodnocen.";
});
refreshScreenSources();
window.addEventListener("beforeunload", () => {
  if (screenStream) screenStream.getTracks().forEach(track => track.stop());
});
