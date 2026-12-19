# ROADMAP — 개발 단계 및 진행 상황

> 기준 문서: **계획과 진행 상태**의 단일 기준. 기능별 상태는 `FEATURE_MATRIX.md`가 기준이므로 여기서는 반복하지 않는다.
> 갱신일: 2026-12-19 · 현재: **Phase 2 구현 완료(Linux 검증), Windows CI 결과 대기**

## 사용자 결정이 필요한 항목

| ID | 결정 | 권장 | 영향 |
|---|---|---|---|
| D1 | ✅ **결정(2026-12-19): 이식한다.** 서버 연동 기능(`save_upload`, `unban_account`, `upload_items`, 계정 정보 편집) | Phase 4에서 구현. 기본 비활성 + 첫 사용 시 위험 고지·명시적 동의, 토큰/문의코드 로그 마스킹, 자동 테스트는 모의 서버만 사용(실서버·실계정 금지) | 계정 제재·데이터 손상 가능성을 UI에 명시 |
| D2 | ✅ **부분 결정(2026-12-19): 위키(Fandom) 이미지 사용 허용.** `tools/fetch_wiki_icons.py`로 `NNN_F.png`(NNN=고양이 ID, F=폼 1~4)를 로컬 캐시에만 내려받음(커밋 금지, `/image_cache/` ignore). 앱 내 런타임 다운로드/출처 표기/재배포 조건은 Phase 3에서 확정. 이전 검토: 캐릭터 이미지 출처 (웹검색 결과: 재배포 가능한 공개 아이콘 저장소는 **찾지 못함**. 위키 이미지는 게임사 저작물이며 스크래핑은 약관 문제) | 이름/ID 중심 UI를 기본으로 하고, 이미지는 (a) 사용자가 본인 게임 파일에서 추출한 폴더를 지정하면 표시, (b) 출처·허용 조건 확인 후 런타임 다운로드 — Phase 3 스파이크에서 가능성 확인 | 요구 7.3의 이미지 항목, IP 위험 |
| D3 | 기존 `README.md`/`CHANGELOG.md`를 `docs/upstream/`로 이동한 것(이미 반영) | 승인 요청 | 새 README/CHANGELOG 작성을 위해 `git mv`. upstream 병합 시 rename으로 추적됨 |
| D4 | ✅ **결정(2026-12-19): `%APPDATA%\sfeStudio`** (원본 `Documents\bcsfe`와 별개) | "기존 데이터 가져오기" 옵션 제공 | 사용자 혼란 최소화 |
| D5 | 게임 데이터 호스트: 기본 `git.battlecatsmodding.org`, 대체 GitLab 미러 | 기본값을 GitLab 미러(이 세션에서 접근 확인)로 두고 원본도 선택 가능 | 가용성 |
| D6 | Python 버전 | 3.12 | Windows CI 후 확정 |

## Phase 0 — 원본 분석 ✅
- [x] 소스 분석(구조·진입점·직렬화·결합도·번역·서버·라이선스) → `ANALYSIS.md`
- [x] 기능 목록·이식 계획 → `FEATURE_MATRIX.md` (77행)
- [x] 아키텍처 설계 → `ARCHITECTURE.md`
- [x] 문서 체계 → `AGENTS.md`, `UPSTREAM.md`, `README.md`, `CHANGELOG.md`
- [x] 사용자 승인 및 main 머지(PR #1), D1·D4 결정 반영

## Phase 1 — 기반 구축 (구현 완료 · Windows 미검증)
- [x] `pyproject.toml` 정비(Python ≥3.10, PySide6, dev 의존성, ruff/pytest 설정)
- [x] `bcsfe_studio` 골격: `paths`(%APPDATA%\\sfeStudio), `settings`, `i18n`(ko/en, 폴백), `service/bootstrap`(core 초기화+대화형 가드), `session`(캐시 초기화), `redact`(로그 마스킹), `selftest`
- [x] MainWindow(상단 바·사이드바·상태바), 페이지 전환, 디자인 토큰 + 다크/라이트 QSS, SVG 아이콘, Card 위젯, 설정 화면(테마/언어)
- [x] 테스트 26개(unit·contract·gui) 통과 — Linux/Python 3.13 실행. 3.10·3.12는 CI 매트릭스에서 확인 예정
- [x] 스파이크 (a) 가드 방식: 동작 확인(입력 차단·출력 로그 우회). (c) PyInstaller onedir: **Linux에서** 빌드·`--selftest`·GUI 기동(offscreen) 성공, 214MB
- [ ] 스파이크 (b) KR 팩 한국어 이름을 EN/JP 세이브에 적용 → Phase 3 시작 시
- [ ] Windows: CI(`.github/workflows/ci.yml`) 첫 실행 결과 확인 (EXE 빌드·selftest·한글 경로)
- 미구현(의도): 상단 버튼은 비활성, 대시보드는 빈 상태, 나머지 페이지는 "Phase N에서 구현" 안내 — 실제 데이터를 흉내내지 않음
- 알려진 미완: 앱 아이콘(Phase 6), 언어 변경은 재시작 필요, DPI/한글 폰트는 Windows에서 확인 필요

## Phase 2 — MVP (구현 완료 · Windows 미검증)
- [x] 열기: 원본 바이트를 **파싱 전에** 자동 백업 → 엄격 파싱(`IGNORE_PARSE_ERROR` 강제 off) → 실패 시 현재 상태 유지·친화적 오류. 워커 스레드 실행
- [x] 저장: 직렬화 → 재파싱 검증(`to_dict` 동일) → 기존 파일 `pre-save` 백업 → 원자적 교체. 어느 단계 실패해도 원본 보존(백업 실패 시에도 중단). 다른 이름으로 저장, 한글 경로
- [x] 백업 서비스: 종류(열 때/저장 전/수동/복구 전), 내용 해시 검증·중복 방지, 개수 제한(설정), 복구(현재 파일 선백업)
- [x] 변경 추적: Command 기반 undo/redo(상단 버튼·Ctrl+Z/Y), 필드별 원래 값 비교·개별/전체 되돌리기, 일괄 변경은 1단계 undo, 순변경 없으면 '수정됨' 해제
- [x] 재화 관리: 10개 재화(원본 소스 규칙: 최대값, i16/i32, 플래티넘 조각 동적 최대값, managed item 기록·undo 시 복원), 위험 항목 첫 편집 시 경고 확인
- [x] 대시보드(지역/버전·파일·주요 재화·보유 캐릭터 수·수정 내역·최근 백업), 세이브 관리(백업 목록·수동 백업·복구·삭제·폴더 열기·보관 개수)
- [x] 종료 시 미저장 경고(저장/버리기/취소), 창 제목 `*`, 지역/버전·수정됨 배지
- [x] 테스트 75개 통과(Linux, 합성 세이브). PyInstaller onedir 빌드(Linux)·`--selftest`(열기→편집→저장→재열기, 한글 경로) 통과
- [ ] Windows CI/실행 확인, 실제 세이브 검증(로컬 수동 체크리스트 필요)
- **미포함(의도적, 다음 단계로 이월)**: `treasure_chests`·`event_tickets`·`rare_ticket_trade`(게임 데이터/서버 필요 → Phase 3·4), JSON 내보내기/가져오기·지역/버전 변환(Phase 4), 서버 업로드 확인(`upload_items_checker`, Phase 4 서버 연동)
- 알려진 한계: 저장 후에는 undo 기록이 초기화됨. '개별 되돌리기'로 원래 값을 복원해도 이미 기록된 managed item 항목은 그대로 남음(원본 CLI도 변경마다 기록). `REMOVE_BAN_MESSAGE_ON_LOAD`는 사용자 요청(2026-12-19)으로 적용: 열 때 자동 제거(설정으로 해제 가능), 수정 내역·undo에 기록. `CLEAR_TUTORIAL_ON_LOAD`는 사용자 모르게 세이브를 바꾸므로 아직 미적용(Phase 4에 명시적 기능으로)

## Phase 3 — 캐릭터 관리 (구현 완료 · Windows 미검증)
- [x] 게임 데이터 로드(`load_core_catalog`): 이름·희귀도·총 형태수·레벨 한계·본능·드롭을 upstream 클래스로 읽고 부분 실패는 개별 폴백(오프라인이면 ID 전용 + 레벨/본능 편집 비활성). 기본 저장소 접속 불가 시 대화형 질문 없이 GitLab 미러로 자동 전환(설정에 저장됨). 워커 스레드에서 실행, 페이지 첫 진입 시 세이브당 1회
- [x] `CatTableModel` + `CatFilterProxy`(이름/ID 검색, 희귀도·보유 필터, 원시값 정렬), 다중 선택(Ctrl/Shift/Ctrl+A), 아이콘 지연 로딩 + LRU 600
- [x] 일괄 편집: 보유/해제, 3·4형태(강제 옵션)·형태 제거, 기본/+레벨·최대 레벨, 본능(개별/최대/초기화), 도감 — 필드 단위 `SetValue` → undo 1단계, 순변경 감지, 100마리 이상 확인창
- [x] 아이콘(D2): 앱에 미포함. 위키 런타임 다운로드(약 100MB) 또는 기존 `NNN_F.png` 폴더 가져오기 → `%APPDATA%\sfeStudio\images\cats`. ID ≥ 1000은 위키 명명 규칙에 없어 아이콘 없음(이름만 표시)
- [x] 성능(Linux, 합성 5,000행): 정렬 0.14~0.18초, 필터 8ms. 실제 데이터(KR 팩, 40마리) 로드 2.5초
- [x] 테스트 103개 통과(+네트워크 통합 테스트 1개는 `SFE_INTEGRATION=1`일 때만 실행, 이 세션에서 통과 확인)
- [ ] 스파이크 (b) KR 팩 한국어 이름을 EN/JP 세이브에 적용 — **미착수**(현재 이름 언어는 세이브 지역/언어를 따름). 게임 데이터 버전이 세이브보다 낮을 때의 경고(`does_save_version_match`)도 미구현
- [ ] Windows 실행·DPI·폰트 확인, 실제 세이브 검증, 스페셜 스킬·고양이 저장고(`special_skills`, `cat_storage`) → Phase 4

## Phase 4 — 전체 기능 이식 (진행 중)
- [x] 슬라이스 1 — 아이템 목록형: 캐타민·캐츠아이·보물 상자·고양이 열매(이름은 게임 데이터, 최대값/누적 최대값 규칙, 모두 최대/0, undo). 테스트 111개 통과(Linux, 합성 세이브), KR 실데이터 이름 로드 확인
- [ ] 남음: 배틀 아이템·스킴 아이템·미궁 메달·본능 구슬, 스테이지/보물, 가마토토/오토토/사당, 기타, 복구 도구, JSON 내보내기/가져오기, 지역/버전 변환, 서버 기능(D1)
- 스테이지/보물(트리 모델), 아이템, 가마토토/오토토/고양이 사당, 기타 데이터, 복구 도구, 세이브 변환(지역/버전)
- D1 결정에 따라 계정/서버 기능 처리
- 기능별 테스트, FEATURE_MATRIX를 "테스트 완료"까지 갱신, 미이식 사유 기록

## Phase 5 — 완성도
- 전체 한글화 점검(누락 키 0), UX 개선, 접근성(키보드 탐색), 성능, 예외 처리 보강
- 데이터 손상 방지 검증(퍼징, 중단 시뮬레이션), 대용량/저사양 점검

## Phase 6 — 배포
- GitHub Actions: lint → test → Windows build → 결과물 검증(selftest) → 아티팩트 → 태그 시 Release(테스트 실패 시 배포 중단)
- onedir vs onefile 비교(시작 시간, 오탐, 크기), 아이콘/버전 리소스, 라이선스·고지 화면, 소스 제공 링크
- 클린 Windows 환경 수동 테스트 체크리스트(한글 사용자 이름 포함), 사용자 문서

## 완료 기준 체크 (요구 16)
`FEATURE_MATRIX` 전부 "테스트 완료" 또는 "보류(사유)" · Windows 독립 실행 · 한국어 UI · 읽기/저장 검증 · 백업·복구 · 캐릭터 검색/필터 · 자동 테스트 통과 · GUI 응답성 · Actions 성공 · UPSTREAM 문서화 · 라이선스 준수 — 현재 모두 미충족(Phase 0 단계).

## 이 세션에서 실행하지 못한 검증
- Windows 환경 전반(PyInstaller, 한글 경로, DPI)
- 실제 사용자 세이브 파싱(샘플 없음)
