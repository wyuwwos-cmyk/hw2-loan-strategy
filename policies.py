"""품목별 대여 규칙 (Strategy 패턴).

대여 기간과 연체료 계산을 규칙 객체 하나에 모은다.
서비스 코드는 이 파일의 클래스 이름을 모르고 LoanPolicy 인터페이스만 사용한다.
"""
from abc import ABC, abstractmethod


class LoanPolicy(ABC):
    due_days: int  # 대여 기간(일)

    @abstractmethod
    def late_fee(self, late_days: int) -> int:
        """연체 일수에 따른 연체료(원)를 돌려준다."""


class LaptopPolicy(LoanPolicy):
    due_days = 7

    def late_fee(self, late_days: int) -> int:
        return 1000 * late_days


class SensorPolicy(LoanPolicy):
    due_days = 3

    def late_fee(self, late_days: int) -> int:
        return 500 * late_days


# 품목 이름 -> 규칙 객체. 새 품목은 여기에 한 줄을 더해 등록한다.
POLICIES = {
    "노트북": LaptopPolicy(),
    "웨어러블센서": SensorPolicy(),
}
