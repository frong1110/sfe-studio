# BCSFE Studio

냥코 대전쟁(The Battle Cats) 세이브 파일 편집기 [BCSFE-Python](https://codeberg.org/fieryhenry/BCSFE-Python)(fieryhenry, GPL-3.0)을 기반으로 하는 **Windows용 데스크톱 GUI** 프로젝트입니다. (임시 이름)

> ⚠️ **현재 상태: Phase 0(원본 분석·설계) 완료, 사용자 승인 대기.** GUI는 아직 구현되지 않았고 실행 가능한 앱·EXE도 아직 없습니다. 진행 상황은 [`docs/ROADMAP.md`](docs/ROADMAP.md)를 보세요.

## 목표
- 터미널·Python 지식 없이 쓸 수 있는 PySide6 기반 독립 앱(한국어 기본, 다크/라이트 테마)
- 원본의 세이브 처리 로직(`src/bcsfe`)을 수정 없이 재사용하고 GUI와 분리
- 세이브 안전성 우선: 자동 백업, 원자적 저장, 변경 추적·되돌리기

## 주의
- 세이브 편집은 데이터 손상이나 계정 제한을 일으킬 수 있습니다. 반드시 백업하세요. 이 도구는 게임사와 무관한 비공식 도구입니다.
- 게임 데이터·이미지는 이 저장소에 포함되지 않으며 저작권은 각 권리자에게 있습니다.

## 문서
| 문서 | 내용 |
|---|---|
| [docs/ANALYSIS.md](docs/ANALYSIS.md) | 원본 코드 분석, 결합도, 위험 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 구조와 설계 원칙 |
| [docs/FEATURE_MATRIX.md](docs/FEATURE_MATRIX.md) | 기능별 이식 상태 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 단계별 계획, 결정 대기 항목 |
| [docs/UPSTREAM.md](docs/UPSTREAM.md) | 원본 업데이트 반영 방법, 수정 기록 |
| [AGENTS.md](AGENTS.md) | AI 에이전트 작업 규칙 |
| [docs/upstream/README.md](docs/upstream/README.md) | 원본 BCSFE README(설치·사용법) |

## 개발 환경 (현재 가능한 것)
원본 코어만 설치해 확인할 수 있습니다(Python ≥ 3.10 권장).
```
pip install -e .
python -c "import bcsfe; print(bcsfe.__version__)"
```
GUI 실행/빌드 방법은 Phase 1~2에서 추가됩니다.

## 라이선스
GPL-3.0-or-later. 원본 저작권은 fieryhenry에게 있으며 [LICENSE](LICENSE)를 따릅니다. 변경 내역은 [docs/UPSTREAM.md](docs/UPSTREAM.md)에 기록합니다.
