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

export function rulesHelp(config, mode) {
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
