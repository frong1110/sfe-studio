# CHANGELOG

BCSFE Studio의 변경 이력입니다. 원본 BCSFE의 이력은 [docs/upstream/CHANGELOG.md](docs/upstream/CHANGELOG.md)에 있습니다.

- 스테이지 페이지에 에니그마 스테이지·마계편·발생 스테이지 편집 추가(합성 세이브로만 테스트)

- ItF 타이머 점수, 챌린지·냥코도 점수, 보물 그룹 편집 추가(합성 세이브로만 테스트)

- 기타 페이지에 가마토토·고양이 신사·냥코 대포·기지 재료·기술자 편집 추가(합성 세이브로만 테스트)

- 기타 페이지에 플레이 시간·가챠 시드·필리버스터·크래시 복구 추가(합성 세이브로만 테스트)

- 기타 페이지에 편성 슬롯·도박 이벤트 초기화·메달 편집 추가(합성 세이브로만 테스트)

- 기타 페이지에 적 도감·유저 랭크 보상 편집 추가(합성 세이브로만 테스트)

## [Unreleased]

### 추가
- Phase 0: 원본 BCSFE 3.6.1 분석 및 설계 문서(`docs/ANALYSIS.md`, `ARCHITECTURE.md`, `FEATURE_MATRIX.md`, `ROADMAP.md`, `UPSTREAM.md`), `AGENTS.md`, 새 `README.md`

- Phase 1: `bcsfe_studio` 패키지(PySide6 메인 창, 사이드바 탐색, 다크/라이트 테마, 한국어/영어 i18n, core 부트스트랩·대화형 가드, 로그 마스킹), 테스트 26개, PyInstaller spec, GitHub Actions CI(Linux 테스트 + Windows 빌드), `tools/fetch_wiki_icons.py`
- Phase 2: 세이브 열기/저장(원자적·검증·자동 백업), 백업 관리·복구, 변경 추적(undo/redo), 재화 10종 편집, 대시보드, 종료 시 미저장 경고, 테스트 75개, 확장된 `--selftest`, 열 때 밴 메시지 자동 제거(설정·실행 취소 지원)
- Phase 3: 캐릭터 관리 페이지(검색·희귀도/보유 필터·정렬·다중 선택, 이름/희귀도/형태/레벨 표시), 일괄 편집(보유·3/4형태·레벨·본능·도감, 실행 취소 지원), 게임 데이터 로드(GitLab 미러 자동 전환), 고양이 아이콘 지연 로딩·런타임 다운로드/폴더 가져오기, 변경 내역 한글 표기, 테스트 103개
- Phase 4(1): 아이템 관리 페이지(캐타민·캐츠아이·보물 상자·고양이 열매)
- Phase 4(2): 스테이지 관리(스토리 9챕터 클리어 횟수·진행도·챕터 클리어·튜토리얼 클리어), 보물 관리(단계 편집)
- Phase 4(3): 스테이지 페이지에 이벤트·강습(가운틀렛)·냥코탑·신 레전드 스토리·전설의 퀘스트·제로 레전드 등 분류별 맵/별/스테이지 편집(공통 편집기)

### 변경
- 원본 `README.md`, `CHANGELOG.md`를 `docs/upstream/`로 이동(이유: 프로젝트 자체 문서 확보. `src/bcsfe`는 무수정)
- `pyproject.toml`을 Studio용으로 변경(`docs/UPSTREAM.md` 수정 기록 참고)
