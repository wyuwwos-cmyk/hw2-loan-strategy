"""선택 확장(앱·웹 가산점): v3 대여 프로그램을 브라우저에서 쓰는 웹 화면.

기본 과제의 대여·반납·현황 기능은 그대로 v3_changed 의 LoanService 를 부른다.
이 파일은 "입력·출력" 층만 새로 만든 것이며 표준 라이브러리만 사용한다.

실행 (프로젝트 폴더에서):
    python web/app.py data.json            # 브라우저에서 http://127.0.0.1:8000 접속
    python web/app.py data.json --port 8080
data.json 이 없으면 sample_data/seed_with_powerbank.json 을 복사해 새로 만든다.
"""
import argparse
import html
import json
import os
import shutil
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "v3_changed"))

from policies import POLICIES          # noqa: E402  (v3 의 품목 규칙)
from service import LoanError, LoanService  # noqa: E402
from storage import JsonStore          # noqa: E402

MAX_BODY = 4096  # 폼 데이터는 작으므로 그보다 큰 요청은 거절한다

PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>공유 물품 대여</title>
<style>
 body {{ font-family: "Malgun Gothic", "Noto Sans CJK KR", sans-serif; margin: 0; background: #f5f7fa; color: #1b2733; }}
 header {{ background: #1f3a5f; color: #fff; padding: 14px 24px; }}
 header h1 {{ margin: 0; font-size: 20px; }}
 main {{ max-width: 960px; margin: 18px auto; padding: 0 16px; }}
 #message {{ padding: 10px 14px; border-radius: 6px; margin-bottom: 14px; }}
 #message.ok {{ background: #e2f3e5; border: 1px solid #8cc99a; }}
 #message.error {{ background: #fde8e8; border: 1px solid #e29a9a; }}
 .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
 section {{ background: #fff; border: 1px solid #d5dbe3; border-radius: 8px; padding: 14px 16px; margin-bottom: 14px; }}
 h2 {{ margin: 0 0 10px; font-size: 16px; }}
 label {{ display: block; font-size: 13px; margin: 8px 0 3px; }}
 input, select {{ width: 100%; box-sizing: border-box; padding: 7px; border: 1px solid #b8c2cf; border-radius: 5px; font-size: 14px; }}
 button {{ margin-top: 12px; padding: 8px 16px; background: #1f3a5f; color: #fff; border: 0; border-radius: 5px; font-size: 14px; cursor: pointer; }}
 table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
 th, td {{ border-bottom: 1px solid #e3e8ee; padding: 6px 8px; text-align: left; }}
 th {{ background: #eef2f7; }}
 .muted {{ color: #66758a; font-size: 13px; }}
 @media (max-width: 700px) {{ .grid {{ grid-template-columns: 1fr; }} }}
</style></head>
<body>
<header><h1>학과 실습실 공유 물품 대여</h1></header>
<main>
{message}
<div class="grid">
 <section>
  <h2>대여</h2>
  <form method="post" action="/rent" id="rent-form">
   <label>학번 (숫자 10자리)</label><input name="student" required pattern="[0-9]{{10}}" inputmode="numeric">
   <label>품목</label><select name="item">{options}</select>
   <label>대여일</label><input name="date" type="date" value="{today}" required>
   <button type="submit">대여하기</button>
  </form>
 </section>
 <section>
  <h2>반납</h2>
  <form method="post" action="/return" id="return-form">
   <label>학번 (숫자 10자리)</label><input name="student" required pattern="[0-9]{{10}}" inputmode="numeric">
   <label>품목</label><select name="item">{options}</select>
   <label>반납일</label><input name="date" type="date" value="{today}" required>
   <button type="submit">반납하기</button>
  </form>
 </section>
</div>
<section>
 <h2>재고와 대여 규칙</h2>
 <table id="stock-table"><tr><th>품목</th><th>대여 기간</th><th>남은 재고</th></tr>{stock_rows}</table>
</section>
<section>
 <h2>대여 중 ({loan_count}건)</h2>
 <table id="loan-table"><tr><th>학번</th><th>품목</th><th>대여일</th><th>반납기한</th></tr>{loan_rows}</table>
</section>
<p class="muted">v3_changed 의 LoanService 를 그대로 사용합니다. 터미널 명령과 같은 규칙·메시지가 적용됩니다.</p>
</main></body></html>
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


class LoanHandler(BaseHTTPRequestHandler):
    store: JsonStore = None
    service: LoanService = None

    # ---------- 화면 만들기 ----------
    def render(self, message_text: str = "", ok: bool = True) -> bytes:
        try:
            data = self.store.load()
        except LoanError as error:   # 데이터 파일이 없거나 깨진 경우에도 화면은 열린다
            data = {"stock": {}, "loans": [], "log": []}
            message_text, ok = "오류: " + str(error), False
        message = ""
        if message_text:
            message = f'<div id="message" class="{"ok" if ok else "error"}">{esc(message_text)}</div>'
        options = "".join(f"<option>{esc(name)}</option>" for name in POLICIES)
        stock_rows = "".join(
            f"<tr><td>{esc(item)}</td><td>{esc(POLICIES[item].due_days)}일</td><td>{esc(count)}</td></tr>"
            if item in POLICIES else
            f"<tr><td>{esc(item)}</td><td>규칙 없음</td><td>{esc(count)}</td></tr>"
            for item, count in data["stock"].items())
        loan_rows = "".join(
            f"<tr><td>{esc(l['student'])}</td><td>{esc(l['item'])}</td>"
            f"<td>{esc(l['rented'])}</td><td>{esc(l['due'])}</td></tr>" for l in data["loans"])
        return PAGE.format(message=message, options=options, today=date.today().isoformat(),
                           stock_rows=stock_rows, loan_rows=loan_rows,
                           loan_count=len(data["loans"])).encode("utf-8")

    def send(self, status: int, body: bytes, content_type: str = "text/html; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ---------- 요청 처리 ----------
    def do_GET(self):
        if self.path == "/":
            self.send(200, self.render())
        elif self.path == "/api/status":
            try:
                body = json.dumps(self.store.load(), ensure_ascii=False).encode("utf-8")
                self.send(200, body, "application/json; charset=utf-8")
            except LoanError as error:
                body = json.dumps({"error": str(error)}, ensure_ascii=False).encode("utf-8")
                self.send(500, body, "application/json; charset=utf-8")
        else:
            self.send(404, "찾을 수 없는 주소입니다.".encode("utf-8"), "text/plain; charset=utf-8")

    def do_POST(self):
        if self.path not in ("/rent", "/return"):
            self.send(404, "찾을 수 없는 주소입니다.".encode("utf-8"), "text/plain; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self.send(411, "Content-Length 가 필요합니다.".encode("utf-8"), "text/plain; charset=utf-8")
            return
        if length > MAX_BODY:
            self.send(413, "요청이 너무 큽니다.".encode("utf-8"), "text/plain; charset=utf-8")
            return
        form = parse_qs(self.rfile.read(length).decode("utf-8", errors="replace"))
        student, item, day = (form.get(key, [""])[0].strip() for key in ("student", "item", "date"))
        try:
            if self.path == "/rent":
                message = self.service.rent(student, item, day)
            else:
                message = self.service.give_back(student, item, day)
            self.send(200, self.render(message, ok=True))
        except LoanError as error:
            self.send(200, self.render("오류: " + str(error), ok=False))

    def log_message(self, fmt, *args):   # 터미널을 어지럽히지 않도록 접속 로그는 끈다
        pass


def make_server(data_path: str, port: int = 8000) -> HTTPServer:
    """주어진 데이터 파일로 서버 객체를 만든다 (port=0 이면 빈 포트를 자동 선택)."""
    LoanHandler.store = JsonStore(data_path)
    LoanHandler.service = LoanService(LoanHandler.store, POLICIES)
    return HTTPServer(("127.0.0.1", port), LoanHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="공유 물품 대여 웹 화면")
    parser.add_argument("data", help="데이터 파일 경로 (없으면 예시 데이터를 복사해 만든다)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not os.path.exists(args.data):
        shutil.copy(os.path.join(ROOT, "sample_data", "seed_with_powerbank.json"), args.data)
        print(f"{args.data} 가 없어 예시 데이터를 복사해 만들었습니다.")
    server = make_server(args.data, args.port)
    print(f"http://127.0.0.1:{server.server_port} 에서 실행 중입니다. 종료는 Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n종료합니다.")


if __name__ == "__main__":
    main()
