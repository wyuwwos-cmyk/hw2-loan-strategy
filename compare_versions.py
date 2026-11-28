"""검사 코드: 같은 입력으로 v1·v2·v3을 실행하고 예상 결과와 비교한다.

실행: python tests/compare_versions.py   (프로젝트 폴더에서)

각 검사 상황은 새 데이터 파일(seed 복사본)에서 명령을 차례로 실행한다. 명령마다
  1) (종료 코드, 출력)을 예상값과 비교하고,
  2) 저장 파일을 확인한다.
       - 성공한 대여·반납: 손으로 계산해 적어 둔 예상 stock·loans·log 와 정확히 같은지 비교
       - 오류 또는 status: 명령 직전과 직후의 파일 내용이 완전히 같은지 비교
마지막에는 버전 사이의 최종 저장 파일이 같은지도 비교한다(v1=v2, 변경 검사는 v2≠v3).
결과 표는 tests/results.md 에 저장된다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSIONS = {"v1": "v1_before", "v2": "v2_refactored", "v3": "v3_changed"}
SEED_BASE = os.path.join(ROOT, "sample_data", "seed_base.json")
SEED_PB = os.path.join(ROOT, "sample_data", "seed_with_powerbank.json")
SEED_BROKEN = os.path.join(ROOT, "sample_data", "seed_broken.json")            # JSON 형식이 깨진 파일
SEED_NOKEYS = os.path.join(ROOT, "sample_data", "seed_missing_keys.json")      # loans·log 항목이 없는 파일

S = "2026271510"   # 예시 학번
T = "2026271511"


# ---- 예상 저장값을 손으로 적기 위한 작은 도우미 (프로그램 코드는 가져오지 않는다) ----
def loan(student, item, rented, due):
    return {"student": student, "item": item, "rented": rented, "due": due}


def rent_log(student, item, day):
    return {"event": "rent", "student": student, "item": item, "date": day}


def ret_log(student, item, day, late_days, fee):
    return {"event": "return", "student": student, "item": item, "date": day,
            "late_days": late_days, "fee": fee}


def state(stock, loans, log):
    return {"stock": stock, "loans": loans, "log": log}


# 한 검사 = (이름, 종류, seed, [(명령 인자, {버전 묶음: (종료 코드, 예상 출력)}, 예상 저장값 또는 None)])
# 예상 출력이 모든 버전에서 같으면 "all" 키 하나만 쓴다.
# 예상 저장값은 성공(종료 코드 0)하는 대여·반납 단계에만 적는다. 그 밖의 단계는 "파일 불변"을 검사한다.
RENT_N = rent_log(S, "노트북", "2026-11-23")
RENT_SENSOR_S = rent_log(S, "웨어러블센서", "2026-11-23")

CASES = [
    ("A1 정상: 노트북 대여 후 2일 연체 반납", "정상", SEED_BASE, [
        (["rent", S, "노트북", "2026-11-23"],
         {"all": (0, f"대여 완료: {S} 노트북 (반납기한 2026-11-30, 남은 재고 1)")},
         state({"노트북": 1, "웨어러블센서": 1},
               [loan(S, "노트북", "2026-11-23", "2026-11-30")], [RENT_N])),
        (["return", S, "노트북", "2026-12-02"],
         {"all": (0, f"반납 완료: {S} 노트북 (연체 2일, 연체료 2000원, 재고 2)")},
         state({"노트북": 2, "웨어러블센서": 1}, [],
               [RENT_N, ret_log(S, "노트북", "2026-12-02", 2, 2000)])),
    ]),
    ("A1b 정상: 웨어러블센서 대여 후 2일 연체 반납", "정상", SEED_BASE, [
        (["rent", S, "웨어러블센서", "2026-11-23"],
         {"all": (0, f"대여 완료: {S} 웨어러블센서 (반납기한 2026-11-26, 남은 재고 0)")},
         state({"노트북": 2, "웨어러블센서": 0},
               [loan(S, "웨어러블센서", "2026-11-23", "2026-11-26")], [RENT_SENSOR_S])),
        (["return", S, "웨어러블센서", "2026-11-28"],
         {"all": (0, f"반납 완료: {S} 웨어러블센서 (연체 2일, 연체료 1000원, 재고 1)")},
         state({"노트북": 2, "웨어러블센서": 1}, [],
               [RENT_SENSOR_S, ret_log(S, "웨어러블센서", "2026-11-28", 2, 1000)])),
    ]),
    ("A2 경계: 반납기한 당일 반납(연체 0일)", "경계", SEED_BASE, [
        (["rent", T, "웨어러블센서", "2026-11-23"],
         {"all": (0, f"대여 완료: {T} 웨어러블센서 (반납기한 2026-11-26, 남은 재고 0)")},
         state({"노트북": 2, "웨어러블센서": 0},
               [loan(T, "웨어러블센서", "2026-11-23", "2026-11-26")],
               [rent_log(T, "웨어러블센서", "2026-11-23")])),
        (["return", T, "웨어러블센서", "2026-11-26"],
         {"all": (0, f"반납 완료: {T} 웨어러블센서 (연체 0일, 연체료 0원, 재고 1)")},
         state({"노트북": 2, "웨어러블센서": 1}, [],
               [rent_log(T, "웨어러블센서", "2026-11-23"),
                ret_log(T, "웨어러블센서", "2026-11-26", 0, 0)])),
    ]),
    ("A3 경계: 재고 0일 때 대여", "경계", SEED_BASE, [
        (["rent", S, "웨어러블센서", "2026-11-23"],
         {"all": (0, f"대여 완료: {S} 웨어러블센서 (반납기한 2026-11-26, 남은 재고 0)")},
         state({"노트북": 2, "웨어러블센서": 0},
               [loan(S, "웨어러블센서", "2026-11-23", "2026-11-26")], [RENT_SENSOR_S])),
        (["rent", T, "웨어러블센서", "2026-11-23"],
         {"all": (1, "오류: 재고가 없습니다: 웨어러블센서")}, None),
    ]),
    ("A4 잘못된 입력: 학번 9자리·없는 날짜·형식 오류, 파일은 그대로", "잘못된 입력", SEED_BASE, [
        (["rent", "202627151", "노트북", "2026-11-23"],
         {"all": (1, "오류: 학번은 숫자 10자리여야 합니다: 202627151")}, None),
        (["rent", S, "노트북", "2026-13-01"],
         {"all": (1, "오류: 날짜는 YYYY-MM-DD 형식이어야 합니다: 2026-13-01")}, None),
        (["rent", S, "노트북", "11/23"],
         {"all": (1, "오류: 날짜는 YYYY-MM-DD 형식이어야 합니다: 11/23")}, None),
        (["status"],
         {"all": (0, "재고: 노트북=2, 웨어러블센서=1\n대여 중: 0건")}, None),
    ]),
    ("A5 잘못된 입력: 없는 품목(프로젝터)", "잘못된 입력", SEED_BASE, [
        (["rent", S, "프로젝터", "2026-11-23"],
         {"all": (1, "오류: 등록되지 않은 품목입니다: 프로젝터")}, None),
    ]),
    ("A6 잘못된 입력: 대여 기록 없는 반납", "잘못된 입력", SEED_BASE, [
        (["return", S, "노트북", "2026-11-24"],
         {"all": (1, f"오류: 대여 기록이 없습니다: {S} 노트북")}, None),
    ]),
    ("A7 잘못된 입력: 반납일이 대여일보다 빠름", "잘못된 입력", SEED_BASE, [
        (["rent", S, "노트북", "2026-11-23"],
         {"all": (0, f"대여 완료: {S} 노트북 (반납기한 2026-11-30, 남은 재고 1)")},
         state({"노트북": 1, "웨어러블센서": 1},
               [loan(S, "노트북", "2026-11-23", "2026-11-30")], [RENT_N])),
        (["return", S, "노트북", "2026-11-22"],
         {"all": (1, "오류: 반납일이 대여일보다 빠릅니다: 2026-11-22")}, None),
        (["status"],
         {"all": (0, "재고: 노트북=1, 웨어러블센서=1\n대여 중: 1건\n"
                     f"- {S} 노트북 (대여 2026-11-23, 기한 2026-11-30)")}, None),
    ]),
    ("A8 잘못된 입력: 명령 형식 오류", "잘못된 입력", SEED_BASE, [
        (["rent", S, "노트북"],
         {"all": (1, "오류: 사용법: python main.py <데이터파일> rent <학번> <품목> <날짜> | "
                     "return <학번> <품목> <날짜> | status")}, None),
    ]),
    ("A9 잘못된 입력: 반납기한 계산이 날짜 범위를 넘는 대여(9999-12-31)", "잘못된 입력", SEED_BASE, [
        (["rent", S, "노트북", "9999-12-31"],
         {"all": (1, "오류: 반납기한이 지원하는 날짜 범위를 넘습니다: 9999-12-31")}, None),
    ]),
    ("A10 경계: 반납기한이 지원 범위의 마지막 날(9999-12-24 대여, 기한 9999-12-31)", "경계", SEED_BASE, [
        (["rent", S, "노트북", "9999-12-24"],
         {"all": (0, f"대여 완료: {S} 노트북 (반납기한 9999-12-31, 남은 재고 1)")},
         state({"노트북": 1, "웨어러블센서": 1},
               [loan(S, "노트북", "9999-12-24", "9999-12-31")],
               [rent_log(S, "노트북", "9999-12-24")])),
    ]),
    ("A11 잘못된 입력: JSON 형식이 깨진 데이터 파일", "잘못된 입력", SEED_BROKEN, [
        (["status"],
         {"all": (1, "오류: 데이터 파일 형식이 올바르지 않습니다: data.json")}, None),
    ]),
    ("A12 잘못된 입력: loans·log 항목이 없는 데이터 파일", "잘못된 입력", SEED_NOKEYS, [
        (["rent", S, "노트북", "2026-11-23"],
         {"all": (1, "오류: 데이터 파일 형식이 올바르지 않습니다: data.json")}, None),
    ]),
    ("A13 잘못된 입력: stock이 객체가 아니라 목록인 데이터 파일", "잘못된 입력",
     {"stock": ["노트북"], "loans": [], "log": []}, [
        (["status"],
         {"all": (1, "오류: 데이터 파일 형식이 올바르지 않습니다: data.json")}, None),
    ]),
    ("A14 잘못된 입력: loans가 목록이 아니라 객체인 데이터 파일", "잘못된 입력",
     {"stock": {"노트북": 2}, "loans": {}, "log": []}, [
        (["rent", S, "노트북", "2026-11-23"],
         {"all": (1, "오류: 데이터 파일 형식이 올바르지 않습니다: data.json")}, None),
    ]),
    ("A15 잘못된 입력: 재고 값이 숫자가 아닌 데이터 파일", "잘못된 입력",
     {"stock": {"노트북": "2"}, "loans": [], "log": []}, [
        (["status"],
         {"all": (1, "오류: 데이터 파일 형식이 올바르지 않습니다: data.json")}, None),
    ]),
    ("A16 잘못된 입력: 대여 기록의 날짜가 잘못된 데이터 파일", "잘못된 입력",
     {"stock": {"노트북": 1},
      "loans": [{"student": S, "item": "노트북", "rented": "2026-13-45", "due": "2026-11-30"}],
      "log": []}, [
        (["return", S, "노트북", "2026-12-02"],
         {"all": (1, "오류: 데이터 파일 형식이 올바르지 않습니다: data.json")}, None),
    ]),
    ("A17 잘못된 입력: 저장 중 쓰기 실패(임시 파일 경로가 폴더라 쓸 수 없음), 원본 파일 유지", "잘못된 입력",
     SEED_BASE, [
        (["rent", S, "노트북", "2026-11-23"],
         {"all": (1, "오류: 데이터 파일을 저장할 수 없습니다: data.json")}, None),
    ], lambda workdir: os.mkdir(os.path.join(workdir, "data.json.tmp"))),
    # ---- 작은 변경(보조배터리 추가) 검사: v3에서만 결과가 달라지는 것이 의도된 변경 ----
    ("C1 변경: 보조배터리 대여·3일 연체 반납(상한 미만)", "변경", SEED_PB, [
        (["rent", S, "보조배터리", "2026-11-23"],
         {"v1v2": (1, "오류: 등록되지 않은 품목입니다: 보조배터리"),
          "v3": (0, f"대여 완료: {S} 보조배터리 (반납기한 2026-11-24, 남은 재고 1)")},
         state({"노트북": 2, "웨어러블센서": 1, "보조배터리": 1},
               [loan(S, "보조배터리", "2026-11-23", "2026-11-24")],
               [rent_log(S, "보조배터리", "2026-11-23")])),
        (["return", S, "보조배터리", "2026-11-27"],
         {"v1v2": (1, "오류: 등록되지 않은 품목입니다: 보조배터리"),
          "v3": (0, f"반납 완료: {S} 보조배터리 (연체 3일, 연체료 6000원, 재고 2)")},
         state({"노트북": 2, "웨어러블센서": 1, "보조배터리": 2}, [],
               [rent_log(S, "보조배터리", "2026-11-23"),
                ret_log(S, "보조배터리", "2026-11-27", 3, 6000)])),
    ]),
    ("C2 변경: 연체료 상한 경계(5일=상한 도달, 9일=상한 초과)", "변경", SEED_PB, [
        (["rent", S, "보조배터리", "2026-11-23"],
         {"v1v2": (1, "오류: 등록되지 않은 품목입니다: 보조배터리"),
          "v3": (0, f"대여 완료: {S} 보조배터리 (반납기한 2026-11-24, 남은 재고 1)")},
         state({"노트북": 2, "웨어러블센서": 1, "보조배터리": 1},
               [loan(S, "보조배터리", "2026-11-23", "2026-11-24")],
               [rent_log(S, "보조배터리", "2026-11-23")])),
        (["rent", T, "보조배터리", "2026-11-23"],
         {"v1v2": (1, "오류: 등록되지 않은 품목입니다: 보조배터리"),
          "v3": (0, f"대여 완료: {T} 보조배터리 (반납기한 2026-11-24, 남은 재고 0)")},
         state({"노트북": 2, "웨어러블센서": 1, "보조배터리": 0},
               [loan(S, "보조배터리", "2026-11-23", "2026-11-24"),
                loan(T, "보조배터리", "2026-11-23", "2026-11-24")],
               [rent_log(S, "보조배터리", "2026-11-23"),
                rent_log(T, "보조배터리", "2026-11-23")])),
        (["return", S, "보조배터리", "2026-11-29"],
         {"v1v2": (1, "오류: 등록되지 않은 품목입니다: 보조배터리"),
          "v3": (0, f"반납 완료: {S} 보조배터리 (연체 5일, 연체료 10000원, 재고 1)")},
         state({"노트북": 2, "웨어러블센서": 1, "보조배터리": 1},
               [loan(T, "보조배터리", "2026-11-23", "2026-11-24")],
               [rent_log(S, "보조배터리", "2026-11-23"),
                rent_log(T, "보조배터리", "2026-11-23"),
                ret_log(S, "보조배터리", "2026-11-29", 5, 10000)])),
        (["return", T, "보조배터리", "2026-12-03"],
         {"v1v2": (1, "오류: 등록되지 않은 품목입니다: 보조배터리"),
          "v3": (0, f"반납 완료: {T} 보조배터리 (연체 9일, 연체료 10000원, 재고 2)")},
         state({"노트북": 2, "웨어러블센서": 1, "보조배터리": 2}, [],
               [rent_log(S, "보조배터리", "2026-11-23"),
                rent_log(T, "보조배터리", "2026-11-23"),
                ret_log(S, "보조배터리", "2026-11-29", 5, 10000),
                ret_log(T, "보조배터리", "2026-12-03", 9, 10000)])),
    ]),
    ("C3 변경 후에도 기존 품목 규칙 유지(노트북 연체료)", "변경", SEED_PB, [
        (["rent", S, "노트북", "2026-11-23"],
         {"all": (0, f"대여 완료: {S} 노트북 (반납기한 2026-11-30, 남은 재고 1)")},
         state({"노트북": 1, "웨어러블센서": 1, "보조배터리": 2},
               [loan(S, "노트북", "2026-11-23", "2026-11-30")], [RENT_N])),
        (["return", S, "노트북", "2026-12-02"],
         {"all": (0, f"반납 완료: {S} 노트북 (연체 2일, 연체료 2000원, 재고 2)")},
         state({"노트북": 2, "웨어러블센서": 1, "보조배터리": 2}, [],
               [RENT_N, ret_log(S, "노트북", "2026-12-02", 2, 2000)])),
    ]),
]


def run_version(folder, workdir, args):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, folder, "main.py"), "data.json", *args],
        cwd=workdir, capture_output=True, text=True, encoding="utf-8", env=env)
    return proc.returncode, (proc.stdout + proc.stderr).rstrip("\n")


def expected_for(version, table):
    if "all" in table:
        return table["all"]
    return table["v3"] if version == "v3" else table["v1v2"]


def read_file(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def main():
    rows, failures = [], 0
    for name, kind, seed, steps, *rest in CASES:
        setup = rest[0] if rest else None
        finals = {}
        for version, folder in VERSIONS.items():
            workdir = tempfile.mkdtemp()
            data_path = os.path.join(workdir, "data.json")
            if isinstance(seed, dict):          # 검사 코드 안에서 직접 만든 잘못된 데이터
                with open(data_path, "w", encoding="utf-8") as f:
                    json.dump(seed, f, ensure_ascii=False)
            else:
                shutil.copy(seed, data_path)
            if setup:
                setup(workdir)
            for i, (args, table, exp_state) in enumerate(steps, 1):
                before = read_file(data_path)
                actual = run_version(folder, workdir, args)
                after = read_file(data_path)
                expect = expected_for(version, table)
                out_ok = actual == expect
                changes_file = expect[0] == 0 and args[0] != "status"
                if changes_file:
                    assert exp_state is not None, f"{name} 단계 {i}: 예상 저장값이 필요합니다"
                    store_ok = json.loads(after) == exp_state
                    store_text = "예상 stock·loans·log와 일치"
                else:
                    store_ok = after == before
                    store_text = "명령 직전·직후 파일 동일"
                ok = out_ok and store_ok
                failures += 0 if ok else 1
                rows.append((name, kind, i, " ".join(args), version, expect, actual,
                             store_text if store_ok else "저장값 불일치: " + store_text, ok))
            finals[version] = read_file(data_path)
            shutil.rmtree(workdir)
        same12 = finals["v1"] == finals["v2"]
        same23 = finals["v2"] == finals["v3"]
        expect_same23 = kind != "변경" or name.startswith("C3")
        saved_ok = same12 and (same23 if expect_same23 else not same23)
        failures += 0 if saved_ok else 1
        rows.append((name, kind, 0, "[버전 간 최종 파일 비교]", "v1=v2 / v2=v3",
                     f"v1=v2: True, v2=v3: {expect_same23}",
                     f"v1=v2: {same12}, v2=v3: {same23}", "-", saved_ok))

    lines = ["# 검사 결과 (예상 vs 실제)", "",
             "| 검사 | 종류 | 단계 | 명령 | 버전 | 예상 | 실제 | 저장 파일 검사 | 일치 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for name, kind, i, cmd, ver, exp, act, store, ok in rows:
        lines.append(f"| {name} | {kind} | {i or '-'} | `{cmd}` | {ver} | "
                     f"{str(exp).replace('|', '/')} | {str(act).replace('|', '/')} | "
                     f"{store} | {'O' if ok else 'X'} |")
    total = len(rows)
    lines += ["", f"합계: {total - failures}/{total} 일치, 불일치 {failures}"]
    out = os.path.join(ROOT, "tests", "results.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{total - failures}/{total} 일치, 불일치 {failures} (표: tests/results.md)")
    for name, kind, i, cmd, ver, exp, act, store, ok in rows:
        if not ok:
            print("불일치:", name, ver, cmd, "\n  예상:", exp, "\n  실제:", act, "\n  저장:", store)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
