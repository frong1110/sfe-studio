# UPSTREAM — 원본 BCSFE 추적 및 업데이트 반영

> 기준 문서: upstream 관계, **수정 기록**, 병합 절차의 단일 기준.

## 기준선
| 항목 | 값 |
|---|---|
| 원본 | BCSFE-Python — https://codeberg.org/fieryhenry/BCSFE-Python |
| 라이선스 | GPL-3.0-or-later (`LICENSE`) |
| 가져온 버전 | `3.6.1` (`src/bcsfe/__init__.py`) |
| 가져온 커밋 | `dedcc8c` ("update version") |
| 이 저장소에서의 위치 | `src/bcsfe/` (원본 구조 유지) |

## 원칙
1. `src/bcsfe/` 안의 파일은 **수정하지 않는다**. 필요한 동작은 `bcsfe_studio`에서 런타임 가드/서비스로 해결한다.
2. 불가피한 수정은 아래 "수정 기록"에 즉시 기록하고, 가능하면 upstream에 제안할 수 있는 작은 패치로 유지한다.
3. 원본 문서(`README.md`, `CHANGELOG.md`)는 `docs/upstream/`로 이동했다(새 README/CHANGELOG를 위해). 이 이동은 git rename으로 추적된다.
4. 원 저작권·라이선스 고지를 유지하고, 앱 About 화면과 릴리스에 원 프로젝트를 명시한다.

## 수정 기록 (upstream 소유 파일)
| 날짜 | 파일 | 변경 | 이유 | upstream 제안 가능 |
|---|---|---|---|---|
| 2026-12-19 | `pyproject.toml` | 패키지명 `bcsfe-studio`, Python ≥3.10, PySide6 의존성, `[project.scripts]`에 `sfe-studio`, 패키지 데이터/ruff/pytest 설정 | Studio 패키징. **upstream 병합 시 이 파일은 항상 수동 병합**(upstream 의존성 변경만 반영) | 아니오 |
| 2026-12-19 | `.gitignore` | `/dist/`, `/build/`, `/image_cache/` 추가 | 빌드/자산 캐시 제외 | 아니오 |

`src/bcsfe/` 내부 파일은 수정하지 않았다.

## 업데이트 반영 절차
1. 원격 추가(최초 1회): `git remote add upstream https://codeberg.org/fieryhenry/BCSFE-Python.git`
2. `git fetch upstream` 후 변경 확인: `git log dedcc8c..upstream/main -- src/ pyproject.toml`
3. 별도 브랜치(`upstream-sync/<버전>`)에서 병합. 레이아웃이 같으므로 `src/bcsfe/` 충돌은 수정 기록이 비어 있는 한 발생하지 않는다.
4. **계약 테스트 실행**(`pytest tests/contract`): 대화형 가드 대상 심볼, `SaveFile` 라운드트립, 서비스가 사용하는 속성/메서드 존재, `ConfigKey` 목록.
5. 변경 점검 체크리스트:
   - `CHANGELOG`(docs/upstream)에서 **새 기능** → `FEATURE_MATRIX`에 행 추가(상태: 미착수)
   - `core/io/save.py` 변경 → 새 필드·버전 분기 → 합성 세이브 테스트 갱신, 지원 버전 상한 갱신
   - `ConfigKey` 추가/삭제 → 설정 화면·기본값
   - `locales/en` 신규 키 → 용어 참조 영향 확인
   - 서버/게임 데이터 URL 변경 → `GameDataService` 기본값
6. 이 문서의 "가져온 버전/커밋"과 수정 기록을 갱신하고 `CHANGELOG.md`에 반영 내역 기록.

## 지원 버전 정책
- 원본이 파싱하는 세이브 버전 범위를 그대로 따른다. 원본보다 **새로운** 세이브 버전은 열기 전 경고(읽기 시도는 허용, 저장은 확인 필요)한다. 정확한 상한은 Phase 2에서 `GameVersion`/로드 분기를 확인해 코드와 문서에 기록한다(**현재 미확인**).

### 런타임 패치(파일 수정 아님)
- `core.ServerHandler.log_error`는 서버 기능 실행 중에만 토큰·본문을 가린 버전으로 교체하고 끝나면 복원한다(`service/server.py::masked_server_logging`). `src/bcsfe/`는 수정하지 않았다.
- `SaveFile.to_dict()`는 `self.date/date_2/date_3/date_4.timestamp()`를 호출하며 Windows에서 epoch 이전/당일 날짜면 `OSError [Errno 22]`를 낸다(실제 Windows CI에서 확인). 파일 수정 없이 `service/save_service.py::save_to_dict`가 해당 날짜 필드를 일시적으로 OS 무관 구현으로 바꿔 호출한다. upstream에 제안할 만한 문제(날짜를 `calendar.timegm`/UTC로 변환).

