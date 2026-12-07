(() => {
  function progress() {
    if (location.pathname !== "/course/view.php") return null;
    const courseId = new URL(location.href).searchParams.get("id");
    const title = document.querySelector("h1")?.innerText.trim();
    const units = [...document.querySelectorAll("#region-main li.modtype_vod")];
    if (!/^\d+$/.test(courseId) || !title || !units.length) return null;
    let done = 0;
    for (const unit of units) {
      const labels = [...unit.querySelectorAll("img[alt]")].map((img) =>
        img.alt.split(":")[0].trim(),
      );
      if (labels.some((s) => ["완료함", "완료", "이수 완료"].includes(s)))
        done++;
      else if (!labels.includes("완료하지 못함")) return null;
    }
    return { courseId, title, done, total: units.length };
  }
  let last = "",
    timer;
  async function capture(force = false) {
    const data = progress();
    if (!data) return { count: 0 };
    const key = JSON.stringify(data);
    if (force || key !== last) {
      const r = await chrome.runtime.sendMessage({ type: "course", data });
      if (!r?.ok) throw Error(r?.error || "연결 실패");
      if (r.count) last = key;
      return { count: r.count };
    }
    return { count: 1 };
  }
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(() => capture().catch(() => {}), 500);
  }
  new MutationObserver(schedule).observe(document.body, {
    subtree: true,
    childList: true,
    attributes: true,
    attributeFilter: ["alt"],
  });
  window.addEventListener("focus", schedule);
  schedule();
  chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
    if (!["capture", "collect"].includes(msg.type)) return;
    capture(true)
      .then(reply)
      .catch((e) => reply({ error: e.message }));
    return true;
  });
})();
