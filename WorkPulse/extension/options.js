const $ = id => document.getElementById(id);
chrome.storage.local.get(["port", "token"]).then(c => { if (c.port) $("port").value = c.port; if (c.token) $("token").value = c.token; });
$("save").onclick = async () => {
  const port = parseInt($("port").value, 10) || 47811, token = $("token").value.trim();
  await chrome.storage.local.set({ port, token });
  try {
    const r = await fetch(`http://127.0.0.1:${port}/v1/ping`, { headers: { "X-WorkPulse-Token": token } });
    const j = await r.json();
    $("st").textContent = j.paired ? "✅ Paired with WorkPulse" : "❌ Token rejected — check Settings in WorkPulse";
  } catch { $("st").textContent = "⚠️ WorkPulse is not running or the port is wrong"; }
};
