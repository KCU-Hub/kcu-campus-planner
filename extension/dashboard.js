// 포털이 정상적으로 조회한 시험 목록에서 캘린더 필드만 전달한다.
(() => {
  const channel = "kcu-campus-planner:exam";
  let latest = null;
  const original = window.fetch;
  window.fetch = function (input, init) {
    const result = Reflect.apply(original, this, arguments);
    let address;
    try {
      address = new URL(input?.url || input, location.href);
    } catch {
      return result;
    }
    if (
      address.origin === location.origin &&
      ["/api/widgets/todoList", "/api/widgets/todoList/reload"].includes(
        address.pathname,
      )
    ) {
      result
        .then((response) => {
          if (!response.ok || response.redirected) return;
          return response
            .clone()
            .json()
            .then((body) => {
              const view = body?.data ?? body;
              if (!Array.isArray(view?.exam)) return;
              latest = view.exam.map(
                ({ courseId, courseName, cmId, idx, examTerm, startTime }) => ({
                  courseId,
                  courseName,
                  cmId,
                  idx,
                  examTerm,
                  startTime,
                }),
              );
              window.postMessage({ channel, exam: latest }, location.origin);
            });
        })
        .catch(() => {});
    }
    return result;
  };
  window.addEventListener("message", (event) => {
    if (
      event.source === window &&
      event.origin === location.origin &&
      event.data?.channel === channel &&
      event.data.request === true &&
      latest !== null
    )
      window.postMessage({ channel, exam: latest }, location.origin);
  });
})();
