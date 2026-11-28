"""처리 담당: 입력 검사와 대여·반납 흐름.

규칙(policies)과 저장(store)은 바깥에서 받아 쓴다. 파일 형식이나 품목 규칙이
바뀌어도 이 파일은 그대로 둘 수 있다.
"""
import re
from datetime import date, timedelta


class LoanError(Exception):
    """사용자에게 보여 줄 오류 메시지를 담는다."""


def check_student(student: str) -> None:
    if not re.fullmatch(r"\d{10}", student):
        raise LoanError("학번은 숫자 10자리여야 합니다: " + student)


def parse_date(text: str) -> date:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    raise LoanError("날짜는 YYYY-MM-DD 형식이어야 합니다: " + text)


class LoanService:
    def __init__(self, store, policies: dict):
        self.store = store
        self.policies = policies

    def _check_item(self, data: dict, item: str):
        if item not in data["stock"] or item not in self.policies:
            raise LoanError("등록되지 않은 품목입니다: " + item)
        return self.policies[item]

    def rent(self, student: str, item: str, day_text: str) -> str:
        data = self.store.load()
        check_student(student)
        today = parse_date(day_text)
        policy = self._check_item(data, item)
        if data["stock"][item] <= 0:
            raise LoanError("재고가 없습니다: " + item)
        try:
            due = today + timedelta(days=policy.due_days)
        except OverflowError:
            raise LoanError("반납기한이 지원하는 날짜 범위를 넘습니다: " + today.isoformat())
        data["stock"][item] -= 1
        data["loans"].append({"student": student, "item": item,
                              "rented": today.isoformat(), "due": due.isoformat()})
        data["log"].append({"event": "rent", "student": student,
                            "item": item, "date": today.isoformat()})
        self.store.save(data)
        return (f"대여 완료: {student} {item} "
                f"(반납기한 {due.isoformat()}, 남은 재고 {data['stock'][item]})")

    def give_back(self, student: str, item: str, day_text: str) -> str:
        data = self.store.load()
        check_student(student)
        today = parse_date(day_text)
        policy = self._check_item(data, item)
        found = next((loan for loan in data["loans"]
                      if loan["student"] == student and loan["item"] == item), None)
        if found is None:
            raise LoanError(f"대여 기록이 없습니다: {student} {item}")
        if today < date.fromisoformat(found["rented"]):
            raise LoanError("반납일이 대여일보다 빠릅니다: " + today.isoformat())
        late_days = max(0, (today - date.fromisoformat(found["due"])).days)
        fee = policy.late_fee(late_days)
        data["loans"].remove(found)
        data["stock"][item] += 1
        data["log"].append({"event": "return", "student": student, "item": item,
                            "date": today.isoformat(), "late_days": late_days,
                            "fee": fee})
        self.store.save(data)
        return (f"반납 완료: {student} {item} "
                f"(연체 {late_days}일, 연체료 {fee}원, 재고 {data['stock'][item]})")

    def status(self) -> str:
        data = self.store.load()
        lines = ["재고: " + ", ".join(f"{k}={v}" for k, v in data["stock"].items()),
                 f"대여 중: {len(data['loans'])}건"]
        for loan in data["loans"]:
            lines.append(f"- {loan['student']} {loan['item']} "
                         f"(대여 {loan['rented']}, 기한 {loan['due']})")
        return "\n".join(lines)
