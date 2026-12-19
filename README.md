# BCSFE Studio

냥코 대전쟁(The Battle Cats) 세이브 파일 편집기 [BCSFE-Python](https://codeberg.org/fieryhenry/BCSFE-Python)(fieryhenry, GPL-3.0)을 기반으로 하는 **Windows용 데스크톱 GUI**입니다. 터미널 없이 쓸 수 있고 한국어가 기본입니다. (임시 이름)

> ⚠️ **주의**: 세이브 편집은 데이터 손상이나 계정 이용 제한(밴)을 일으킬 수 있습니다. 반드시 백업하세요(앱이 열 때·저장 전에 자동 백업합니다). 이 도구는 게임사와 무관한 비공식 팬 도구입니다.
>
> **검증 상태**: 자동 테스트는 합성 세이브와 모의 서버로 Linux에서만 실행했습니다. **Windows 실행, 실제 세이브, 게임 안에서의 동작, 실제 서버 연동은 검증되지 않았습니다.** 자세한 상태는 [docs/FEATURE_MATRIX.md](docs/FEATURE_MATRIX.md)와 [docs/ROADMAP.md](docs/ROADMAP.md).

## 사용
1. [Releases](https://github.com/frong1110/sfe-studio/releases)에서 `BCSFEStudio-windows-x64.zip`을 받아 압축을 풉니다(`.sha256`로 무결성 확인). 서명되지 않은 파일이라 SmartScreen 경고가 뜰 수 있습니다.
2. `BCSFEStudio.exe`를 실행하고 **세이브 열기**로 세이브 파일을 엽니다.
3. 편집 후 **저장**. 변경은 모두 "수정 내역"에서 실행 취소할 수 있습니다.

자세한 설명: [docs/USER_GUIDE.md](docs/USER_GUIDE.md). 데이터(백업·설정·게임 데이터)는 `%APPDATA%\sfeStudio`에 저장됩니다.

## 주요 기능
재화·캐릭터·스테이지/보물·아이템·가마토토/오토토/고양이 신사·미션 등 편집, 자동 백업·복구, 실행 취소, JSON 내보내기/가져오기, 리전·버전 변환, 선택형 공식 서버 연동(기본 꺼짐, 위험 동의 필요). 게임 데이터(CSV)와 캐릭터 이미지는 저작권 때문에 저장소에 없으며 앱이 필요할 때 내려받습니다.

## 문서
| 문서 | 내용 |
|---|---|
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | 사용자 설명, 문제 해결 |
| [docs/WINDOWS_TEST_CHECKLIST.md](docs/WINDOWS_TEST_CHECKLIST.md) | 깨끗한 Windows에서의 수동 테스트 |
| [docs/ANALYSIS.md](docs/ANALYSIS.md) | 원본 코드 분석, 결합도, 위험 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 구조, 설계 원칙, 한국어 용어 기준, 배포 형식 결정 |
| [docs/FEATURE_MATRIX.md](docs/FEATURE_MATRIX.md) | 기능별 이식 상태 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 단계별 계획·진행·결정 |
| [docs/UPSTREAM.md](docs/UPSTREAM.md) | 원본 업데이트 반영 방법, 수정 기록 |
| [AGENTS.md](AGENTS.md) | AI 에이전트 작업 규칙 |
| [docs/upstream/README.md](docs/upstream/README.md) | 원본 BCSFE README |

## 개발
```
pip install -e ".[dev]"
QT_QPA_PLATFORM=offscreen pytest      # Windows PowerShell: $env:QT_QPA_PLATFORM="offscreen"; pytest
ruff check .
python -m bcsfe_studio                # 앱 실행
pyinstaller packaging/studio.spec --noconfirm   # Windows 빌드(onedir) → dist/BCSFEStudio
```
릴리스: `src/bcsfe_studio/__init__.py`의 `__version__`을 올리고 같은 값의 태그 `vX.Y.Z`를 푸시하면 `.github/workflows/release.yml`이 테스트 → 빌드 → selftest 통과 시에만 Release를 만듭니다(`workflow_dispatch`는 공개 없이 빌드만).

## 라이선스
GPL-3.0-or-later. 원본 저작권은 fieryhenry에게 있으며 [LICENSE](LICENSE)를 따릅니다. 소스 코드는 이 저장소에서 받을 수 있습니다. 변경 내역은 [docs/UPSTREAM.md](docs/UPSTREAM.md)에 기록합니다.
