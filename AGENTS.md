# AGENTS.md — AI 개발 에이전트 작업 규칙

세션이 바뀌어도 이 저장소의 문서만으로 작업을 이어갈 수 있어야 한다. 작업 시작 시 아래 순서로 읽는다.

1. 이 파일 → 2. `docs/ROADMAP.md`(현재 단계·결정 대기 항목) → 3. `docs/FEATURE_MATRIX.md`(작업 대상 기능) → 4. 필요 시 `docs/ARCHITECTURE.md`, `docs/ANALYSIS.md`, `docs/UPSTREAM.md`

## 문서별 기준(중복 금지)
| 정보 | 기준 문서 |
|---|---|
| 원본 코드 사실, 위험 | `docs/ANALYSIS.md` |
| 구조·설계·규약 | `docs/ARCHITECTURE.md` |
| 기능별 이식 상태 | `docs/FEATURE_MATRIX.md` |
| 계획·진행·사용자 결정 | `docs/ROADMAP.md` |
| upstream 관계·수정 기록·병합 절차 | `docs/UPSTREAM.md` |
| 사용자용 설명 | `README.md` / 변경 이력 `CHANGELOG.md` |

## 규칙
- **upstream 무수정**: `src/bcsfe/`는 고치지 않는다. 불가피하면 이유와 함께 `docs/UPSTREAM.md` 수정 기록에 남기고 사용자에게 알린다.
- **추측 금지**: 원본의 내부 구조·API는 반드시 소스를 읽고 확인한 뒤 사용한다. 확인하지 못한 것은 문서에 "미확인"으로 적는다.
- **계층 준수**: GUI → Service → Core. GUI에서 바이너리/`SaveFile` 필드를 직접 수정하지 않는다. core의 대화형 `edit_*`/`dialog_creator`/`color_input*`는 호출하지 않는다(규칙만 읽고 서비스에 재구현).
- **저장 안전**: `SaveFile.to_file()` 사용 금지(예외를 삼킴). 저장은 `SaveService`의 원자적 절차만 사용.
- **데이터 보호**: 실제 사용자 계정·세이브를 테스트/커밋/로그에 쓰지 않는다. 테스트는 합성 세이브(`SaveFile(cc=…, gv=…)`)만 사용. `inquiry_code`, 비밀번호, 토큰은 로그에 남기지 않는다.
- **외부 서버 기능**(`ServerHandler` 등)은 사용자 승인(ROADMAP D1) 전까지 구현하지 않는다.
- **게임 자산**(CSV·이미지 등)은 저장소에 커밋하지 않는다. 런타임 다운로드 캐시는 `.gitignore`.
- **문자열**: UI 문구는 `i18n/locales/*.properties`에만 둔다. 하드코딩 금지, 누락 키는 폴백.
- **작게, 실행 가능하게**: 한 번에 적은 모듈만 변경하고 매 단계 앱/테스트가 동작하는 상태를 유지한다. 대규모 리팩터링 금지.
- **테스트**: 기능 구현 시 테스트를 함께 작성·실행한다. **실행하지 않은 테스트를 성공으로 보고하지 않는다.** 실행 불가 환경(예: Windows 전용)은 "미실행"으로 명시.
- **정직한 보고**: 임시/가짜 구현을 완성으로 표기하지 않는다. FEATURE_MATRIX 상태는 실제 상태만 반영한다.
- **기능 삭제/변경**은 이유를 FEATURE_MATRIX 또는 UPSTREAM에 기록한다.
- 중요한 설계 변경은 구현 전에 사용자에게 설명한다. 일반 구현은 확인 없이 자율 진행한다.
- 작업 종료 시: 관련 문서 갱신(상태/진행/CHANGELOG) → 커밋. 불필요하게 긴 진행 보고는 하지 않는다.

## 브랜치·커밋
- 지정된 개발 브랜치에서만 작업·푸시한다. 사용자가 요청하지 않으면 PR을 만들지 않는다.
- 커밋은 논리 단위로, 메시지는 변경 이유 중심.

## 라이선스
- 이 프로젝트는 GPL-3.0-or-later 파생물이다. 새 파일에는 SPDX 헤더(`# SPDX-License-Identifier: GPL-3.0-or-later`)를 넣고, 의존성 추가 시 라이선스 호환성을 확인한다.
