# ARCHITECTURE — BCSFE Studio 구조 및 설계 원칙

> 기준 문서: **설계**(계층, 디렉터리, 규약)의 단일 기준. 원본 분석 사실은 `ANALYSIS.md`, 기능 상태는 `FEATURE_MATRIX.md`.
> 상태: Phase 0 설계안 — **사용자 승인 전**. 아직 구현된 코드는 없다.

## 1. 설계 원칙

1. **upstream 무수정이 기본**: `src/bcsfe/`는 원본 그대로 둔다. 수정이 불가피하면 `docs/UPSTREAM.md`의 "수정 기록"에 파일·이유·패치 내용을 남긴다.
2. **GUI는 바이너리를 만지지 않는다**: GUI → Service → `bcsfe.core` 모델 순으로만 호출한다. 역방향·건너뛰기 금지.
3. **래퍼가 아닌 독립 앱**: 원본 CLI를 실행하지 않고 core의 모델/직렬화를 직접 사용한다.
4. **모든 쓰기는 Service를 통해** 변경 추적·검증·백업 규칙을 통과한다.
5. **UI 스레드는 블로킹 금지**: 파일/네트워크/대량 처리는 워커(QThread)로.

## 2. 계층

```
┌──────────────────────────── GUI (bcsfe_studio.gui) ───────────────────────────┐
│ MainWindow · Sidebar · Pages · Models(QAbstractItemModel) · Widgets · Theme  │
└───────────────▲──────────────────────────────────────────────────────────────┘
                │ Qt 시그널/슬롯, ViewModel 수준 DTO만 교환
┌───────────────┴──── Service / Adapter (bcsfe_studio.service) ────────────────┐
│ SessionContext · SaveService · BackupService · ChangeTracker · Validators    │
│ CurrencyService · CatService · StageService · … · GameDataService · Tasks    │
└───────────────▲──────────────────────────────────────────────────────────────┘
                │ 모델 속성/메서드 호출 (대화형 함수는 호출 금지)
┌───────────────┴──────────────── Core (bcsfe.core, upstream) ─────────────────┐
│ SaveFile · Cats/Cat · Chapters … · GameDataGetter · Config · CountryCode     │
└──────────────────────────────────────────────────────────────────────────────┘
        (bcsfe.cli 는 로드되지만 호출되지 않음 — 부트스트랩에서 가드)
```

### 2.1 Core 연결 방식
- `bcsfe_studio.service.bootstrap.init_core(data_dir)`가 시작 시 1회: `core.set_data_dir_path`, 로그 경로 지정, `core.core_data.init_data()`, 이후 **대화형 가드** 설치.
- **대화형 가드**: `bcsfe.cli.dialog_creator`의 입력 함수와 `color` 출력 함수를 대체한다. 입력은 `InteractiveCallError`를 던지고(조용한 stdin 대기 방지), 출력은 로거로 보낸다. upstream 파일을 고치지 않고 **런타임 패치**하며, 패치 대상 이름은 단위 테스트로 존재 여부를 검증해 upstream 변경을 감지한다.
- `SessionContext.load(save)`는 `core_data`의 지역/버전 종속 캐시(`gatya_item_names`, `chara_drop`, …)와 `game_data_getter`를 **전부 초기화**한다(ANALYSIS §5-3).

### 2.2 Service 계층 핵심 컴포넌트
| 컴포넌트 | 책임 |
|---|---|
| `SessionContext` | 현재 열린 세이브, 원본 경로, 지역/버전, 수정 여부. 읽기 전용 스냅샷과 작업용 복사본을 분리 |
| `SaveService` | 열기(검증·지원 버전 경고) / 저장 / 다른 이름으로 저장 / JSON 내보내기·가져오기 / 지역·버전 변환 |
| `BackupService` | 열 때 자동 백업, 저장 전 백업, 목록, 복구, 개수 제한(`MAX_BACKUPS` 준용) |
| `ChangeTracker` | 필드 단위 변경 기록(이전→이후), 개별 초기화, Undo/Redo, 일괄 변경을 하나의 트랜잭션으로 묶기 |
| `Validators` | 값 범위(`MaxValueHelper`, `MaxValue` 비트 폭), 타입, 저장 전 일관성 검사 |
| `*Service` (Currency/Cat/Stage/…) | FEATURE_MATRIX의 기능을 **DTO + 명령(Command)** 으로 노출. 원본 규칙(managed item 기록, 설정 플래그) 재현 |
| `GameDataService` | 게임 데이터 다운로드/조회/캐시, 이름 조회(고양이·아이템·스테이지), 진행률/취소 |
| `TaskRunner` | `QThread`/`QRunnable` 래퍼. 중복 실행 방지(작업 키), 진행률·취소·오류 시그널 |

### 2.3 편집 모델 (되돌리기)
- **작업 복사본**: 파일을 열면 바이트를 읽어 `SaveFile`을 만들고, **원본 바이트는 메모리에 보존**. 편집은 `SaveFile` 객체에 적용한다.
- **Command 패턴**: 각 편집은 `apply()`/`revert()`를 가진 Command. `revert()`는 적용 전 값을 보관해 되돌린다. 복합 편집(일괄)은 `Composite`.
- 대안으로 "편집 전 `to_dict()` 스냅샷 보관 후 복원"은 구현이 단순하나 세이브당 수백 KB~MB 복사가 편집마다 발생하므로 **세션 시작 시점 1개 + Command 로그** 방식으로 한다.

## 3. 저장 안전 흐름

```
열기:  파일 읽기 → (원본 바이트 보존) → 자동 백업 → SaveFile 생성(엄격 모드) → 지원 버전 확인 → 로드
저장:  Validators → SaveFile.to_data() → 바이트를 임시 파일에 기록 → 재파싱으로 검증
       → 대상이 있으면 백업 → os.replace(원자적 교체) → 성공 시 '수정 없음'으로 갱신
실패:  어느 단계든 원본 파일은 그대로. 오류는 사용자 메시지 + 로그(민감정보 마스킹)
종료:  수정 상태면 저장/버리기/취소 확인
```
- `SaveFile.to_file()`은 예외를 삼키므로 **사용하지 않는다** (ANALYSIS §3, R3).
- 로드 시 `IGNORE_PARSE_ERROR`는 강제로 off 상태로 실행한다(R4).

## 4. 디렉터리 구조 (제안)

```
sfe-studio/
├─ AGENTS.md  README.md  CHANGELOG.md  LICENSE  pyproject.toml
├─ docs/                   ANALYSIS · ARCHITECTURE · FEATURE_MATRIX · ROADMAP · UPSTREAM · upstream/(원본 README·CHANGELOG)
├─ src/
│  ├─ bcsfe/               ← upstream (무수정 원칙)
│  └─ bcsfe_studio/
│     ├─ __main__.py       앱 진입(GUI). bcsfe.__main__ 은 import 하지 않음
│     ├─ selftest.py       `--selftest`(헤드리스 core 라운드트립, CI의 EXE 검증용)
│     ├─ app.py            QApplication, DPI/폰트, 예외 훅, 로깅 초기화
│     ├─ paths.py          %APPDATA%\sfeStudio 등 데이터 위치 (설정·백업·캐시·로그)
│     ├─ i18n/             번역 로더 + locales/{ko,en}.properties (upstream과 같은 형식, 폴백 ko→en→키)
│     ├─ service/          bootstrap · session · save_service · backup · changes · validators · tasks
│     │  └─ features/      currency.py cats.py stages.py … (FEATURE_MATRIX 그룹 단위)
│     ├─ gamedata/         게임 데이터 접근(이름/ID/아이콘 provider), 캐시
│     ├─ gui/
│     │  ├─ main_window.py sidebar.py statusbar.py
│     │  ├─ pages/         dashboard · currency · cats · stages · treasures · items · misc · save_manager · settings
│     │  ├─ models/        CatTableModel, CatFilterProxy, StageTreeModel …
│     │  ├─ widgets/       IntFieldEditor, DiffBadge, Card, Toast, ProgressDialog …
│     │  └─ theme/         tokens.py(색·간격·타이포) · dark.qss · light.qss · icons/
│     └─ resources/        앱 아이콘, (라이선스로 허용되는) 번들 리소스만
├─ tests/                  unit(service) · gui(pytest-qt, offscreen) · fixtures(합성 세이브 생성기)
├─ packaging/              studio.spec(PyInstaller) · version_info · 아이콘
└─ .github/workflows/      ci.yml · release.yml
```

### 4.1 Phase 3 구현 메모
- `service/features/cats.py`: `CatCatalog`(정적 게임 데이터) + `CatService`(편집). 편집은 `_Plan`이 목표 값을 모은 뒤 **실제로 바뀌는 필드만** `SetValue`로 만들어 `Composite` 1건으로 실행(키 `cat.<id>.<field>`) → 기존 ChangeTracker의 undo/순변경 감지를 그대로 사용. 해금의 부수효과(스테이지 드롭 `unit_drops`, 장비 메뉴 `menu_unlocks[2]`, `chara_new_flags`)도 같은 방식으로 추적.
- `service/images.py`: 아이콘 캐시(런타임 다운로드/폴더 가져오기). `gui/models/cat_model.py`: 모델·필터 프록시·LRU 아이콘 캐시. 네트워크가 필요한 작업은 모두 `TaskRunner` 워커에서 실행하고 UI 적용은 UI 스레드에서 한다.
- 빈 `SaveFile(cc, gv)`는 고양이 0마리(`Cats.get_gv_cats`가 구버전만 지원) → 테스트는 `Cat.init(i)`로 채운 합성 세이브를 사용.

## 5. 기술 선택과 근거

| 항목 | 선택 | 근거 / 대안 |
|---|---|---|
| Python | **3.12** (빌드·배포), CI 매트릭스에 3.10·3.13 | PySide6 최신 휠 하한이 3.10(ANALYSIS §8). 3.13도 이 세션에서 core 동작 확인. PyInstaller+PySide6 안정성은 3.12가 보수적 선택. **Windows 실측 후 확정** |
| GUI | PySide6(Qt 6) | 사용자 지시. 상업 라이선스 불필요(LGPL), GPL 호환 |
| 패키징 | PyInstaller **onedir 우선**, onefile은 후속 비교 | onedir: 시작 빠름·백신 오탐 적음·LGPL 준수 쉬움. onefile: 배포 간편, 시작 시 압축 해제로 느리고 오탐 가능. 비교 측정은 Phase 6 |
| 테스트 | pytest + pytest-qt(offscreen) | 합성 세이브 기반(실계정 세이브 금지) |
| 정적 검사 | ruff, pyright(스튜디오 코드만 strict) | upstream도 pyright strict라 방향 일치. upstream 코드는 검사 제외 |
| 데이터 저장 | `%APPDATA%\sfeStudio\{config,backups,gamedata,logs}` | 관리자 권한 불필요, 사용자 이름 한글 OK(유니코드 경로). 원본 기본값(`Documents\bcsfe`)과 분리하되 가져오기 옵션 제공 |
| 설정 | GUI 설정은 JSON, core 설정(`ConfigKey`)은 core의 `config.yaml`을 동일 폴더로 지정해 재사용 | core가 읽는 값(`UNLOCK_CAT_ON_EDIT` 등)을 그대로 존중 |
| 네트워크 | core의 `RequestHandler`/`GameDataGetter`를 TaskRunner 워커 안에서 호출 | 재작성 최소화. 타임아웃은 `MAX_REQUEST_TIMEOUT` 사용 |

## 6. GUI 설계

- **레이아웃**: 상단 바(앱명 · 열기 · 저장 · 다른 이름으로 · 백업 · 지역/버전 배지 · 수정됨 표시) / 좌측 사이드바(대시보드, 재화, 캐릭터, 스테이지, 보물, 아이템, 기타, 세이브 관리, 설정) / 중앙 `QStackedWidget`(페이지 지연 생성) / 하단 상태바(작업 상태, 경고·오류, 버전).
- **원본 메뉴 → 사이드바 매핑**은 FEATURE_MATRIX의 섹션 제목이 기준이다. 원본의 `levels`는 스테이지/보물로 분리하고, `gamototo`·`gatya`·`fixes`·`other`는 "기타 게임 데이터"에 하위 탭으로 모은다. `account`(서버 연동)는 D1 결정에 따라 구현하되 기본 비활성·동의 후 노출.
- **디자인 시스템**: `theme/tokens.py`에 색(다크/라이트), 간격(4pt 단위), 반경, 타이포 스케일을 정의하고 QSS를 토큰에서 생성. 컴포넌트(Card, PrimaryButton, SearchField, Badge, DiffRow)는 `widgets/`에서만 스타일링. 하드코딩 색 금지.
- **DPI/폰트**: Qt6 기본 고DPI 스케일링 사용(`QT_ENABLE_HIGHDPI_SCALING` 기본), 폰트 폴백 `Malgun Gothic, Segoe UI, sans-serif`. 아이콘은 SVG(해상도 독립).
- **캐릭터 화면**: `CatTableModel(QAbstractTableModel)` + `CatFilterProxy(QSortFilterProxyModel)` + 상세 패널. 이미지가 있다면 `IconProvider`가 LRU 캐시와 지연 로딩(보이는 행만 요청)을 담당. 다중 선택 → 일괄 Command.
- **변경 비교**: 모든 편집 위젯이 `(원래 값, 현재 값)`을 보여 주고 개별 되돌리기 버튼 제공. 하단 "변경 내역" 드로어는 `ChangeTracker`를 구독.
- **오류 표시**: 서비스는 `StudioError` 계층(사용자 메시지 키 + 상세)만 던진다. GUI는 토스트/모달로 표시하고 상세는 로그로.

## 7. 국제화 설계

- 문자열은 `i18n/locales/{ko,en}.properties`에 키로 보관. 형식은 upstream `.properties`와 동일(키=값, `{var}`)하게 두어 번역자 진입 장벽을 낮추되, **색상 마크업(`<@t>`)은 쓰지 않는다**(GUI는 스타일로 처리).
- 폴백: 선택 언어 → `en` → 키 이름(예외 없이 표시). 누락 키는 로그에 1회 기록.
- 게임 내 이름(고양이/아이템/스테이지)은 게임 데이터의 언어를 따른다. 한국어 이름은 KR 팩(`*_ko.csv`)에서 얻을 수 있으나 EN/JP 세이브에 적용하는 방법은 **스파이크로 확인 후 결정**(ANALYSIS §4).
- 언어 추가 = 로케일 파일 1개 추가(코드 변경 없음).

## 8. 로깅·예외
- `logging` 표준 모듈, `RotatingFileHandler`(`logs/`), 민감정보 필터(inquiry code, password, token, auth header 마스킹). 처리되지 않은 예외는 `sys.excepthook`에서 대화상자 + 로그.
- 로그에 세이브 내용 덤프 금지.

## 9. 테스트 전략
- **fixtures**: `SaveFile(cc=…, gv=…)`로 지역별 합성 세이브 생성, 일부 필드를 채운 변형본. (ANALYSIS §8에서 라운드트립 확인)
- **service 단위 테스트**: 편집→직렬화→재로드 값 확인, 되돌리기, 저장 실패 시 원본 보존(권한 오류/디스크 가득 시뮬레이션), 백업·복구, 캐시 초기화(지역 변경).
- **upstream 계약 테스트**: 가드 대상 심볼 존재, `to_dict/from_dict` 라운드트립 — upstream 갱신 시 깨지면 UPSTREAM 절차를 따른다.
- **GUI 스모크**: pytest-qt `offscreen`으로 메인 창 생성, 페이지 전환, 모델 필터.
- **빌드 검증**: Windows runner에서 EXE 실행 → `--selftest`(창 없이 core 초기화·합성 세이브 라운드트립 후 종료 코드 0) 확인.

## 한국어 용어 기준 (Phase 5)
UI 한국어는 번역이 아니라 **KR 게임(16.0.0) 데이터의 실제 표기**를 따른다. 확인한 용어: 고양이 통조림, 냥코 티켓, 레어 티켓, 플래티넘 티켓, 리더십(아이템), 냥코 슬롯, 냥코 스크래치 복권, 냥코 대포, 고양이 신사, 가마토토, 오토토, 개다래, 적 도감, 레전드 스토리, 우주편·미래편, 유저 랭크. `필요 통솔력`(배틀 에너지 소모)은 리더십 아이템과 다른 용어다.
**미확인(게임 데이터에서 찾지 못함)**: "특수 스킬"(게임 내 정식 명칭 불명), "스킴 아이템", "골드 패스". 이들은 원본 영문명 직역이며 실제 게임 표기와 다를 수 있다. 용어 회귀는 `tests/unit/test_i18n.py::test_ko_uses_official_game_terms`가 막는다.

## 배포 형식: onedir (결정, Phase 6)
**onedir(폴더 배포) 채택.** 이유: ① onefile은 실행할 때마다 임시 폴더에 수백 MB(현재 빌드 약 214MB)를 풀어 시작이 느리고, ② 자기 압축 해제형 단일 EXE는 백신 오탐 사례가 더 많으며, ③ onedir은 문제가 생겼을 때 파일 단위로 확인하기 쉽다. 단점: 사용자가 폴더째 압축을 풀어야 한다(zip으로 배포).
**근거의 한계**: 시작 시간·오탐·크기를 Windows에서 실제로 비교 측정하지 못했다(이 환경은 Linux). 일반적 특성에 근거한 결정이며, Windows 체크리스트 16번에서 오탐을 확인한 뒤 재검토한다. 코드 서명은 하지 않는다(인증서 필요, 비용). 서명 없이 SmartScreen 경고가 뜰 수 있음을 README·Release 설명에 명시한다.

