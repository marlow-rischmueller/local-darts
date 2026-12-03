// Gemeinsame, rein lokale Punkteansage für beide Oberflächen.
const KEY = "localdarts.caller";
const WORDS = {
  de: { max: "Hundertachtzig!", zero: "Kein Score.", bust: "Überworfen.", require: "Sie benötigen" },
  en: { max: "One hundred and eighty!", zero: "No score.", bust: "Bust.", require: "You require" },
};
const WINS = { leg: "Leg gewonnen.", set: "Satz gewonnen.", match: "Spiel gewonnen." };
const POINTS_MODES = ["count-up-v1", "shanghai-v1", "gotcha-v1", "elimination-v1"];

export function callerText(lang, { points, bust, finish, win } = {}) {
  const words = WORDS[lang];
  if (win) return lang === "en" ? "Game shot." : WINS[win];
  const score = bust ? words.bust : points === 180 ? words.max : points === 0 ? words.zero
    : Number.isInteger(points) ? `${points}.` : "";
  const rest = finish > 0 ? `${words.require} ${finish}.` : "";
  return [score, rest].filter(Boolean).join(" ");
}

export function localVoices(voices, lang) {
  return voices.filter((voice) => voice.localService === true
    && voice.lang.toLowerCase().split(/[-_]/)[0] === lang
    && !/\bnatural\b/i.test(`${voice.name} ${voice.voiceURI}`));
}

export function chooseVoice(voices, lang, uri) {
  const local = localVoices(voices, lang);
  return local.find((voice) => voice.voiceURI === uri) ?? local[0];
}

function visitResult(before, darts, x01) {
  const counted = darts.filter((dart) => !dart.removed && !dart.voided);
  const last = counted.at(-1);
  if (x01) {
    return { bust: last?.bust, points: before.visit_start_score - (last?.score_after ?? before.visit_start_score) };
  }
  if (POINTS_MODES.includes(before.rules_version)) {
    return { points: (last?.score_after ?? before.visit_start_score) - before.visit_start_score };
  }
  return {};
}

function edited(before, after) {
  const old = before.darts;
  const next = after.darts;
  return old.some((dart, index) => {
    const current = next[index];
    return !current || dart.dart_id !== current.dart_id || dart.segment !== current.segment
      || dart.removed !== current.removed || dart.corrected !== current.corrected
      || String(dart.corrected_position) !== String(current.corrected_position);
  });
}

export function createCaller(browser = globalThis) {
  let settings = { enabled: false, lang: "de", voice: "" };
  function readSettings() {
    try {
      const saved = JSON.parse(browser.localStorage.getItem(KEY));
      settings = { enabled: saved?.enabled === true, lang: saved?.lang === "en" ? "en" : "de", voice: saved?.voice };
    } catch { /* Einstellung für diese Sitzung behalten. */ }
  }
  readSettings();
  function voices() {
    try { return browser.speechSynthesis?.getVoices() ?? []; } catch { return []; }
  }
  if (settings.enabled) voices();
  let spokenVisit;
  let spokenWin;
  let pending = false;
  function cancel() {
    if (!pending) return;
    pending = false;
    try { browser.speechSynthesis.cancel(); } catch { /* Audio ist optional. */ }
  }
  function speak(text, append) {
    try {
      const voice = chooseVoice(voices(), settings.lang, settings.voice);
      if (!voice) return;
      const speech = new browser.SpeechSynthesisUtterance(text);
      speech.voice = voice;
      speech.lang = voice.lang;
      if (!append) cancel();
      pending = true;
      browser.speechSynthesis.speak(speech);
    } catch { /* Ein Fehler der Sprachausgabe erreicht die Spielansicht nicht. */ }
  }
  function reset() {
    cancel();
    spokenVisit = undefined;
    spokenWin = undefined;
  }
  function observe(before, after) {
    if (!settings.enabled || !before || before.revision >= after.revision || after.presentation?.bull_off) return;
    if (after.status === "ABGEBROCHEN" || after.status === "HISTORISCH_KONFLIKT" || edited(before, after)) {
      cancel();
      return;
    }

    const id = before.current_visit_id;
    const nextVisit = after.current_visit_id !== id;
    const final = after.visit_phases?.[id] === "FINAL" && before.phase !== "FINAL";
    const ready = !nextVisit && before.phase === "OFFEN" && after.phase === "VORLAEUFIG_GESPERRT";
    if (!final && !ready) return;

    const x01 = after.rules_version === "x01-v1";
    const darts = after.darts.filter((dart) => dart.visit_id === id);
    const checkout = x01 && darts.some((dart) => dart.checkout);
    let win;
    if (final && after.status === "BEENDET" && after.winner) win = "match";
    else if (final && checkout) win = after.set_number !== before.set_number ? "set" : "leg";
    if (win && spokenWin === id) return;
    const append = !win && spokenVisit === id;
    const result = win || append || checkout ? {} : visitResult(before, darts, x01);
    const team = after.teams?.find((row) => row.players.includes(after.current_player))?.name ?? after.current_player;
    const finish = x01 && nextVisit && after.checkout_hint?.length ? after.scores[team] : undefined;
    const text = callerText(settings.lang, { ...result, finish, win });
    if (text) {
      spokenVisit = id;
      if (win) spokenWin = id;
      speak(text, append);
    }
  }

  function mount(host) {
    host.insertAdjacentHTML("beforeend", `<label class="opt-row switch"><input id="caller-enabled" type="checkbox"> Punkteansage</label>
      <label class="opt-row">Sprache <select id="caller-lang"><option value="de">Deutsch</option><option value="en">Englisch</option></select></label>
      <label class="opt-row">Stimme <select id="caller-voice"></select></label>
      <p class="dim hint" role="status" id="caller-notice"></p>`);
    const enabled = host.querySelector("#caller-enabled");
    const lang = host.querySelector("#caller-lang");
    const voice = host.querySelector("#caller-voice");
    const notice = host.querySelector("#caller-notice");
    function paint() {
      const available = localVoices(voices(), settings.lang);
      enabled.checked = settings.enabled;
      lang.value = settings.lang;
      voice.replaceChildren();
      for (const item of available) voice.add(new Option(item.name, item.voiceURI));
      voice.disabled = !available.length;
      if (available.some((item) => item.voiceURI === settings.voice)) voice.value = settings.voice;
      notice.textContent = available.length ? "" : `Keine lokale Stimme verfügbar. Windows-Sprachpaket für ${lang.selectedOptions[0].text} mit Sprachausgabe installieren.`;
    }
    host.addEventListener("change", (event) => {
      if (event.target === lang) settings.voice = "";
      else if (event.target === voice) settings.voice = voice.value;
      settings.enabled = enabled.checked;
      settings.lang = lang.value;
      try { browser.localStorage.setItem(KEY, JSON.stringify(settings)); } catch { /* Nur diese Sitzung. */ }
      cancel();
      paint();
    });
    browser.speechSynthesis?.addEventListener?.("voiceschanged", paint);
    paint();
    return () => browser.speechSynthesis?.removeEventListener?.("voiceschanged", paint);
  }

  browser.addEventListener?.("storage", (event) => {
    if (event.key === KEY || event.key === null) {
      readSettings();
      cancel();
    }
  });
  browser.addEventListener?.("pagehide", cancel);
  return { observe, reset, mount };
}
