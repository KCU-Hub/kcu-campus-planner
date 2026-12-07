const $ = (id) => document.getElementById(id);
chrome.storage.local
  .get(["token", "alertsEnabled", "auto", "lastScan"])
  .then((s) => {
    $("token").value = s.token || "";
    $("alerts").checked = Boolean(s.alertsEnabled);
    $("auto").checked = Boolean(s.auto);
    $("msg").textContent = s.lastScan || "";
  });
$("save").onclick = async () => {
  const token = $("token").value.trim();
  if (!token) {
    $("msg").textContent = "코드를 입력해 주세요.";
    return;
  }
  try {
    const r = await fetch("http://127.0.0.1:3137/api/sync", {
      method: "POST",
      headers: {
        Authorization: "Bearer " + token,
        "Content-Type": "application/json",
      },
      body: "[]",
    });
    if (!r.ok) throw Error("연결 코드를 확인해 주세요.");
    const auto = $("auto").checked;
    await chrome.storage.local.set({
      token,
      alertsEnabled: $("alerts").checked,
      auto,
    });
    if (auto) await chrome.alarms.create("school", { periodInMinutes: 180 });
    else await chrome.alarms.clear("school");
    $("msg").textContent =
      "연결됐습니다. 포털 탭을 새로고침하면 자동으로 가져옵니다.";
  } catch (e) {
    $("msg").textContent = "연결 실패 · " + e.message;
  }
};
$("sync").onclick = async () => {
  try {
    const [tab] = await chrome.tabs.query({
      active: true,
      currentWindow: true,
    });
    const reply = await chrome.tabs.sendMessage(tab.id, { type: "capture" });
    $("msg").textContent =
      reply.error ||
      (reply.count
        ? reply.count + "개를 저장했습니다."
        : "이 화면에서 가져올 항목이 없습니다.");
  } catch {
    $("msg").textContent = "학교 포털을 열고 새로고침한 뒤 다시 누르세요.";
  }
};

$("all").onclick = async () => {
  $("all").disabled = true;
  $("msg").textContent = "학교에서 확인 중입니다.";
  try {
    const r = await chrome.runtime.sendMessage({ type: "refreshAll" });
    $("msg").textContent =
      r.error || (await chrome.storage.local.get("lastScan")).lastScan;
  } catch {
    $("msg").textContent = "확장 연결을 확인해 주세요.";
  } finally {
    $("all").disabled = false;
  }
};
