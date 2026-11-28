# 학과 공유 물품 대여 프로그램 (과제2: 기능 분리와 Strategy 패턴)

학과 실습실의 공유 물품(노트북, 웨어러블 센서 등)을 대여·반납하고, 연체료를 계산해
JSON 파일에 저장하는 터미널 프로그램입니다.

## 환경
- Python 3.10 이상 (작성·검사: Python 3.13)
- 외부 패키지 없음 (표준 라이브러리만 사용) → requirements.txt 불필요

## 폴더 구성
| 폴더/파일 | 내용 |
|---|---|
| `v1_before/main.py` | 구조 개선 전 기본 프로그램 (파일 1개) |
| `v2_refactored/` | 역할 분리 + Strategy 패턴 적용 (`main.py` 입출력, `service.py` 처리, `policies.py` 품목 규칙, `storage.py` 저장) |
| `v3_changed/` | v2에 작은 기능 변경 1개 추가 (보조배터리: 대여 1일, 연체료 상한 10,000원). v2와 다른 파일은 `policies.py`뿐 |
| `sample_data/seed_base.json` | 기본 재고 (노트북 2, 웨어러블센서 1) |
| `sample_data/seed_with_powerbank.json` | 기본 재고 + 보조배터리 2 |
| `sample_data/seed_broken.json` | JSON 형식이 깨진 파일 (오류 처리 검사용) |
| `sample_data/seed_missing_keys.json` | `loans`·`log` 항목이 없는 파일 (오류 처리 검사용) |
| `web/app.py` | **선택 확장(가산점): 웹 화면.** v3의 `LoanService`를 그대로 호출하는 입출력 층 (표준 라이브러리만 사용) |
| `tests/test_web.py`, `tests/web_results.md` | 웹 화면 검사 코드(서버를 띄워 HTTP 요청으로 확인)와 결과 표 |
| `docs/screenshots/` | 웹 화면 실행 캡처 (`web_rent.png` 대여 성공, `web_error.png` 오류 메시지) |
| `tests/compare_versions.py` | 검사 코드 (v1·v2·v3을 같은 입력으로 실행해 예상값과 비교) |
| `tests/results.md` | 검사 코드가 만든 예상·실제 결과 표 |

## 실행 방법
데이터 파일은 먼저 복사해서 사용합니다 (프로그램이 이 파일을 직접 수정합니다).
```
cp sample_data/seed_with_powerbank.json data.json      # Windows: copy 로 복사
python v3_changed/main.py data.json rent   2026271510 노트북 2026-11-23
python v3_changed/main.py data.json return 2026271510 노트북 2026-12-02
python v3_changed/main.py data.json status
```
- 명령: `rent <학번> <품목> <날짜>`, `return <학번> <품목> <날짜>`, `status`
- 학번은 숫자 10자리, 날짜는 `YYYY-MM-DD`
- 입력 오류(학번·날짜·품목·재고·대여 기록·명령 형식)나 데이터 파일 오류(없음, JSON 형식, 구조·자료형·날짜 형식)처럼 **저장 전에 검출되는 오류**는 `오류: ...` 를 출력하고 종료 코드 1로 끝나며, 데이터 파일은 바뀌지 않습니다.
- 저장 중 쓰기 실패(A17)는 임시 파일(`<데이터파일>.tmp`)에 먼저 쓰고 성공해야 원본을 교체하므로, `오류: 데이터 파일을 저장할 수 없습니다: ...` 를 출력하고 원본은 그대로 남습니다.
- 데이터 파일을 읽을 때의 권한 오류 같은 그 밖의 운영체제 수준 입출력 오류는 `오류: ...` 로 처리하지 않습니다(이번 과제 범위 밖).
- `v1_before/main.py`, `v2_refactored/main.py` 도 같은 방식으로 실행합니다.

## 검사 방법
프로젝트 폴더에서 한 번에 실행합니다.
```
python tests/compare_versions.py
```
검사 방식:
- 같은 명령을 v1·v2·v3에 실행해 (종료 코드, 출력)을 손으로 계산한 예상값과 비교합니다.
- 성공한 대여·반납 뒤에는 저장 파일의 `stock·loans·log`가 예상값과 정확히 같은지 비교합니다.
- 오류나 `status` 뒤에는 명령 직전·직후의 저장 파일이 완전히 같은지 비교합니다.
- 데이터 파일이 깨졌거나 구조·자료형·날짜 형식이 틀리면(A11~A16) 오류 메시지로 끝나고 파일이 바뀌지 않는지, 저장 중 쓰기에 실패해도(A17) 원본이 남는지 확인합니다.
- 각 상황이 끝난 뒤 버전 사이의 최종 저장 파일도 비교합니다(v1=v2, 보조배터리 변경 검사는 v2≠v3).

마지막 줄에 `126/126 일치, 불일치 0` 이 나오면 통과입니다. 결과 표는 `tests/results.md` 에 저장됩니다.

## 웹 화면 (선택 확장)
기본 과제는 터미널 프로그램이며, 아래 웹 화면은 가산점용 선택 확장입니다. `v3_changed`의 코드는 고치지 않고 `web/app.py`만 더했습니다.
```
cp sample_data/seed_with_powerbank.json data.json      # Windows: copy 로 복사 (없으면 web/app.py가 자동으로 만들어 줍니다)
python web/app.py data.json                           # 브라우저에서 http://127.0.0.1:8000 접속, 종료는 Ctrl+C
python web/app.py data.json --port 8080               # 포트를 바꾸고 싶을 때
```
- 화면: 대여·반납 입력 폼, 품목별 대여 기간과 남은 재고, 대여 중 목록, 결과·오류 메시지
- 터미널 명령과 같은 규칙과 메시지가 적용되며 같은 `data.json`을 씁니다(같은 파일을 두 곳에서 동시에 쓰지는 마세요).
- 내 컴퓨터(127.0.0.1)에서만 접속되며 인터넷에 공개되지 않습니다.
- 웹 검사: 프로젝트 폴더에서 `python tests/test_web.py` → `11/11 일치, 불일치 0`이 나오면 통과 (표: `tests/web_results.md`)
