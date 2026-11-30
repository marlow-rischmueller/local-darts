// PK-19a: reine Logik des Bestätigungsmodus (Testmodus). Kein DOM, kein Netzwerk.
// Boardkoordinaten in mm (Ursprung Bull, x rechts, y oben) wie in board.js und im Exportformat.
import { clickToBoard } from "./board.js";

export const TIP_LIMIT_MM = 225;   // nur Klicks auf der Boardgrafik (Serverlimit: 250 mm)
export const RECENT_DARTS = 12;
export const FURTHER = Object.freeze({ ja: "Ja", nein: "Nein", unklar: "Unklar" });
export const THROW_MODES = Object.freeze({ wurf: "Wurf", handplatziert: "Handplatziert" });
export const DART_MODELS = Object.freeze(["schwarz", "silber"]);

const VERDICT_TEXT = Object.freeze({ richtig: "richtig", korrigiert: "korrigiert", unklar: "unklar", offen: "noch offen", entfernt: "entfernt" });
const REASONS = Object.freeze({
  bestaetigung_aus: "Testmodus ist ausgeschaltet.",
  dart_unbekannt: "Dart nicht gefunden.",
  dart_entfernt: "Entfernter Dart kann nicht bestätigt werden.",
  bouncer_nur_miss: "Nur Darts mit Feld MISS können als Bouncer markiert werden.",
  position_ausserhalb: "Position liegt außerhalb des Boards.",
  durchgang_unbekannt: "Durchgang nicht gefunden.",
  mehrdeutigkeit_unbekannt: "Mehrdeutigkeit nicht gefunden.",
  match_not_found: "Spiel nicht gefunden.",
  anzeige_veraltet: "Die Anzeige war veraltet und wurde neu geladen. Bitte den Dart erneut prüfen.",
});

export const reasonText = (reason) => REASONS[reason] ?? "Angabe nicht gespeichert.";
export const verdictText = (verdict) => VERDICT_TEXT[verdict] ?? "noch offen";

const fieldText = (code) => (code ? String(code) : "-");

export function dartTitle(row) {
  const visit = row.visit_no ?? "?";
  const changed = row.final_field && row.final_field !== row.detected_field;
  const field = changed ? `${fieldText(row.detected_field)} → ${fieldText(row.final_field)}`
    : fieldText(row.final_field ?? row.detected_field);
  return `Besuch ${visit} · Dart ${row.slot}: ${field}`;
}

export function verdictLine(row) {
  const parts = [verdictText(row.verdict)];
  if (row.confirmed_field) parts.push(`Feld ${row.confirmed_field}`);
  // „unklar“ bleibt nach einer späteren Korrektur bestehen (E-50); das inzwischen geltende Feld wird zusätzlich genannt.
  else if (row.verdict === "unklar" && row.verdict_field && row.current_field && row.verdict_field !== row.current_field) {
    parts.push(`jetzt Feld ${row.current_field}`);
  }
  if (Array.isArray(row.tip_position_mm)) parts.push(`Spitze ${row.tip_position_mm[0]} / ${row.tip_position_mm[1]} mm`);
  return parts.join(" · ");
}

// Welche Schaltflächen ein Dart anbietet. Entfernte Darts und ausgeschalteter Modus: keine.
export function actionsFor(row, modeOn) {
  const editable = !!modeOn && row.verdict !== "entfernt";
  return {
    richtig: editable && row.verdict !== "richtig",
    unklar: editable && row.verdict !== "unklar",
    tip: editable && !row.lage_ungueltig,
    clearTip: editable && !row.lage_ungueltig && Array.isArray(row.tip_position_mm),
  };
}

// Neueste zuerst; solange nicht alle verlangt werden, nur die letzten Darts.
export function visibleRows(doc, all = false) {
  const newest = (doc?.darts ?? []).filter((r) => r.verdict !== "entfernt").reverse();
  return all ? newest : newest.slice(0, RECENT_DARTS);
}

export function ambiguityTitle(item) {
  const who = item.player ? `${item.player}, ` : "";
  const dart = item.dart_no ? ` · Dart ${item.dart_no}` : "";
  const origin = item.source === "manuell" ? "manuell gemeldet" : "Kamera unklar";
  return `${who}Besuch ${item.visit_no ?? "?"}${dart} · ${origin}`;
}

export function summaryText(doc) {
  const c = doc?.counts;
  if (!c) return "";
  const per = c.ambiguities_per_100_darts;
  const range = c.ambiguities_per_100_darts_range;
  // „unbekannt“ (Runde 3): die tatsächliche Dartzahl ist offen; dann die belegte Spanne statt einer erfundenen Zahl.
  const rate = per === "unbekannt"
    ? (Array.isArray(range) ? ` (${range[0]} bis ${range[1]} je 100 Darts, Antworten offen)` : " (je 100 Darts: unbekannt)")
    : ` (${per} je 100 Darts)`;
  const ambiguity = `${c.ambiguities} Mehrdeutigkeit${c.ambiguities === 1 ? "" : "en"}`
    + (per === null || per === undefined ? "" : rate);
  const corrected = c.korrigiert_gesamt === undefined
    ? `${c.korrigiert} korrigiert` : `${c.korrigiert_gesamt} korrigiert (gesamt)`;
  return `Darts: ${c.richtig} richtig, ${corrected}, ${c.unklar} unklar, ${c.offen} offen · ${ambiguity}`;
}

// Anfragekörper; `uuid` liefert die Idempotenz-ID (neue Aktion = neue ID).
export const metaBody = (fields, uuid) => ({ type: "meta", annotation_id: uuid(), ...fields });
// Die Anzeigebasis (angezeigtes Feld, Revision des Darts) geht mit: der Server lehnt veraltete Anzeigen ab.
export const verdictBody = (row, verdict, uuid) => ({
  type: "dart_verdict", annotation_id: uuid(), dart_id: row.dart_id, verdict,
  shown_field: row.final_field, dart_rev: row.dart_rev,
});
export const tipBody = (dartId, position, uuid) => ({ type: "tip_position", annotation_id: uuid(), dart_id: dartId, position });
export const bouncerBody = (row, uuid) => ({
  type: "bouncer", annotation_id: uuid(), dart_id: row.dart_id, ...(row.bouncer ? { aktiv: false } : {}),
});
export const answerBody = (key, furtherDart, note, uuid) => ({
  type: "ambiguity_answer", annotation_id: uuid(), key, further_dart: furtherDart, ...(note ? { note } : {}),
});
export const reportBody = (visitId, note, uuid) => ({
  type: "ambiguity_report", annotation_id: uuid(), ...(visitId ? { visit_id: visitId } : {}), ...(note ? { note } : {}),
});

// Klick auf die Boardgrafik -> Spitzenposition in mm (0,1 mm gerundet) oder null außerhalb des Boards.
export function tipFromPointer(clientX, clientY, rect, viewBox) {
  if (!rect || !(rect.width > 0) || !(rect.height > 0)) return null;
  const { x_mm, y_mm } = clickToBoard(clientX, clientY, rect, viewBox);
  if (!Number.isFinite(x_mm) || !Number.isFinite(y_mm) || Math.hypot(x_mm, y_mm) > TIP_LIMIT_MM) return null;
  const round = (v) => Math.round(v * 10) / 10 + 0;  // + 0 macht aus -0 eine 0
  return [round(x_mm), round(y_mm)];
}

// Anzeigewerte aus dem Dokument (Modus, Wurfart, Dartmodell).
export function metaFields(doc) {
  const m = doc?.meta ?? {};
  return { mode: !!m.confirmation_mode, throwMode: m.throw_mode ?? "", dartModel: m.dart_model ?? "" };
}

// Generationen gegen Lese-Schreib-Rennen: Jeder Schreibvorgang erhöht die Generation (Beginn und Ende). Eine Leseantwort,
// die unter einer älteren Generation gestartet wurde, darf den Zustand nicht mehr überschreiben.
export function createGate() {
  let generation = 0;
  return {
    ticket: () => generation,
    bump: () => { generation += 1; return generation; },
    isCurrent: (ticket) => ticket === generation,
  };
}

// Abgleich Anzeige <-> Server (Runde 3, Review 2 Befund 3). Invariante I-A: Nach jeder Ruhephase (kein Schreibvorgang
// läuft) zeigt der Bestätigungsbereich einen Serverstand, der jünger ist als jede beobachtete Spieländerung und jeder
// eigene Schreibvorgang. Dazu wird nie eine Änderung verworfen, sondern ein Nachladen „geschuldet“ (`owed`):
//  - changed(): Spieländerung beobachtet. Schuld entsteht immer; true = jetzt nachladen (kein Schreibvorgang läuft).
//  - ticket()/accept(t): Nachladen beginnt (übernimmt die Schuld) bzw. Antwort prüfen; eine von einem Schreibvorgang
//    überholte Antwort wird verworfen und die Schuld kehrt zurück.
//  - failed(): Ergebnis unbekannt (Netzfehler, Ablehnung): Schuld entsteht.
//  - writeStart()/writeEnd(ok): Schreibvorgang; writeEnd liefert true, wenn jetzt nachgeladen werden muss.
export function createSync() {
  let generation = 0;
  let writing = 0;
  let owed = false;
  return {
    changed: () => { owed = true; return writing === 0; },
    ticket: () => { owed = false; return generation; },
    accept: (ticket) => { if (ticket === generation) return true; owed = true; return false; },
    failed: () => { owed = true; },
    writeStart: () => { writing += 1; generation += 1; },
    writeEnd: (ok) => { writing = Math.max(0, writing - 1); generation += 1; if (!ok) owed = true; return writing === 0 && owed; },
    get busy() { return writing > 0; },
    get owed() { return owed; },
  };
}

// Leseanfragen je Tab (Runde 5, Review 4 NIEDRIG 2): höchstens eine läuft gleichzeitig (Versionsabfrage oder voller GET);
// solange eine läuft, auch hängend bis zur Zeitüberschreitung, beginnt keine neue. Das Nachladen bleibt geschuldet
// (createSync) und wird nach dem Ende der laufenden Anfrage ausgeführt.
export function createReadGate() {
  let active = false;
  return {
    begin: () => { if (active) return false; active = true; return true; },
    end: () => { active = false; },
    get active() { return active; },
  };
}

// Wartezeit zwischen Leseanfragen: Basis 1 s; jeder Fehler verdoppelt sie bis höchstens 10 s, ein Erfolg setzt zurück.
export function createBackoff({ baseMs = 1000, maxMs = 10000 } = {}) {
  let failures = 0;
  const delay = () => Math.min(maxMs, baseMs * 2 ** failures);
  return {
    failure: () => { if (delay() < maxMs) failures += 1; },
    success: () => { failures = 0; },
    get delay() { return delay(); },
    get failing() { return failures > 0; },
  };
}

// Ist das Dokument älter als der beobachtete Spielstand? (Revision des Spiels, vom Spielbildschirm gemeldet.)
export function docIsStale(doc, matchId, observedRevision) {
  if (!doc || doc.match_id !== matchId) return true;
  const revision = doc.match?.revision;
  return !Number.isFinite(observedRevision) || !Number.isFinite(revision) || revision < observedRevision;
}

// Der Spitzenmodus gilt nur, solange der Testmodus an ist und der Dart noch existiert und nicht entfernt ist.
export function tipStillValid(doc, dartId) {
  if (!dartId || !metaFields(doc).mode) return false;
  const found = (doc?.darts ?? []).find((r) => r.dart_id === dartId);
  return !!found && actionsFor(found, true).tip;
}
