import * as x01 from "./x01.js";
import * as countUp from "./count_up.js";
export { arcadeBoardMarkup } from "./arcade.js";

// Alte Zustände enthalten noch keine gemeinsame Präsentation.
const adapters = new Map([[x01.version, x01], [countUp.version, countUp]]);
const adapter = (version) => adapters.get(version ?? x01.version);

export function presentationFor(state) {
  return state.presentation ?? adapter(state.rules_version)?.presentation(state) ?? {};
}

export const legacyStatistics = x01;

export function modeLabel(mode) {
  return mode.status === "vorschau" ? `${mode.name} (Vorschau)` : mode.name;
}

export function currentRuleOptions(config) {
  if (config?.rules_version !== "bingo-v1") return config;
  return { ...config, rules_version: "bingo-v2", difficulty: "SCHWER" };
}

export function rulesHelp(config, mode) {
  if (config?.rules_version === "bull-off-v1") {
    return {
      known: true, title: "Ausbullen mit Kamera",
      note: "Vorschau – Messgenauigkeit noch nicht abgenommen (RULE-004)",
      sections: [
        { heading: "Zug", text: "Ein Dart pro Spieler oder Team. Die angezeigte Position durch Ziehen oder mit „Weiter“ bestätigen. Fehlt die Position, per Boardklick korrigieren oder den Wurf wiederholen." },
        { heading: "Rangfolge", text: "Bull vor Outer Bull, danach folgen die übrigen Treffer nach Abstand und zuletzt die Fehlwürfe. Gleiche Bullringe, weniger als 3,0 mm Differenz zwischen benachbarten Abständen und mehrere Fehlwürfe bilden je eine Gruppe. Jede Gruppe wirft unter sich nach." },
      ],
      example: ["25, 27 und 29 mm bilden eine Gruppe. Beide benachbarten Unterschiede liegen unter 3,0 mm."],
    };
  }
  if (!mode?.help_sections?.length) {
    return adapter(config?.rules_version)?.help(config)
      ?? (mode ? { known: false, title: modeLabel(mode), sections: [], example: [], note: "" } : x01.help(config));
  }
  const format = (text) => text.replace(/\{(\w+)\}/g, (_, name) => config[name] ?? "");
  return {
    known: true, title: modeLabel(mode), note: "",
    sections: mode.help_sections.map(({ heading, text }) => ({ heading, text: format(text) })),
    example: mode.help_example.map(format),
  };
}
