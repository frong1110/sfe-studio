# ANALYSIS — 원본 BCSFE 분석 결과 (Phase 0)

> 기준 문서: **원본 코드 사실관계**(구조, 결합도, 위험)의 단일 기준. 설계는 `ARCHITECTURE.md`, 기능 목록은 `FEATURE_MATRIX.md`, 계획은 `ROADMAP.md`.
> 분석 대상: BCSFE-Python **3.6.1** (`src/bcsfe/__init__.py`), 커밋 `dedcc8c`. 아래 내용은 실제 소스를 읽고 일부는 실행해 확인한 것이며, 확인하지 못한 것은 "미확인"으로 표시했다.

## 1. 개요

| 항목 | 값 |
|---|---|
| 원본 | BCSFE-Python (작성자 fieryhenry), Codeberg 호스팅 |
| 라이선스 | **GPL-3.0-or-later** (`pyproject.toml`, `LICENSE`) → §7 참고 |
| 규모 | `src/bcsfe` Python 약 30,000줄. `core/io/save.py` 단독 3,609줄 |
| 요구 Python | `>=3.9` (`pyproject.toml`) |
| 런타임 의존성 | `pyjwt`, `requests`, `pyyaml`, `argparse` (표준 라이브러리에 있는 argparse 중복 선언) |
| 외부 도구 | `git`(game data 대체 경로), `adb`, `tkinter`(CLI 파일 대화상자), `dbus-send`/`xdg-open`(Linux) |
| 테스트 | `tests/test_parse.py` 1개. `run()` 함수일 뿐 pytest가 수집하지 않으며, 입력 `tests/saves/*`는 `.gitignore`되어 저장소에 **없음** |

## 2. 디렉터리/모듈 구조

```
src/bcsfe/
  __init__.py        버전, run(), copy_to_data_dir()
  __main__.py        argparse + 마이그레이션 + CLI 실행. ⚠ import 시 main()이 모듈 최하단에서 실행됨
  cli/               터미널 UI (color, dialog_creator, feature_handler, save_management, edits/*)
  core/
    __init__.py      core_data 싱글턴, localize(), 대화형 manage_game_data 등. ⚠ cli를 import
    io/              Path, Data(바이너리), SaveFile(save.py), Config, Yaml/Json, ADB/Root/Waydroid, git
    server/          RequestHandler, ServerHandler(계정/세이브 업로드), GameDataGetter, Updater
    game/            catbase/(고양이·아이템·미션 등), map/(스테이지), gamoto/, battle/
    locale_handler.py, theme_handler.py, country_code.py, game_version.py, crypto.py, max_value_helper.py
  files/             locales/{en,vi,tw}, themes/{default,discord}  (패키지 데이터)
```

### 진입점·실행 흐름
`bcsfe` 스크립트 → `bcsfe.run()` → `__main__.main()`: 인자 파싱 → `migrate()`(패키지 `files/`를 데이터 폴더로 복사) → `core.core_data.init_data()`(Config/Logger/LocalManager/ThemeHandler/MaxValueHelper 생성) → `cli.main.Main().main()` → 세이브 선택 → `FeatureHandler.select_features_run()` 루프.

## 3. 세이브 읽기/쓰기/직렬화

- **형식**: 게임 원본 SAVE_DATA 바이너리. `SaveFile(dt, cc, load, gv)` 생성 시 `detect_cc()`가 지역별 salt로 해시를 검증하며 지역(en/jp/kr/tw)을 판별한다 (`save.py:74`). 실패 시 `CantDetectSaveCCError`.
- **역직렬화** `SaveFile.load()` (`save.py:164`~1270, 약 1,100줄 단일 메서드)와 **직렬화** `save()` (`save.py:1272`~2247)가 필드 순서대로 읽고 쓴다. **버전 호환성은 이 안에서 `if self.game_version >= N` 분기로 처리**된다 (모듈화되어 있지 않음).
- **저장**: `to_data()` → `save_wrapper`(실패 시 `FailedToSaveError`) → 해시 재계산. `to_file()` (`save.py:2265`)는 파일 쓰기 예외를 **`print(e)`로 삼킨다** → GUI에서 그대로 쓰면 저장 실패를 놓칠 수 있다(§6 R3).
- **JSON 변환**: `to_dict()` / `from_dict()` (백업·내보내기·테스트용). 
- **로드 오류 무시 옵션**: `ConfigKey.IGNORE_PARSE_ERROR`가 켜지면 `load_wrapper`가 파싱 예외를 삼키고 부분 로드된 세이브를 반환한다 → 저장 시 데이터 손상 위험. GUI는 이 옵션을 노출하지 않거나 강한 경고와 함께 노출해야 한다.
- **백업**: `SaveFile.get_default_path()`/`check_backups()` (`save.py:3505`~3549). 날짜별 디렉터리에 저장, `MAX_BACKUPS`(기본 50) 초과분 삭제, 백그라운드 `core.Thread`로 정리.

## 4. 게임 데이터·이름·지역·번역

- **게임 데이터**: 저장소에 포함되지 **않음**. `GameDataGetter`가 `config.GAME_DATA_REPO`의 `metadata.json`을 받아 `{cc}-{버전}.tar.xz`를 내려받아 `…/game_data/{cc}/{ver}/`에 푼다. 기본 URL은 `git.battlecatsmodding.org`이며 실패 시 `gitlab.com/fieryhenry/bcdata/...`를 대체 제안한다(**대화형 yes/no 포함**, `game_data_getter.py:~95`). 
- **실측 (이 세션에서 직접 내려받아 확인)**: GitLab 미러(`https://gitlab.com/api/v4/projects/77946255/packages/generic/bc-data/0/`)에 `en/jp/tw/kr` 버전별 아카이브가 있다. `kr-16.0.0.tar.xz`는 약 1 MB이고 `DataLocal`(csv/tsv/json 9,000여 개)과 `resLocal`(1,100여 개)만 들어 있으며 **이미지 파일은 없다**. `resLocal`에는 `Unit_Explanation*_ko.csv`, `StageName_L_ko.csv` 등 **한국어 이름 데이터**가 있다.
- **함의**:
  1. 캐릭터 이름·스테이지 이름·아이템 이름은 위 게임 데이터에서 얻을 수 있다. 이미지는 원본 프로젝트에 **없다** → 요구사항 7.3의 "캐릭터 이미지"는 별도 출처가 필요하며 §7(IP)과 `ROADMAP`의 사용자 결정 항목이다.
  2. 이름 언어는 save의 지역(cc)에 묶여 있다. `FORCE_LANG_GAME_DATA` 설정이 있으나 기존 `LocalManager`의 locale 코드(en/vi/tw)와 게임 데이터 언어(en/jp/kr/tw + de/it/es/fr/th)는 별개 체계다. EN/JP 세이브에서 한국어 이름을 보려면 KR 팩의 이름을 ID로 매칭하는 별도 로직이 필요하며 **정확성 미확인(Phase 1 스파이크 대상)**.
- **UI 번역**: `files/locales/{en,vi,tw}/{core,edits}/*.properties`. 키=값 형식, `<@t>…</>` 색상 마크업, `{var}` 치환, `{{key}}` 다른 키 참조, `>` 접두 다중행. **한국어(ko) 번역은 없다.** 번역 키는 CLI 문장(프롬프트/색상 포함) 중심이라 GUI 문구로 재사용하기에는 부적합한 항목이 많다. 용어(재화 이름 등) 참조용으로만 활용한다.
- **지역**: `CountryCodeType` = EN/JP/KR/TW. KR 세이브 지원이 이미 있다.

## 5. CLI ↔ Core 결합도 (핵심 발견)

1. **import 순환/역의존**: `bcsfe/__init__.py`가 `cli`를 import하고, `core/__init__.py`가 `from bcsfe.cli.main import Main`, `from bcsfe.cli import color, dialog_creator`를 import한다. `core/` 파일 **43개**가 `cli`를 import한다(`grep` 확인). → core만 따로 가져다 쓸 수 없고, cli 패키지는 항상 함께 로드된다. 단 cli 로딩 자체는 부작용이 없고 헤드리스에서 정상 동작한다(§8 실험).
2. **대화형 코드가 core 안에 있음**: `edit_*` 정적 메서드가 `core/game/**`에 다수 존재한다 (예: `story.py` 52곳, `config.py` 56곳, `ototo.py` 22곳 등에서 print/input/dialog 사용). 즉 "데이터 모델"과 "터미널 편집 흐름"이 한 클래스에 섞여 있다. 편집 로직의 일부(검증·최대값·managed item 기록)가 이 대화형 함수 안에 있어서, 그대로 호출할 수도(stdin 대기), 무시할 수도(규칙 누락) 없다.
3. **전역 싱글턴** `core.core_data`: Config, Logger, LocalManager, MaxValueHelper와 게임 데이터 파생 캐시(`get_gatya_item_names`, `get_chara_drop`, `get_localizable` 등 ~15종)를 보관한다. 이 캐시들은 **첫 호출의 save 기준으로 영구 저장**된다(`if self.x is None: self.x = X(save)`). CLI는 기능 실행 후 `game_data_getter = None`만 초기화한다. → GUI에서 다른 지역/버전 세이브를 연달아 열면 **이전 세이브 기준 이름/데이터가 남는 버그**가 생길 수 있다.
4. **전역 상태**: `core.config_path`, `data_dir_path` 등 모듈 전역 설정 함수(`set_data_dir_path` 등)로 경로를 재지정할 수 있다 — GUI는 시작 시 한 번 호출하면 된다 (이 세션에서 실제 동작 확인).
5. **스레딩**: `core.Thread`(백업 정리, 임시 저장), `thread_run_many`. 락 없음. 같은 `core_data`를 여러 스레드에서 만지는 것은 안전하지 않다.
6. **재사용에 좋은 점**: `SaveFile`의 필드(재화, 고양이 등)는 평범한 속성이고 `Cat.unlock/set_form/upgrade...` 같은 **모델 메서드가 대화형 코드 없이** 존재한다(`cat.py:537`~). `CatEditor`에도 `unlock_cats`, `true_form_cats`, `upgrade_cats` 등이 있으나 프롬프트와 섞여 있다(`cat_editor.py:350`~).

## 6. 모듈 분류

| 분류 | 모듈 | 처리 |
|---|---|---|
| **그대로 재사용** | `core/io/save.py` (load/save/to_dict/from_dict/해시), `core/io/data.py`, `crypto.py`, `game_version.py`, `country_code.py`(`select()` 제외), `core/game/**`의 데이터 클래스와 모델 메서드, `max_value_helper.py`, `server/game_data_getter.py`의 다운로드 로직 | 수정 금지. 서비스 계층이 호출 |
| **래핑 필요(서비스에서 편집 규칙 재구현)** | `cli/edits/*`, `core/game/**/edit_*` 계열 (대화형), `cli/save_management.py`, `cli/recent_saves.py` | 로직을 읽고 동일 규칙을 서비스에 구현. `FEATURE_MATRIX`에 위치 기록 |
| **격리(GUI에서 호출하지 않음/가드)** | `cli/color.py`, `cli/dialog_creator.py` 입력 함수, `__main__.py`, `file_dialog.py`(tkinter) | 대화형 호출 시 예외로 막고 출력은 로거로 우회(스튜디오 부트스트랩에서 패치, upstream 파일 무수정) |
| **대체 필요** | `core/io/config.py`의 `edit_*`·locale/theme 편집, `Updater`(PyPI 기반), `theme_handler.py`(터미널 색상), `Path.open`(Linux dbus) | GUI 설정/디자인 시스템/GitHub Releases로 대체 |
| **Windows 비대상** | `waydroid.py`, `root_handler.py`, `adb_handler.py`의 root 경로 | 후속 검토 또는 제외(사유 문서화) |

## 7. 라이선스·IP

- **GPL-3.0-or-later**: BCSFE를 포함해 배포하는 Studio는 **GPL-3.0-or-later 파생물**이다. 필수: 라이선스 전문 유지, 원 저작권·변경 고지(`docs/UPSTREAM.md`에 수정 내역 기록), 수정한 파일에 변경 표시, EXE 배포 시 **대응 소스 제공**(GitHub 저장소 + 릴리스에 소스 링크/ZIP), About 화면에 원 프로젝트와 라이선스 명시.
- **PySide6**: LGPL-3.0/상용 이중 라이선스. GPL-3.0 프로젝트와 호환되며 폴더형(onedir) 배포가 동적 링크 요건을 충족하기 쉽다. PyInstaller onefile도 가능하지만 LGPL 라이브러리 교체 가능성 안내가 필요하다 → 초기 배포는 onedir 권장.
- **게임 자산**: 게임 데이터(CSV 등)와 이미지는 PONOS 저작물에서 파생된 것으로 **저장소에 포함해 재배포하지 않는다**. 원본은 사용자가 런타임에 내려받는 방식을 따른다. 캐릭터 이미지는 원본 프로젝트가 제공하지 않으므로 포함/다운로드 방안은 **사용자 결정 사항**이다(ROADMAP 결정 항목 D2).
- **외부 서버 통신**(`ServerHandler`, `save_upload`/`unban_account`/`upload_items`): 게임 공식 서버에 클라이언트를 가장해 요청한다. 계정 제재·약관 위반 가능성이 있고, `inquiry_code`/`password`/`refresh token`을 다룬다. 기본값은 **보류**, 도입하더라도 명시적 옵트인·경고·로그 마스킹이 필요하다.

## 8. 실행으로 확인한 사실

- Python 3.13 환경에서 `pip install -e .` 성공, `bcsfe`가 헤드리스 import 가능.
- `core.set_data_dir_path(...)` + `core.core_data.init_data()` 후 `SaveFile(cc=CountryCode("en"), gv=GameVersion(150000))`로 **합성(빈) 세이브 생성 → `to_data()` → 재로드 → 바이트 동일** 확인(8,323 B). 실제 사용자 세이브 없이 라운드트립 테스트를 만들 수 있다.
- **미확인**: 실제 세이브 파일의 파싱/라운드트립(샘플 없음, 사용자 계정 세이브는 테스트에 쓰지 않는 원칙). 게임 버전별 필드 분기의 정확성은 합성 세이브 범위에서만 검증 가능하다.
- Windows에서의 동작(경로, PyInstaller 번들, 한글 사용자 이름)은 이 세션이 Linux라서 **아직 검증하지 못했다** → CI(Windows runner)에서 검증한다.
- PySide6 최신 휠이 `cp310-abi3`이므로 Python **3.10 이상** 필요(원본의 3.9 하한과 다름).

## 9. 위험 요소와 대응

| ID | 위험 | 대응 |
|---|---|---|
| R1 | core가 cli를 import, 대화형 코드 혼재 | 서비스 계층이 모델만 호출. 부트스트랩에서 `dialog_creator` 입력/`color` 출력을 가드·로거 우회. upstream 무수정 |
| R2 | 전역 캐시(`core_data`) 오염 | `SessionContext.load()`마다 `core_data`의 캐시 필드를 일괄 초기화하는 함수 + 지역 변경 테스트 |
| R3 | `to_file`이 오류를 삼킴 → 저장 실패 무음 | 서비스가 `to_data()`로 바이트를 얻어 임시 파일 기록 → 재파싱 검증 → 원자적 교체(`os.replace`). 원본 보존 |
| R4 | `IGNORE_PARSE_ERROR`로 부분 로드 후 저장 시 손상 | GUI에서 항상 off(엄격 모드). 실패 시 로드 거부, 읽기 전용 열기도 제공 |
| R5 | 편집 시 managed item(서버용 변경 기록) 누락 | catfood/rare ticket 등 원본이 기록하던 항목을 서비스에서 동일하게 기록(FEATURE_MATRIX 남은 문제 열) |
| R6 | 게임 데이터 다운로드(1MB~, 서버 다운/차단/약관) | QThread 워커, 취소/재시도, 오프라인 폴백(ID만 표시), 미러(GitLab) 폴백은 대화형 없이 설정으로 |
| R7 | PyInstaller 번들: `importlib.resources`로 `files/` 복사, `__main__`의 import-time 실행 | 스튜디오 진입점은 `bcsfe.__main__`을 import하지 않음. spec에 `files/` 데이터 포함. 번들 후 스모크 테스트 |
| R8 | 대용량 캐릭터 목록 성능(수천 항목) | `QAbstractTableModel`/`QListView` 가상화, 이미지 지연 로딩·LRU 캐시 |
| R9 | 실제 세이브 검증 불가 | 합성 세이브 + 변형 퍼징(바이트 변경 시 로드 실패 처리), 사용자 제공 세이브는 로컬 수동 검증 체크리스트로 문서화 |
| R10 | 기능 범위 큼(FEATURE_MATRIX 77개 행) | FEATURE_MATRIX 기반 단계 이식, 공통 "필드 편집" 위젯 팩토리로 코드 중복 최소화 |
