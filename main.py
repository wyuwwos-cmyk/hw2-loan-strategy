"""v1 (구조 개선 전): 학과 공유 물품 대여 프로그램 기본 버전.

입력 검사, 품목별 규칙, 파일 저장, 출력이 한 파일에 섞여 있다.
사용법:
    python main.py <데이터파일> rent <학번> <품목> <날짜>
    python main.py <데이터파일> return <학번> <품목> <날짜>
    python main.py <데이터파일> status
"""
import json
import os
import re
import sys
from datetime import date, timedelta

USAGE = ("사용법: python main.py <데이터파일> rent <학번> <품목> <날짜> | "
         "return <학번> <품목> <날짜> | status")


def fail(message):
    print("오류: " + message)
    sys.exit(1)


# 품목별 규칙이 if/elif로 흩어져 있다 (새 품목을 넣으려면 두 함수를 모두 고쳐야 한다)
def due_days(item):
    if item == "노트북":
        return 7
    elif item == "웨어러블센서":
        return 3
    return None


def late_fee(item, late_days):
    if item == "노트북":
        return 1000 * late_days
    elif item == "웨어러블센서":
        return 500 * late_days
    return 0


def valid_data(data):
    """데이터 파일의 구조·자료형·날짜 형식이 맞는지 검사한다."""
    if not isinstance(data, dict):
        return False
    stock, loans, log = data.get("stock"), data.get("loans"), data.get("log")
    if not isinstance(stock, dict) or not isinstance(loans, list) or not isinstance(log, list):
        return False
    for count in stock.values():
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            return False
    for loan in loans:
        if not isinstance(loan, dict):
            return False
        for key in ("student", "item", "rented", "due"):
            if not isinstance(loan.get(key), str):
                return False
        try:
            date.fromisoformat(loan["rented"])
            date.fromisoformat(loan["due"])
        except ValueError:
            return False
    return True


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        fail("데이터 파일을 찾을 수 없습니다: " + path)
    except (json.JSONDecodeError, UnicodeDecodeError):
        fail("데이터 파일 형식이 올바르지 않습니다: " + path)
    if not valid_data(data):
        fail("데이터 파일 형식이 올바르지 않습니다: " + path)
    return data


def save(path, data):
    # 임시 파일에 먼저 쓰고 성공하면 교체한다 (쓰기에 실패해도 원본 파일은 그대로 남는다)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        fail("데이터 파일을 저장할 수 없습니다: " + path)


def check_student(student):
    if not re.fullmatch(r"\d{10}", student):
        fail("학번은 숫자 10자리여야 합니다: " + student)


def parse_date(text):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    fail("날짜는 YYYY-MM-DD 형식이어야 합니다: " + text)


def main():
    if len(sys.argv) < 3:
        fail(USAGE)
    path, command, args = sys.argv[1], sys.argv[2], sys.argv[3:]
    if command in ("rent", "return") and len(args) == 3:
        student, item, day_text = args
    elif command == "status" and len(args) == 0:
        student = item = day_text = None
    else:
        fail(USAGE)

    data = load(path)

    if command == "status":
        stock_text = ", ".join(f"{k}={v}" for k, v in data["stock"].items())
        print("재고: " + stock_text)
        print(f"대여 중: {len(data['loans'])}건")
        for loan in data["loans"]:
            print(f"- {loan['student']} {loan['item']} "
                  f"(대여 {loan['rented']}, 기한 {loan['due']})")
        return

    check_student(student)
    today = parse_date(day_text)
    if item not in data["stock"] or due_days(item) is None:
        fail("등록되지 않은 품목입니다: " + item)

    if command == "rent":
        if data["stock"][item] <= 0:
            fail("재고가 없습니다: " + item)
        try:
            due = today + timedelta(days=due_days(item))
        except OverflowError:
            fail("반납기한이 지원하는 날짜 범위를 넘습니다: " + today.isoformat())
        data["stock"][item] -= 1
        data["loans"].append({"student": student, "item": item,
                              "rented": today.isoformat(), "due": due.isoformat()})
        data["log"].append({"event": "rent", "student": student,
                            "item": item, "date": today.isoformat()})
        save(path, data)
        print(f"대여 완료: {student} {item} "
              f"(반납기한 {due.isoformat()}, 남은 재고 {data['stock'][item]})")
    else:
        found = None
        for loan in data["loans"]:
            if loan["student"] == student and loan["item"] == item:
                found = loan
                break
        if found is None:
            fail(f"대여 기록이 없습니다: {student} {item}")
        if today < date.fromisoformat(found["rented"]):
            fail("반납일이 대여일보다 빠릅니다: " + today.isoformat())
        late_days = max(0, (today - date.fromisoformat(found["due"])).days)
        fee = late_fee(item, late_days)
        data["loans"].remove(found)
        data["stock"][item] += 1
        data["log"].append({"event": "return", "student": student, "item": item,
                            "date": today.isoformat(), "late_days": late_days,
                            "fee": fee})
        save(path, data)
        print(f"반납 완료: {student} {item} "
              f"(연체 {late_days}일, 연체료 {fee}원, 재고 {data['stock'][item]})")


if __name__ == "__main__":
    main()
