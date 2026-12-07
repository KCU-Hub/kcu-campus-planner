const local = "http://127.0.0.1:3137";
const portal = "https://portal.koreacu.ac.kr";
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  const isCourse =
    msg.type === "course" && sender.origin === "https://lms.koreacu.ac.kr";
  if (!isCourse && !(msg.type === "sync" && sender.origin === portal)) return;
  (async () => {
    const { token } = await chrome.storage.local.get("token");
    if (!token) throw Error("확장에 연결 코드를 입력하세요.");
    const r = await fetch(local + (isCourse ? "/api/course" : "/api/sync"), {
      method: "POST",
      headers: {
        Authorization: "Bearer " + token,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(isCourse ? msg.data : msg.rows),
    });
    if (!r.ok)
      throw Error(
        r.status === 403 ? "연결 코드가 일치하지 않습니다." : "로컬 저장 실패",
      );
    return { ok: true, count: (await r.json()).count };
  })()
    .then(reply)
    .catch((e) => reply({ error: e.message }));
  return true;
});
async function restoreSchedule() {
  await chrome.storage.local.setAccessLevel({
    accessLevel: "TRUSTED_CONTEXTS",
  });
  await chrome.alarms.create("inbox", { periodInMinutes: 2 });
  const { auto } = await chrome.storage.local.get("auto");
  if (auto && !(await chrome.alarms.get("school")))
    await chrome.alarms.create("school", { periodInMinutes: 180 });
}
chrome.runtime.onInstalled.addListener(restoreSchedule);
chrome.runtime.onStartup.addListener(restoreSchedule);
chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== "inbox") return;
  const {
    alertsEnabled,
    lastAlert = 0,
    token,
  } = await chrome.storage.local.get(["alertsEnabled", "lastAlert", "token"]);
  if (!alertsEnabled || !token) return;
  try {
    const response = await fetch(local + "/api/agenda");
    if (!response.ok) return;
    const { alerts } = await response.json();
    const fresh = alerts.filter((n) => n.id > lastAlert);
    if (!fresh.length) return;
    await chrome.notifications.create("planner-" + fresh[0].id, {
      type: "basic",
      iconUrl: "icon.png",
      title: "KCU 캠퍼스 플래너",
      message:
        fresh[0].message +
        (fresh.length > 1 ? " 외 " + (fresh.length - 1) + "건" : ""),
    });
    await chrome.storage.local.set({ lastAlert: fresh[0].id });
  } catch {
    /* 로컬 서버나 알림이 꺼져 있으면 다음 주기에 다시 시도 */
  }
});
chrome.notifications.onClicked.addListener(() =>
  chrome.tabs.create({ url: local }),
);

const paths = [
  "/ko/portfolio/6core-program/application-status?tab=progress",
  "/ko/board/official-ann",
  "/ko/board/departmental-ann",
  "/ko/dashboard",
];
let running;
async function refreshSources() {
  if (!(await chrome.storage.local.get("token")).token)
    throw Error("먼저 연결 코드를 저장하세요.");
  const results = [];
  for (const path of paths) {
    const tab = await chrome.tabs.create({ url: portal + path, active: false });
    try {
      let outcome;
      for (let i = 0; i < 18; i++) {
        await new Promise((resolve) => setTimeout(resolve, 650));
        const reply = await chrome.tabs
          .sendMessage(tab.id, { type: "collect", path })
          .catch(() => null);
        if (reply && !reply.wait) {
          outcome = reply;
          break;
        }
      }
      results.push(outcome?.count ?? (outcome?.error || "미확인"));
    } finally {
      await chrome.tabs.remove(tab.id).catch(() => {});
    }
  }
  const agenda = await (await fetch(local + "/api/agenda")).json();
  const ids = new Set(
    agenda.activities
      .filter((a) => a.followed && a.course && a.course.done < a.course.total)
      .map((a) => a.course.course_id),
  );
  for (const id of ids) {
    if (!/^\d+$/.test(id)) continue;
    const tab = await chrome.tabs.create({
      url: "https://lms.koreacu.ac.kr/course/view.php?id=" + id,
      active: false,
    });
    try {
      for (let i = 0; i < 12; i++) {
        await new Promise((resolve) => setTimeout(resolve, 600));
        const result = await chrome.tabs
          .sendMessage(tab.id, { type: "collect" })
          .catch(() => null);
        if (result?.count || result?.error) break;
      }
    } finally {
      await chrome.tabs.remove(tab.id).catch(() => {});
    }
  }
  await chrome.storage.local.set({
    lastScan:
      "비교과 / 학교 공지 / 학부 공지 / 시험 순서 · " + results.join(" / "),
  });
}
function runScan() {
  if (!running)
    running = refreshSources().finally(() => {
      running = null;
    });
  return running;
}
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (
    msg.type !== "refreshAll" ||
    sender.url !== chrome.runtime.getURL("popup.html")
  )
    return;
  runScan()
    .then(() => reply({ ok: true }))
    .catch((e) => reply({ error: e.message }));
  return true;
});
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "school") runScan().catch(() => {});
});
