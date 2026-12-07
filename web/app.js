const $ = (id) => document.getElementById(id);
const node = (tag, text, cls) => {
  const n = document.createElement(tag);
  n.textContent = text;
  if (cls) n.className = cls;
  return n;
};
const kst = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Seoul",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});
let selected = kst.format(new Date()),
  month = selected.slice(0, 7),
  state = { activities: [], alerts: [] },
  pending = false;
function button(label, fn) {
  const b = node("button", label);
  b.type = "button";
  b.onclick = fn;
  return b;
}
async function change(id, action, value) {
  try {
    const r = await fetch("/api/change", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id, action, value }),
    });
    if (!r.ok) throw Error("변경을 저장할 수 없습니다.");
    await refresh();
  } catch (e) {
    $("message").textContent = e.message;
  }
}
function link(label, url) {
  const a = node("a", label);
  a.href = url;
  a.target = "_blank";
  a.rel = "noreferrer";
  return a;
}
function calendar() {
  $("month").textContent = month.replace("-", "년 ") + "월";
  const grid = $("grid");
  grid.replaceChildren();
  for (const label of "일월화수목금토")
    grid.append(node("span", label, "weekday"));
  const [y, m] = month.split("-").map(Number);
  for (let i = 0; i < new Date(y, m - 1, 1).getDay(); i++)
    grid.append(node("span", ""));
  const owned = state.activities.filter((a) => a.followed);
  for (let d = 1; d <= new Date(y, m, 0).getDate(); d++) {
    const iso = month + "-" + String(d).padStart(2, "0"),
      count = owned.filter(
        (a) => a.day === iso || a.personalDay === iso,
      ).length;
    const b = button(d, () => {
      selected = iso;
      calendar();
    });
    b.className = "date" + (iso === kst.format(new Date()) ? " current" : "");
    b.setAttribute("aria-pressed", String(iso === selected));
    b.setAttribute("aria-label", iso + " 일정 " + count + "건");
    if (count) b.append(node("small", count + "건"));
    grid.append(b);
  }
  const daily = owned.filter(
    (a) => a.day === selected || a.personalDay === selected,
  );
  const area = $("onDay");
  area.replaceChildren();
  if (selected.startsWith(month)) {
    area.append(node("strong", selected + " · " + daily.length + "건"));
    for (const a of daily)
      area.append(
        node(
          "p",
          a.title +
            " · " +
            (a.personalDay === selected ? "개인 알림 · " : "") +
            a.next,
        ),
      );
  }
}
function render() {
  calendar();
  const list = $("list");
  list.replaceChildren();
  const filter = $("filter").value;
  const records = state.activities.filter((a) =>
    filter === "mine" ? a.followed : a.kind === filter,
  );
  records.sort(
    (a, b) =>
      (a.calendarDay || "9999").localeCompare(b.calendarDay || "9999") ||
      a.title.localeCompare(b.title, "ko"),
  );
  for (const a of records) {
    const li = node("li", "");
    li.append(node("strong", a.title), node("p", a.group + " · " + a.next));
    if (a.kind === "program")
      li.append(
        node(
          "p",
          "참여 " +
            (a.attended ? "완료" : "미확인") +
            " · 설문 " +
            (a.surveyed
              ? "완료"
              : a.survey
                ? "제출 여부 미확인"
                : "안내 미확인"),
        ),
      );
    const dateLabel =
      a.kind === "notice"
        ? "공지 기간 종료"
        : a.kind === "exam"
          ? "시험일"
          : "프로그램 일정";
    li.append(
      node(
        "small",
        (a.day ? dateLabel + " " + a.day + " · " : "") +
          "마지막 확인 " +
          a.seen.slice(0, 16).replace("T", " "),
      ),
    );
    const actions = node("div", "", "actions");
    actions.append(link("학교 원문", a.url));
    if (a.kind === "program") {
      if (a.course)
        actions.append(
          link(
            "내 강의실",
            "https://lms.koreacu.ac.kr/course/view.php?id=" +
              a.course.course_id,
          ),
        );
      actions.append(
        link(
          "강의실·설문 목록",
          "https://portal.koreacu.ac.kr/ko/portfolio/6core-program/application-status?tab=progress",
        ),
      );
      if (!a.attended)
        actions.append(
          button("참여 완료로 기록", () => change(a.id, "attend", true)),
        );
      if (a.survey && !a.surveyed)
        actions.append(
          button("설문 제출로 기록", () => change(a.id, "survey", true)),
        );
      if (a.attended && !a.portalAttended)
        actions.append(
          button("참여 기록 취소", () => change(a.id, "attend", false)),
        );
      if (a.surveyed && !a.portalSurveyed)
        actions.append(
          button("설문 기록 취소", () => change(a.id, "survey", false)),
        );
    }
    actions.append(
      button(a.followed ? "챙기기 해제" : "내가 챙기기", () =>
        change(a.id, "follow", !a.followed),
      ),
    );
    if (a.followed) {
      const label = node("label", "개인 알림일 ");
      const input = node("input", "");
      input.type = "date";
      input.value = a.personalDay || "";
      input.onchange = () => change(a.id, "date", input.value);
      label.append(input);
      actions.append(label);
    }
    li.append(actions);
    list.append(li);
  }
  if (!records.length)
    list.append(
      node(
        "li",
        filter === "notice"
          ? "연결한 포털에서 학교·학부 공지를 열면 모집 소식이 여기에 표시됩니다."
          : "아직 활동이 없습니다. ‘학교 연결’에서 포털을 연결하세요.",
        "empty",
      ),
    );
  const alerts = $("alerts");
  alerts.replaceChildren(
    ...state.alerts.map((a) =>
      node("li", a.message + " · " + a.created.slice(0, 16).replace("T", " ")),
    ),
  );
  if (!alerts.children.length)
    alerts.append(node("li", "새 알림이 없습니다.", "empty"));
}
async function refresh() {
  if (pending) return;
  pending = true;
  try {
    const r = await fetch("/api/agenda");
    if (!r.ok) throw Error();
    const next = await r.json();
    if (
      JSON.stringify(next) !== JSON.stringify(state) ||
      !$("grid").children.length
    ) {
      state = next;
      render();
    }
    $("message").textContent = "";
  } catch {
    $("message").textContent = "로컬 플래너 서버에 연결할 수 없습니다.";
  } finally {
    pending = false;
  }
}
function move(diff) {
  const [y, m] = month.split("-").map(Number);
  month = new Date(Date.UTC(y, m - 1 + diff, 1)).toISOString().slice(0, 7);
  calendar();
}
$("prev").onclick = () => move(-1);
$("next").onclick = () => move(1);
$("today").onclick = () => {
  selected = kst.format(new Date());
  month = selected.slice(0, 7);
  calendar();
};
$("filter").onchange = render;
$("connect").onclick = async () => {
  const r = await fetch("/api/pair");
  $("token").value = (await r.json()).token;
  $("setup").showModal();
};
$("close").onclick = () => $("setup").close();
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("token").value);
    $("copy").textContent = "복사됨";
  } catch {
    $("token").select();
  }
};
refresh();
setInterval(() => {
  if (
    !document.hidden &&
    !["INPUT", "SELECT"].includes(document.activeElement.tagName)
  )
    refresh();
}, 15000);
