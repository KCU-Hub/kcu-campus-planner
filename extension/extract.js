(() => {
  const origin = "https://portal.koreacu.ac.kr";
  const opportunities =
    /이벤트|비교과|공모|경진대회|모집|특강|세미나|워크숍|해커톤/;
  const boardRoute =
    /^\/(?:ko\/)?board\/(official-ann|departmental-ann)(?:\/(\d+))?\/?$/;
  function isoDay(year, month, day) {
    const date = new Date(Date.UTC(+year, +month - 1, +day));
    return date.getUTCFullYear() === +year &&
      date.getUTCMonth() === +month - 1 &&
      date.getUTCDate() === +day
      ? date.toISOString().slice(0, 10)
      : "";
  }
  function endOfRange(text, year) {
    const range =
      /(?:(20\d{2})[./-])?(\d{1,2})[./-](\d{1,2})\.?(?:\s*\([월화수목금토일]\))?\s*[~～]\s*(?:(20\d{2})[./-])?(\d{1,2})[./-](\d{1,2})(?!\d)/.exec(
        text,
      );
    if (!range || !(range[1] || year)) return "";
    const startYear = +(range[1] || year);
    return isoDay(
      range[4] || startYear + (+range[5] < +range[2] ? 1 : 0),
      range[5],
      range[6],
    );
  }
  const lines = (el) =>
    (el?.innerText || "")
      .split(/\n+/)
      .map((s) => s.trim())
      .filter(Boolean);
  function programs(doc) {
    const result = [];
    for (const row of doc.querySelectorAll("tr")) {
      const link = row.querySelector('a[href*="/apply-for-assessment/"]');
      if (!link) continue;
      const id = new URL(link.href).pathname.match(
        /\/apply-for-assessment\/(\d+)\/?$/,
      )?.[1];
      const info = lines(link.closest("td"));
      const index = info.indexOf(link.innerText.trim());
      if (!id || index < 0) continue;
      const after = info.slice(index + 1);
      const sections = [];
      for (const line of after) {
        if (/^20\d\d[.-]/.test(line)) break;
        sections.push(line);
      }
      const section = sections.join(" ");
      const title = link.innerText.trim() + (section ? " · " + section : "");
      const when = after
        .join(" ")
        .match(/\b(20\d\d)\.(\d{2})\.(\d{2})\s+\d\d:\d\d/);
      const labels = [...row.querySelectorAll("button")].map((b) =>
        b.innerText.trim(),
      );
      const evidence = lines(row.cells[2]).concat(
        lines(row.cells[row.cells.length - 1]),
      );
      const step = after.some((s) => s.includes("패들렛"))
        ? "패들렛 참여 안내 확인"
        : labels.includes("온라인 강의실")
          ? "온라인 강의실 확인"
          : "참여 방법 확인";
      result.push({
        kind: "program",
        key: id + "/" + section,
        title,
        group: "비교과",
        day: when ? isoDay(when[1], when[2], when[3]) : "",
        step,
        url: origin + new URL(link.href).pathname,
        survey: labels.some((s) => s.includes("설문")),
        attended: evidence.some((s) => /^(수강 완료|수강완료)$/.test(s)),
        surveyed: evidence.some((s) =>
          /^(설문 제출 완료|설문 참여 완료|설문완료)$/.test(s),
        ),
      });
    }
    return result;
  }
  function notices(doc, address) {
    const [, board, id] = address.pathname.match(boardRoute);
    const group = board === "official-ann" ? "학교 공지" : "학부 공지";
    const rows = [];
    function add(title, published, rangeText = "") {
      if (!title || !opportunities.test(title) || !published) return;
      const year = published.slice(0, 4);
      rows.push({
        kind: "notice",
        key: [board, published, title].join("/"),
        title,
        group,
        day: endOfRange(rangeText, year) || endOfRange(title, year),
        step: "신청·참여 조건 확인",
        url: origin + address.pathname,
      });
    }
    if (!id) {
      for (const row of doc.querySelectorAll('[role="button"],tr')) {
        const cells = Array.from(row.children);
        const date = cells
          .map((c) => c.innerText.trim())
          .find((t) => /^20\d\d-\d\d-\d\d$/.test(t));
        const title = lines(cells[1])
          .filter((s) => s !== "N" && !/^\[[^\]]+\]$/.test(s))
          .join(" ");
        add(title, date);
      }
    } else {
      const title = [...doc.querySelectorAll("p,h1,h2,h3")].find(
        (e) =>
          e.tagName === "P" &&
          e.classList.contains("font-bold") &&
          opportunities.test(e.innerText),
      );
      if (!title) return rows;
      const page = doc.body.innerText;
      const detail = page.slice(page.indexOf(title.innerText));
      const published = detail.match(/20\d\d-\d\d-\d\d/)?.[0];
      const entry = detail.match(
        /(?:응모|모집|접수|신청)\s*기간\s*[:：]?\s*(20\d{2}[^\n]{4,65})/,
      );
      add(title.innerText.trim(), published, entry?.[1]);
    }
    return rows;
  }
  function exams(body) {
    if (!Array.isArray(body?.exam)) return [];
    return body.exam.flatMap((item) => {
      if (!item.courseId || !item.courseName || !item.examTerm) return [];
      const dt = /^(\d{4})[-.](\d{2})[-.](\d{2})[ T](\d{2}:\d{2})/.exec(
        item.startTime || "",
      );
      if (!dt) return [];
      const day = isoDay(dt[1], dt[2], dt[3]);
      if (!day) return [];
      const name =
        { finaltest: "기말고사", midtest: "중간고사" }[item.examTerm] || "시험";
      return [
        {
          kind: "exam",
          key: [item.courseId, item.examTerm, item.cmId || item.idx || ""].join(
            "/",
          ),
          title: item.courseName + " " + name,
          group: "시험",
          day,
          step: dt[4] + " 시험 시작",
          url: origin + "/ko/dashboard",
        },
      ];
    });
  }
  globalThis.KcuExtract = { programs, notices, exams, boardRoute, endOfRange };
})();
