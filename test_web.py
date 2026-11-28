"""웹 화면(선택 확장) 검사: 실제로 서버를 띄우고 HTTP 요청을 보내 결과를 확인한다.

실행: python tests/test_web.py   (프로젝트 폴더에서)
- 웹 요청의 결과 메시지가 터미널(v3) 명령의 출력과 같은지,
- 저장된 data.json 이 손으로 계산한 예상값과 정확히 같은지,
- 오류 요청 뒤에 파일이 그대로인지를 확인한다. 결과 표는 tests/web_results.md 에 저장된다.
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "web"))
import app  # noqa: E402

S, T = "2026271510", "2026271511"
SEED_PB = os.path.join(ROOT, "sample_data", "seed_with_powerbank.json")


def post(base, path, **fields):
    body = urllib.parse.urlencode(fields).encode("utf-8")
    request = urllib.request.Request(base + path, data=body, method="POST")
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")


def get(base, path):
    try:
        with urllib.request.urlopen(base + path) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")


def message_of(page):
    found = re.search(r'<div id="message" class="(ok|error)">(.*?)</div>', page, re.S)
    return (found.group(1), html.unescape(found.group(2))) if found else (None, None)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def cli(workdir, *args):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "v3_changed", "main.py"),
                           "cli.json", *args], cwd=workdir, capture_output=True,
                          text=True, encoding="utf-8", env=env)
    return (proc.stdout + proc.stderr).rstrip("\n")


def main():
    workdir = tempfile.mkdtemp()
    data_path = os.path.join(workdir, "data.json")
    shutil.copy(SEED_PB, data_path)
    shutil.copy(SEED_PB, os.path.join(workdir, "cli.json"))
    server = app.make_server(data_path, 0)
    base = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()

    rows, failures = [], 0

    def check(name, request, expected, actual, ok):
        nonlocal failures
        failures += 0 if ok else 1
        rows.append((name, request, str(expected), str(actual), ok))

    # W1 첫 화면: 제목, 품목별 재고·대여 기간 표
    status, page = get(base, "/")
    ok = (status == 200 and "공유 물품 대여" in page
          and "<td>보조배터리</td><td>1일</td><td>2</td>" in page
          and "<td>노트북</td><td>7일</td><td>2</td>" in page and "대여 중 (0건)" in page)
    check("W1 첫 화면", "GET /", "200, 재고표(노트북 7일·2, 보조배터리 1일·2), 대여 중 0건",
          f"{status}, 재고표·0건 {'확인' if ok else '불일치'}", ok)

    # W2 정상 대여: 화면 메시지 = 터미널 출력, 저장값 = 예상값
    status, page = post(base, "/rent", student=S, item="노트북", date="2026-11-23")
    kind, text = message_of(page)
    expect_msg = f"대여 완료: {S} 노트북 (반납기한 2026-11-30, 남은 재고 1)"
    expect_state = {"stock": {"노트북": 1, "웨어러블센서": 1, "보조배터리": 2},
                    "loans": [{"student": S, "item": "노트북", "rented": "2026-11-23", "due": "2026-11-30"}],
                    "log": [{"event": "rent", "student": S, "item": "노트북", "date": "2026-11-23"}]}
    cli_msg = cli(workdir, "rent", S, "노트북", "2026-11-23")
    ok = (status == 200 and kind == "ok" and text == expect_msg == cli_msg
          and read_json(data_path) == expect_state)
    check("W2 정상 대여", "POST /rent 노트북 2026-11-23", expect_msg + " / 저장값 일치",
          f"{kind}: {text} / 터미널 출력과 같음: {text == cli_msg}", ok)

    # W3 정상 반납(2일 연체): 메시지·저장값, 그리고 터미널 실행 결과 파일과 최종 동일
    status, page = post(base, "/return", student=S, item="노트북", date="2026-12-02")
    kind, text = message_of(page)
    expect_msg = f"반납 완료: {S} 노트북 (연체 2일, 연체료 2000원, 재고 2)"
    expect_state = {"stock": {"노트북": 2, "웨어러블센서": 1, "보조배터리": 2}, "loans": [],
                    "log": [{"event": "rent", "student": S, "item": "노트북", "date": "2026-11-23"},
                            {"event": "return", "student": S, "item": "노트북", "date": "2026-12-02",
                             "late_days": 2, "fee": 2000}]}
    cli_msg = cli(workdir, "return", S, "노트북", "2026-12-02")
    same_file = read_text(data_path) == read_text(os.path.join(workdir, "cli.json"))
    ok = (status == 200 and kind == "ok" and text == expect_msg == cli_msg
          and read_json(data_path) == expect_state and same_file)
    check("W3 정상 반납(2일 연체)", "POST /return 노트북 2026-12-02",
          expect_msg + " / 저장값 일치 / 터미널 실행 파일과 동일",
          f"{kind}: {text} / 파일 동일: {same_file}", ok)

    # W4 변경 기능: 보조배터리 9일 연체는 상한 10000원
    post(base, "/rent", student=T, item="보조배터리", date="2026-11-23")
    status, page = post(base, "/return", student=T, item="보조배터리", date="2026-12-03")
    kind, text = message_of(page)
    expect_msg = f"반납 완료: {T} 보조배터리 (연체 9일, 연체료 10000원, 재고 2)"
    ok = status == 200 and kind == "ok" and text == expect_msg
    check("W4 보조배터리 상한(9일 연체)", "POST /rent → POST /return 보조배터리 2026-12-03",
          expect_msg, f"{kind}: {text}", ok)

    # W5~W8 오류 요청: 오류 메시지가 화면에 나오고 파일은 그대로
    errors = [
        ("W5 잘못된 학번(9자리)", dict(student="202627151", item="노트북", date="2026-11-23"),
         "/rent", "오류: 학번은 숫자 10자리여야 합니다: 202627151"),
        ("W6 없는 품목(프로젝터)", dict(student=S, item="프로젝터", date="2026-11-23"),
         "/rent", "오류: 등록되지 않은 품목입니다: 프로젝터"),
        ("W7 대여 기록 없는 반납", dict(student=S, item="노트북", date="2026-12-05"),
         "/return", f"오류: 대여 기록이 없습니다: {S} 노트북"),
        ("W8 범위를 넘는 날짜", dict(student=S, item="노트북", date="9999-12-31"),
         "/rent", "오류: 반납기한이 지원하는 날짜 범위를 넘습니다: 9999-12-31"),
    ]
    for name, fields, path, expect_msg in errors:
        before = read_text(data_path)
        status, page = post(base, path, **fields)
        kind, text = message_of(page)
        ok = status == 200 and kind == "error" and text == expect_msg and read_text(data_path) == before
        check(name, f"POST {path} {fields['item']} {fields['date']}",
              expect_msg + " / 파일 불변", f"{kind}: {text} / 파일 불변: {read_text(data_path) == before}", ok)

    # W9 재고 0: 웨어러블센서 1개를 두 명이 대여
    post(base, "/rent", student=S, item="웨어러블센서", date="2026-11-23")
    before = read_text(data_path)
    status, page = post(base, "/rent", student=T, item="웨어러블센서", date="2026-11-23")
    kind, text = message_of(page)
    ok = kind == "error" and text == "오류: 재고가 없습니다: 웨어러블센서" and read_text(data_path) == before
    check("W9 재고 0", "POST /rent 웨어러블센서 (두 번째 신청)",
          "오류: 재고가 없습니다: 웨어러블센서 / 파일 불변", f"{kind}: {text}", ok)

    # W10 화면의 표가 저장 파일과 같은지, JSON 주소
    status, page = get(base, "/")
    state = read_json(data_path)
    status2, body = get(base, "/api/status")
    ok = (status == 200 and status2 == 200 and json.loads(body) == state
          and f"대여 중 ({len(state['loans'])}건)" in page)
    check("W10 현황 화면·JSON", "GET / , GET /api/status",
          "화면의 대여 건수와 /api/status 가 저장 파일과 같음", f"{status}/{status2}, 같음: {ok}", ok)

    # W11 없는 주소·너무 큰 요청·특수문자 처리
    s404, _ = get(base, "/nothing")
    s413, _ = post(base, "/rent", student="1" * 5000, item="노트북", date="2026-11-23")
    status, page = post(base, "/rent", student="<script>x</script>", item="노트북", date="2026-11-23")
    _, text = message_of(page)
    ok = s404 == 404 and s413 == 413 and "<script>x" not in page and "&lt;script&gt;" in page
    check("W11 없는 주소·큰 요청·특수문자", "GET /nothing, 5000자 요청, <script> 입력",
          "404, 413, 화면에 태그가 그대로 실행되지 않고 이스케이프", f"{s404}, {s413}, 이스케이프: {'&lt;script&gt;' in page}", ok)

    server.shutdown()

    lines = ["# 웹 화면 검사 결과 (예상 vs 실제)", "",
             "| 검사 | 요청 | 예상 | 실제 | 일치 |", "|---|---|---|---|---|"]
    for name, request, expect, actual, ok in rows:
        lines.append(f"| {name} | `{request}` | {expect.replace('|', '/')} | {actual.replace('|', '/')} | {'O' if ok else 'X'} |")
    lines += ["", f"합계: {len(rows) - failures}/{len(rows)} 일치, 불일치 {failures}"]
    with open(os.path.join(ROOT, "tests", "web_results.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{len(rows) - failures}/{len(rows)} 일치, 불일치 {failures} (표: tests/web_results.md)")
    for name, request, expect, actual, ok in rows:
        if not ok:
            print("불일치:", name, "\n  예상:", expect, "\n  실제:", actual)
    shutil.rmtree(workdir, ignore_errors=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
