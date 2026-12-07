(() => {
  const source = globalThis.KcuExtract;
  let lastAddress = "",
    lastResult = "",
    examRows = [],
    examRead = 0;
  let timer,
    busy = false,
    pending = false;
  const examChannel = "kcu-campus-planner:exam";
  let observed = null;
  window.addEventListener("message", (e) => {
    if (
      e.source !== window ||
      e.origin !== location.origin ||
      e.data?.channel !== examChannel ||
      !Array.isArray(e.data.exam) ||
      !location.pathname.endsWith("/dashboard")
    )
      return;
    observed = { rows: source.exams({ exam: e.data.exam }), at: Date.now() };
    schedule();
  });
  window.postMessage({ channel: examChannel, request: true }, location.origin);

  async function readExams(force) {
    if (observed && Date.now() - observed.at < 60000) return observed.rows;
    try {
      const response = await fetch("/api/widgets/todoList", {
        credentials: "same-origin",
        cache: "no-store",
      });
      if (response.ok) {
        const data = await response.json(),
          result = data?.data ?? data;
        if (Array.isArray(result?.exam)) return source.exams(result);
      }
    } catch {
      /* 포털 자체 조회 결과도 확인한다. */
    }
    if (force) {
      const refresh = [...document.querySelectorAll("button")].find(
        (b) =>
          !b.disabled &&
          [
            b.title,
            b.getAttribute("aria-label"),
            b.textContent.trim(),
          ].includes("재조회"),
      );
      if (refresh) refresh.click();
    }
    for (let i = 0; i < 12; i++) {
      if (observed && Date.now() - observed.at < 60000) return observed.rows;
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    throw Error("시험 목록 미확인 · 로그인 및 포털 재조회 상태를 확인하세요.");
  }
  async function capture(force = false) {
    const address = new URL(location.href);
    if (lastAddress !== address.href) {
      lastAddress = address.href;
      lastResult = "";
      examRows = [];
      examRead = 0;
    }
    let rows;
    if (
      /\/application-status\/?$/.test(address.pathname) &&
      address.searchParams.get("tab") === "progress"
    ) {
      rows = source.programs(document);
    } else if (source.boardRoute.test(address.pathname)) {
      rows = source.notices(document, address);
    } else if (/\/dashboard\/?$/.test(address.pathname)) {
      if (
        force ||
        (observed && observed.at > examRead) ||
        Date.now() - examRead > 300000
      ) {
        examRows = await readExams(force);
        examRead = Date.now();
      }
      rows = examRows;
    } else return 0;
    if (!rows.length) return 0;
    const value = JSON.stringify(rows);
    if (force || value !== lastResult) {
      const reply = await chrome.runtime.sendMessage({ type: "sync", rows });
      if (!reply?.ok) throw Error(reply?.error || "플래너 연결 필요");
      lastResult = value;
    }
    return rows.length;
  }
  async function onChange() {
    if (busy) {
      pending = true;
      return;
    }
    busy = true;
    try {
      await capture();
    } catch {
      /* 팝업에서 연결 상태와 수동 재시도 제공 */
    } finally {
      busy = false;
      if (pending) {
        pending = false;
        schedule();
      }
    }
  }
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(onChange, 450);
  }
  new MutationObserver(schedule).observe(document.body, {
    childList: true,
    subtree: true,
    characterData: true,
  });
  window.addEventListener("pageshow", schedule);
  window.addEventListener("focus", schedule);
  schedule();
  // 이 동작은 확장이 동기화용으로 직접 연 탭에서만 호출한다.
  async function collect(path) {
    const target = new URL(path, location.origin);
    if (location.pathname !== target.pathname)
      return { error: "학교 로그인 또는 접근 권한 확인" };
    const count = await capture(true);
    if (!count) {
      const empty =
        /조회된 (데이터|내역|결과)가 없습니다|등록된 (프로그램|게시글)이 없습니다/.test(
          document.body.innerText,
        );
      if (
        source.boardRoute.test(location.pathname) &&
        document.querySelector('[role="button"]') &&
        /20\d\d-\d\d-\d\d/.test(document.body.innerText)
      )
        return { count: 0 };
      if (location.pathname.endsWith("/dashboard") && examRead)
        return { count: 0 };
      return empty ? { count: 0 } : { wait: true };
    }
    if (!path.includes("application-status")) return { count };
    let total = count;
    for (let page = 2; page <= 30; page++) {
      const pager = [...document.querySelectorAll("button")].find(
        (b) => b.innerText.trim() === String(page),
      );
      if (!pager || pager.disabled) break;
      const before = source
        .programs(document)
        .map((a) => a.key)
        .join("|");
      pager.click();
      let changed = false;
      for (let i = 0; i < 20; i++) {
        await new Promise((resolve) => setTimeout(resolve, 200));
        const after = source
          .programs(document)
          .map((a) => a.key)
          .join("|");
        if (after && after !== before) {
          changed = true;
          break;
        }
      }
      if (!changed) throw Error("일부 회차만 갱신됨");
      total += await capture(true);
    }
    return { count: total };
  }
  chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
    if (msg.type === "collect") {
      collect(msg.path)
        .then(reply)
        .catch((e) => reply({ error: e.message }));
      return true;
    }
    if (msg.type !== "capture") return;
    capture(true)
      .then((count) => reply({ count }))
      .catch((e) => reply({ error: e.message }));
    return true;
  });
})();
