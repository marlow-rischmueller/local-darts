const statusLabels = { verified: "Geprüft", defective: "Defekt", failed: "Fehlgeschlagen" };
const reasonLabels = {
  startup: "Serverstart",
  scheduled: "Tageslauf",
  "pre-update": "Vor Update",
  "pre-migration": "Vor Migration",
  "pre-restore": "Vor Wiederherstellung",
};

export function describeBackup(entry) {
  const status = statusLabels[entry.status] ?? "Unbekannt";
  const reason = reasonLabels[entry.reason];
  return [status, entry.name, reason].filter(Boolean).join(" · ");
}

function setup() {
  const dialog = document.getElementById("backups-dialog");
  const list = document.getElementById("backup-list");
  const message = document.getElementById("backups-message");
  const restore = document.getElementById("backup-restore-command");
  const button = document.getElementById("backups-open");
  const warning = document.getElementById("backup-warning");
  const status = document.getElementById("overview-backup-status");
  const headers = { "X-LocalDarts": "1" };
  let loading = false;

  async function checkHealth() {
    try {
      if (!document.getElementById("stopped").hidden) return;
      const response = await fetch("/api/health", { headers, signal: AbortSignal.timeout(5000) });
      if (response.ok) {
        const health = await response.json();
        if (!document.getElementById("stopped").hidden) return;
        const failed = health.backup_failed === true;
        warning.hidden = !failed;
        button.classList.toggle("backup-failed", !warning.hidden);
        status.textContent = failed ? "Fehlgeschlagen" : "Kein Fehler gemeldet";
        status.dataset.tone = failed ? "bad" : "ok";
      }
    } catch {
      status.textContent = "Nicht erreichbar";
      status.dataset.tone = "warn";
    }
  }

  async function load() {
    if (loading) return;
    loading = true;
    list.replaceChildren();
    message.textContent = "Sicherungen werden geladen …";
    try {
      const response = await fetch("/api/backups", { headers, signal: AbortSignal.timeout(30000) });
      if (!response.ok) throw new Error("backup list");
      const { generations, restore_command } = await response.json();
      restore.textContent = restore_command;
      for (const entry of generations) {
        const item = document.createElement("li");
        item.textContent = describeBackup(entry);
        if (entry.created_at) {
          const date = new Date(entry.created_at);
          if (!Number.isNaN(date.getTime())) item.append(` · ${date.toLocaleString("de-DE")}`);
        }
        list.append(item);
      }
      message.textContent = generations.length ? "" : "Keine Sicherungen vorhanden.";
    } catch {
      message.textContent = "Sicherungen konnten nicht geladen werden.";
    } finally {
      loading = false;
    }
  }

  button.addEventListener("click", () => {
    document.getElementById("menu-dialog").close();
    dialog.showModal();
    void load();
  });
  document.getElementById("backups-close").addEventListener("click", () => dialog.close());
  void checkHealth();
  setInterval(checkHealth, 15000);
}

if (typeof document !== "undefined") setup();
