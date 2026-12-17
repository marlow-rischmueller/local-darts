import { $, api, toast } from "./ui.js";

export function feedbackRequest(kind, rawText, page, matchId = null) {
  const text = rawText.trim();
  if (!text) return { error: "Bitte einen Text eingeben." };
  if ([...text].length > 2000) return { error: "Der Text darf höchstens 2000 Zeichen lang sein." };
  if (kind !== "fehler" && kind !== "wunsch") return { error: "Bitte Fehler oder Wunsch auswählen." };
  const context = { page: [...page].slice(0, 200).join("") };
  if (matchId) context.match_id = matchId;
  return { body: { kind, text, context } };
}

export function feedbackError(code) {
  if (code === 0) return "Keine Verbindung zum Server. Bitte erneut versuchen.";
  if (code === 422) return "Feedback ist ungültig. Bitte Eingabe prüfen.";
  return "Feedback konnte nicht gespeichert werden. Bitte erneut versuchen.";
}

export function createFeedbackDialog(dialog) {
  const form = $("form", dialog);
  const kind = $("#feedback-kind", dialog);
  const text = $("#feedback-text", dialog);
  const error = $("#feedback-error", dialog);
  const send = $("#feedback-send", dialog);
  let context;

  $("#feedback-cancel", dialog).addEventListener("click", () => dialog.close());
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (send.disabled) return;
    const request = feedbackRequest(kind.value, text.value, ...context);
    if (request.error) {
      error.textContent = request.error;
      text.focus();
      return;
    }
    error.textContent = "";
    send.disabled = kind.disabled = text.readOnly = true;
    const { code } = await api("POST", "/api/feedback", request.body);
    send.disabled = kind.disabled = text.readOnly = false;
    if (code === 201) {
      form.reset();
      dialog.close();
      toast("Danke – gespeichert");
    } else {
      error.textContent = feedbackError(code);
      if (dialog.open) text.focus();
      else toast(error.textContent);
    }
  });

  return (page, matchId) => {
    if (dialog.open) return;
    context = [page, matchId];
    dialog.showModal();
    text.focus();
  };
}
