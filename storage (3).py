"""저장 담당: JSON 파일을 읽고 쓰는 일만 한다."""
import json
import os
from datetime import date

from service import LoanError


def is_valid(data) -> bool:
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


class JsonStore:
    def __init__(self, path: str):
        self.path = path

    def load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            raise LoanError("데이터 파일을 찾을 수 없습니다: " + self.path)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise LoanError("데이터 파일 형식이 올바르지 않습니다: " + self.path)
        if not is_valid(data):
            raise LoanError("데이터 파일 형식이 올바르지 않습니다: " + self.path)
        return data

    def save(self, data: dict) -> None:
        # 임시 파일에 먼저 쓰고 성공하면 교체한다 (쓰기에 실패해도 원본 파일은 그대로 남는다)
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise LoanError("데이터 파일을 저장할 수 없습니다: " + self.path)
