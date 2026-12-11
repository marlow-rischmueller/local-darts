// Nur Spiel- und Turnierentwürfe des laufenden Serverstarts übernehmen.
export function readSetup(key, serverStartId) {
  if (!serverStartId) return null;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    return saved?.serverStartId === serverStartId ? saved.value : null;
  } catch {
    return null;
  }
}

export function writeSetup(key, serverStartId, value) {
  if (!serverStartId) return;
  try {
    localStorage.setItem(key, JSON.stringify({ serverStartId, value }));
  } catch { /* ohne Browserspeicher */ }
}
