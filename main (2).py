"""입력·출력 담당: 명령줄을 읽어 서비스를 부르고 결과를 출력한다.

사용법:
    python main.py <데이터파일> rent <학번> <품목> <날짜>
    python main.py <데이터파일> return <학번> <품목> <날짜>
    python main.py <데이터파일> status
"""
import sys

from policies import POLICIES
from service import LoanError, LoanService
from storage import JsonStore

USAGE = ("사용법: python main.py <데이터파일> rent <학번> <품목> <날짜> | "
         "return <학번> <품목> <날짜> | status")


def run(argv: list) -> str:
    if len(argv) < 2:
        raise LoanError(USAGE)
    path, command, args = argv[0], argv[1], argv[2:]
    service = LoanService(JsonStore(path), POLICIES)
    if command == "rent" and len(args) == 3:
        return service.rent(*args)
    if command == "return" and len(args) == 3:
        return service.give_back(*args)
    if command == "status" and not args:
        return service.status()
    raise LoanError(USAGE)


def main() -> None:
    try:
        print(run(sys.argv[1:]))
    except LoanError as error:
        print("오류: " + str(error))
        sys.exit(1)


if __name__ == "__main__":
    main()
