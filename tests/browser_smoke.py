# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.54,<2"]
# ///
"""격리한 Chrome에 실제 확장을 설치하고 학교 응답만 예시로 대체한다."""

import base64
import hashlib
import json
import os
import ssl
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
LOCAL = "http://127.0.0.1:3137"
SCHOOL = "https://portal.koreacu.ac.kr"
PATH = "/ko/portfolio/6core-program/application-status?tab=progress"


def program(number):
    return f"""<tr><td>{number}</td><td><div>학부</div><a href="/portfolio/6core-program/apply-for-assessment/10">가상 특강</a>
    <div>회차 {number}</div><div>2026.12.04 09:00</div><div>온라인</div></td><td></td>
    <td><button>온라인 강의실</button></td><td>10점</td><td><button>설문조사</button></td></tr>"""


def school(url):
    if url == "/api/widgets/todoList":
        return "application/json", "{}"
    if url == "/api/widgets/todoList/reload":
        return "application/json", json.dumps(
            {
                "exam": [
                    {
                        "courseId": 1,
                        "cmId": 11,
                        "courseName": "가상 과목",
                        "examTerm": "finaltest",
                        "startTime": "2026-12-10 15:00",
                    }
                ]
            }
        )
    if "/course/view.php" in url:
        html = '<h1>가상 특강 · 회차 1</h1><div id="region-main"><li class="modtype_vod"><img alt="완료하지 못함: 가상 영상"></li></div>'
    elif "/board/" in url:
        html = '<div role="button"><div>공지</div><div><p>[일반]</p><p>겨울 공모전 (12.5 ~ 1.3)</p></div><div>담당</div><div>2026-12-01</div><div>5</div></div>'
    elif "application-status" in url:
        html = "<table><tbody>" + program(1) + program(2) + "</tbody></table>"
        html += (
            "<button onclick='document.querySelector(\u0022tbody\u0022).innerHTML=this.dataset.row' data-row='"
            + program(3)
            + "'>2</button>"
        )
    else:
        html = """<button onclick="fetch('/api/widgets/todoList/reload',{method:'POST'})">재조회</button>"""
    return "text/html; charset=utf-8", "<!doctype html><meta charset=utf-8>" + html


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        mime, value = school(self.path)
        body = value.encode()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET

    def log_message(self, *args):
        pass


def mock_school(tmp):
    cert, key = str(Path(tmp) / "cert.pem"), str(Path(tmp) / "key.pem")
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=portal.koreacu.ac.kr",
            "-keyout",
            key,
            "-out",
            cert,
        ],
        check=True,
        capture_output=True,
    )
    http = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    http.socket = tls.wrap_socket(http.socket, server_side=True)
    Thread(target=http.serve_forever, daemon=True).start()
    public = subprocess.check_output(
        ["openssl", "x509", "-pubkey", "-noout", "-in", cert]
    )
    der = subprocess.check_output(
        ["openssl", "pkey", "-pubin", "-outform", "der"], input=public
    )
    fingerprint = base64.b64encode(hashlib.sha256(der).digest()).decode()
    return http, fingerprint


def main():
    with tempfile.TemporaryDirectory() as tmp:
        server = subprocess.Popen(
            [sys.executable, "-u", "server.py"],
            cwd=ROOT,
            env={**os.environ, "KCU_PLANNER_HOME": tmp},
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            if LOCAL not in server.stdout.readline():
                raise RuntimeError(
                    "3137 포트를 사용하는 플래너를 종료한 뒤 테스트하세요."
                )
            fixture, fingerprint = mock_school(tmp)
            with sync_playwright() as p:
                ext = ROOT / "extension"
                ctx = p.chromium.launch_persistent_context(
                    str(Path(tmp) / "chrome"),
                    channel="chromium",
                    headless=True,
                    args=[
                        "--no-proxy-server",
                        f"--ignore-certificate-errors-spki-list={fingerprint}",
                        f"--host-resolver-rules=MAP portal.koreacu.ac.kr 127.0.0.1:{fixture.server_port},MAP lms.koreacu.ac.kr 127.0.0.1:{fixture.server_port}",
                        f"--disable-extensions-except={ext}",
                        f"--load-extension={ext}",
                    ],
                )
                try:
                    worker = (
                        ctx.service_workers[0]
                        if ctx.service_workers
                        else ctx.wait_for_event("serviceworker")
                    )
                    ext_id = worker.url.split("/")[2]
                    ui = ctx.new_page()
                    ui.goto(LOCAL)
                    ui.get_by_role("button", name="학교 연결").click()
                    expect(ui.locator("#setup")).to_be_visible()
                    token = ui.locator("#token").input_value()
                    ui.get_by_role("button", name="닫기").click()
                    popup = ctx.new_page()
                    popup.goto(f"chrome-extension://{ext_id}/popup.html")
                    popup.locator("#token").fill(token)
                    popup.locator("#save").click()
                    expect(popup.locator("#msg")).to_contain_text("연결됐습니다")
                    popup.locator("#all").click()
                    expect(popup.locator("#all")).to_be_enabled(timeout=75000)
                    expect(popup.locator("#msg")).to_contain_text("3 / 1 / 1 / 1")
                    ui.reload()
                    expect(ui.locator("#list li")).to_have_count(4)
                    entry = ui.locator("#list li").filter(has_text="회차 1")
                    course = ctx.new_page()
                    course.goto("https://lms.koreacu.ac.kr/course/view.php?id=123")

                    def current_course():
                        return ui.request.get(LOCAL + "/api/agenda").json()[
                            "activities"
                        ]

                    import time

                    for _ in range(40):
                        if any(a["course"] for a in current_course()):
                            break
                        time.sleep(0.1)
                    assert any(
                        a["course"] and "0/1" in a["next"] for a in current_course()
                    )
                    course.locator("img").evaluate("(img)=>img.alt='완료함: 가상 영상'")
                    for _ in range(40):
                        if any(
                            a["course"] and a["course"]["done"] == 1
                            for a in current_course()
                        ):
                            break
                        time.sleep(0.1)
                    assert any(
                        a["course"] and "설문 참여 여부 확인" in a["next"]
                        for a in current_course()
                    )
                    entry.get_by_role("button", name="참여 완료로 기록").click()
                    expect(entry).to_contain_text("설문 참여 여부 확인")
                    entry.get_by_role("button", name="설문 제출로 기록").click()
                    expect(entry).to_contain_text("참여 기록 완료")
                    ui.locator("#filter").select_option("notice")
                    expect(ui.locator("#list li")).to_have_count(2)
                    expect(ui.locator("#list li").first).to_contain_text("2027-01-03")
                    ui.locator("#list li").first.get_by_role(
                        "button", name="내가 챙기기"
                    ).click()
                    ui.locator("#filter").select_option("mine")
                    expect(ui.locator("#list li")).to_have_count(5)
                    ui.set_viewport_size({"width": 390, "height": 844})
                    assert ui.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth"
                    )
                    print(
                        "Chrome 확장 연결, 4개 출처 갱신, 비교과 2페이지, 설문 기록, 공지 마감, 개인 캘린더, 모바일 너비 확인"
                    )
                finally:
                    ctx.close()
                    fixture.shutdown()
                    fixture.server_close()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
