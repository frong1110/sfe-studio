# FEATURE_MATRIX — 기능 이식 현황

> 기준 문서: 기존 BCSFE(v3.6.1) 기능과 GUI 이식 상태의 **단일 기준**. 기능 상태를 바꿀 때 이 문서만 갱신한다.
> 근거: `src/bcsfe/cli/feature_handler.py`의 `get_features()` 전수 조사(Phase 0). 줄 번호는 분석 시점 기준이며 upstream 갱신 시 달라질 수 있다.
> 상태: 미착수 / 설계 완료 / 구현 중 / 구현 완료 / 테스트 완료 / 보류. 테스트 열은 `-`(없음) 또는 테스트 파일.

관련 GUI 모듈은 `src/bcsfe_studio/gui/pages/` 아래의 **계획**이며 아직 존재하지 않는다.


## 재화 관리 (`gui/pages/currency.py`) — Phase 2

| 기존 기능명 | 원본 코드 위치 | GUI 이식 상태 | 관련 GUI 모듈 | 테스트 | 남은 문제 |
|---|---|---|---|---|---|
| `catfood` | `cli/edits/basic_items.py:23` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | 편집 시 `BackupMetaData.add_managed_item` 기록(서버 업로드용) 재현 필요. 경고 문구 유지; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `xp` | `cli/edits/basic_items.py:41` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | -; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `normal_tickets` | `cli/edits/basic_items.py:50` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | -; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `rare_tickets` | `cli/edits/basic_items.py:94` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | 안전 대안(rare_ticket_trade)으로 유도하는 흐름 유지; managed item 기록; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `rare_ticket_trade_feature_name` | `cli/edits/rare_ticket_trade.py:9` | 테스트 완료 | `gui/pages/items.py`, `service/features/storage.py` | `tests/gui/test_items_page.py` | 아이템 페이지 카드. 합성 세이브만 테스트, 게임 내 동작 미확인 |
| `platinum_tickets` | `cli/edits/basic_items.py:117` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | managed item 기록 여부 확인 필요; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `legend_tickets` | `cli/edits/basic_items.py:142` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | 동일; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `platinum_shards` | `cli/edits/basic_items.py:161` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | -; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `np` | `cli/edits/basic_items.py:176` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | -; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `leadership` | `cli/edits/basic_items.py:185` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | -; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `100_million_tickets` | `cli/edits/basic_items.py:61` | 테스트 완료 | `gui/pages/currency.py`, `service/features/currency.py` | `tests/unit/test_currency.py`, `tests/gui/test_pages.py` | 경고 문구 유지; 서비스 규칙은 원본 소스 기준(managed item·최대값·i16/i32). 합성 세이브로만 검증 |
| `event_tickets` | `cli/edits/event_tickets.py:35` | 구현 완료 | `service/features/event_tickets.py`, `gui/pages/account.py` | `tests/unit/test_server.py` | 모의 서버로만 테스트. 이벤트 데이터는 익명 임시 계정으로 내려받음 |
| `treasure_chests` | `cli/edits/basic_items.py:247` | 테스트 완료 | `gui/pages/items.py`, `service/features/items.py` | `tests/unit/test_items_service.py`, `tests/gui/test_items_page.py` | 재화 페이지가 아닌 '아이템 관리'에 배치. 상자 수는 세이브 기준 |

## 아이템 관리 (`gui/pages/items.py`) — Phase 4

| 기존 기능명 | 원본 코드 위치 | GUI 이식 상태 | 관련 GUI 모듈 | 테스트 | 남은 문제 |
|---|---|---|---|---|---|
| `battle_items / battle_items_endless` | `cli/edits/basic_items.py:194,198` | 테스트 완료 | `gui/pages/items.py`, `service/features/items.py` | `tests/unit/test_items_service.py`, `tests/gui/test_items_page.py` | 합성 세이브만 테스트. 라비린스 메달은 i16 저장이라 32767로 제한. 무한 타이머의 게임 내 동작은 미확인 |
| `catseyes` | `cli/edits/basic_items.py:224` | 테스트 완료 | `gui/pages/items.py`, `service/features/items.py` | `tests/unit/test_items_service.py`, `tests/gui/test_items_page.py` | - |
| `catfruit` | `cli/edits/basic_items.py:274` | 테스트 완료 | `gui/pages/items.py`, `service/features/items.py` | `tests/unit/test_items_service.py`, `tests/gui/test_items_page.py` | 구버전(<110400) 누적 최대값 규칙 반영 |
| `catamins` | `cli/edits/basic_items.py:202` | 테스트 완료 | `gui/pages/items.py`, `service/features/items.py` | `tests/unit/test_items_service.py`, `tests/gui/test_items_page.py` | - |
| `talent_orbs` | `core/game/catbase/talent_orbs.py:703` | 테스트 완료 | `gui/pages/misc.py`(OrbsWidget), `service/features/orbs.py` | `tests/gui/test_misc_page.py` | 기타 게임 데이터 탭. KR 16.0.0 실데이터로 310종 로드 확인(스크립트). 저장 형식 한도(11.4.0 미만 127/이상 32767) 적용. 게임 내 동작 미확인 |
| `scheme_items` | `cli/edits/basic_items.py:342` | 테스트 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/gui/test_misc_page.py`, `tests/contract/test_game_data_integration.py` | 기타 게임 데이터 탭. KR 16.0.0 실데이터로 35개 항목 로드 확인(SFE_INTEGRATION). 게임 내 지급 동작은 미확인 |
| `labyrinth_medals` | `cli/edits/basic_items.py:370` | 테스트 완료 | `gui/pages/items.py`, `service/features/items.py` | `tests/unit/test_items_service.py`, `tests/gui/test_items_page.py` | 합성 세이브만 테스트. 라비린스 메달은 i16 저장이라 32767로 제한. 무한 타이머의 게임 내 동작은 미확인 |
| `reset_golden_cat_cpus` | `cli/edits/basic_items.py:17` | 테스트 완료 | `gui/pages/items.py`, `service/features/items.py` | `tests/unit/test_items_service.py`, `tests/gui/test_items_page.py` | 합성 세이브만 테스트. 라비린스 메달은 i16 저장이라 32767로 제한. 무한 타이머의 게임 내 동작은 미확인 |

## 캐릭터 관리 (`gui/pages/cats.py`) — Phase 3

| 기존 기능명 | 원본 코드 위치 | GUI 이식 상태 | 관련 GUI 모듈 | 테스트 | 남은 문제 |
|---|---|---|---|---|---|
| `unlock_remove_cats` | `cli/edits/cat_editor.py:599` | 테스트 완료 | `gui/pages/cats.py`, `service/features/cats.py` | `tests/unit/test_cats_service.py`, `tests/gui/test_cats_page.py` | UNLOCK_CAT_ON_EDIT·RESET_CAT_DATA 규칙 재구현(소스 기준). 합성 세이브·가짜 카탈로그로만 검증 |
| `upgrade_cats` | `cli/edits/cat_editor.py:686` | 구현 완료 | `gui/pages/cats.py`, `service/features/cats.py` | `tests/unit/test_cats_service.py`, `tests/gui/test_cats_page.py` | 기본/+레벨 직접 설정(최대값은 unitbuy). 원본의 `catseyes_used`·`max_upgrade_level` 갱신과 STRICT_UPGRADE 시뮬레이션은 미재현(게임 내 검증 방식 미확인). 게임 데이터 없으면 편집 비활성 |
| `true_form_remove_form_cats / force_true_form_cats` | `cli/edits/cat_editor.py:622,670` | 테스트 완료 | `gui/pages/cats.py`, `service/features/cats.py` | `tests/unit/test_cats_service.py`, `tests/gui/test_cats_page.py` | SET_CAT_CURRENT_FORMS 반영, 강제 옵션 지원 |
| `fourth_form_remove_form_cats / force_fourth_form_cats` | `cli/edits/cat_editor.py:646,678` | 테스트 완료 | `gui/pages/cats.py`, `service/features/cats.py` | `tests/unit/test_cats_service.py`, `tests/gui/test_cats_page.py` | SET_CAT_CURRENT_FORMS 반영, 강제 옵션 지원 |
| `upgrade_talents_remove_talents_cats` | `cli/edits/cat_editor.py:694` | 구현 완료 | `gui/pages/cats.py`, `service/features/cats.py` | `tests/unit/test_cats_service.py`, `tests/gui/test_cats_page.py` | 본능 편집/모두 최대/초기화. 단일 선택 시 개별 레벨 편집. 본능 데이터가 있는 합성 세이브 테스트는 서비스 단위만(실제 본능 데이터 경로는 수동 확인 필요). 원본의 게임 버전 불일치 경고는 미구현 |
| `unlock_remove_cat_guide` | `cli/edits/cat_editor.py:719` | 테스트 완료 | `gui/pages/cats.py`, `service/features/cats.py` | `tests/unit/test_cats_service.py`, `tests/gui/test_cats_page.py` | - |
| `cats (통합 편집, SEPARATE_CAT_EDIT_OPTIONS=False 경로)` | `cli/edits/cat_editor.py (`edit_cats`)` | 보류 | `cats` | - | GUI는 항상 분리 방식(SEPARATE_CAT_EDIT_OPTIONS=True 경로)으로 통일 |
| `special_skills` | `cli/edits/basic_items.py:395 / core/game/catbase/special_skill.py` | 테스트 완료 | `gui/pages/skills_widget.py`, `service/features/skills.py` | `tests/gui/test_misc_page.py` | 기타 게임 데이터 탭. KR 16.0.0 실데이터로 10개 스킬명·최대값 로드 확인(스크립트, 계약 테스트에는 미포함). 게임 내 동작 미확인. 원본의 랜덤 범위(Upgrade.base_range)는 미이식(원본 편집 경로에서도 사용되지 않음) |
| `cat_storage` | `cli/edits/storage.py` | 테스트 완료 | `gui/pages/storage_widget.py`, `service/features/storage.py` | `tests/gui/test_misc_page.py` | 기타 게임 데이터 탭. 고양이·특수 스킬 추가(빈 칸 부족 시 부분 추가 없이 거부), 제거, 비우기. 합성 세이브만 테스트. 게임 내 동작 미확인. 원본의 스킬 공간 검사 결함은 수정(실제 개수 기준) |

## 스테이지/보물 (`gui/pages/stages.py`, `treasures.py`) — Phase 4

| 기존 기능명 | 원본 코드 위치 | GUI 이식 상태 | 관련 GUI 모듈 | 테스트 | 남은 문제 |
|---|---|---|---|---|---|
| `clear_tutorial` | `cli/edits/clear_tutorial.py:6` | 테스트 완료 | `gui/pages/story_pages.py`, `service/features/story.py` | `tests/unit/test_story_service.py`, `tests/gui/test_story_pages.py` | 명시적 버튼(자동 적용 없음). 원본과 같은 필드를 추적 편집으로 변경 |
| `clear_story` | `core/game/map/story.py:556` | 테스트 완료 | `gui/pages/story_pages.py`, `service/features/story.py` | `tests/unit/test_story_service.py`, `tests/gui/test_story_pages.py` | 스토리 9챕터: 스테이지별 클리어 횟수, 진행도 설정, 챕터 전체 클리어(선행 챕터 옵션), 초기화. 의도적 차이: 진행도를 낮출 때 원본은 해당 인덱스 스테이지를 미클리어로 되돌리지 않음 → Studio는 진행도 이상 스테이지를 모두 미클리어 처리 |
| `story_treasures` | `core/game/map/story.py:908` | 구현 완료 | `gui/pages/story_pages.py`, `service/features/story.py` | `tests/unit/test_story_service.py`, `tests/gui/test_story_pages.py` | 스테이지별/챕터별/전체 보물 단계. 보물 그룹(treasure group) 단위 편집은 미구현. 원본 개별 편집은 스테이지 인덱스를 한 번 더 변환해 다른 스테이지에 적용될 가능성이 있음(미확인) → Studio는 표시된 스테이지에 적용 |
| `itf_timed_scores` | `core/game/map/story.py:939` | 구현 완료 | `stages` | - | - |
| `challenge_score` | `core/game/map/challenge.py:74` | 구현 완료 | `stages` | - | - |
| `dojo_score` | `core/game/map/dojo.py:358` | 구현 완료 | `stages` | - | - |
| `add_enigma_stages / clear_enigma_stages` | `core/game/map/enigma.py:167, gauntlets.py:344` | 구현 완료 | `stages` | - | - |
| `unlock_aku_realm / aku_chapters` | `cli/edits/aku_realm.py:6, core/game/map/aku.py:187` | 구현 완료 | `stages` | - | - |
| `outbreaks` | `core/game/map/outbreaks.py:212` | 구현 완료 | `stages` | - | - |
| `filibuster_reclearing` | `cli/edits/basic_items.py:404` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `sol / event / collab` | `core/game/map/event.py:828-836` | 테스트 완료 | `gui/pages/map_widget.py`, `service/features/maps.py` | `tests/unit/test_maps_service.py`, `tests/gui/test_map_widget.py` | 3개 분류(type 0/1/2). 합성 구조로만 검증(실제 이벤트 세이브 미검증). 맵 이름은 게임 데이터(Map_Name.csv) |
| `gauntlets / collab_gauntlets / behemoth_culling` | `core/game/map/gauntlets.py:329-339` | 테스트 완료 | `gui/pages/map_widget.py`, `service/features/maps.py` | `tests/unit/test_maps_service.py`, `tests/gui/test_map_widget.py` | 공통 맵 편집기. 합성 세이브 왕복(저장·재열기) 검증 |
| `uncanny / catamin_stages` | `core/game/map/uncanny.py:46,117` | 구현 완료 | `gui/pages/map_widget.py`, `service/features/maps.py` | `tests/unit/test_maps_service.py`, `tests/gui/test_map_widget.py` | 공통 맵 편집기(언캐니 NA/13000, 고양이 드링크 B/14000). 별도의 catamin 클리어 횟수 전용 편집(UncannyChapters.change_clear_amount_catamin)은 미이식 |
| `legend_quest` | `core/game/map/legend_quest.py:370` | 구현 완료 | `gui/pages/map_widget.py`, `service/features/maps.py` | `tests/unit/test_maps_service.py`, `tests/gui/test_map_widget.py` | 공통 맵 편집기(D/16000) |
| `towers` | `core/game/map/tower.py:66` | 구현 완료 | `gui/pages/map_widget.py`, `service/features/maps.py` | `tests/unit/test_maps_service.py`, `tests/gui/test_map_widget.py` | 공통 맵 편집기(V/7000). 타워 아이템 획득 상태(item_obtain_states)는 미이식 |
| `zero_legends / dojo_catclaw_championships` | `core/game/map/zero_legends.py:283,289` | 구현 완료 | `gui/pages/map_widget.py`, `service/features/maps.py` | `tests/unit/test_maps_service.py`, `tests/gui/test_map_widget.py` | 공통 맵 편집기(ND/34000, G/37000). 원본의 제로 레전드 경고문은 UI에 미표시 |

## 냥코 대전쟁 기지/가마토토 (`gui/pages/gamototo.py`) — Phase 4

| 기존 기능명 | 원본 코드 위치 | GUI 이식 상태 | 관련 GUI 모듈 | 테스트 | 남은 문제 |
|---|---|---|---|---|---|
| `engineers` | `cli/edits/basic_items.py:346` | 구현 완료 | `gui/pages/misc.py`, `service/features/gamoto.py` | `tests/unit/test_gamoto_service.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `base_materials` | `core/game/gamoto/base_materials.py:70` | 구현 완료 | `gui/pages/misc.py`, `service/features/gamoto.py` | `tests/unit/test_gamoto_service.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `gamatoto_xp_level / gamatoto_helpers` | `core/game/gamoto/gamatoto.py:400,438` | 구현 중 | `gui/pages/misc.py`, `service/features/gamoto.py` | `tests/unit/test_gamoto_service.py`, `tests/gui/test_misc_page.py` | XP/레벨만 이식. 도우미(희귀도별) 미이식 |
| `ototo_cat_cannon` | `core/game/gamoto/ototo.py:442` | 구현 완료 | `gui/pages/misc.py`, `service/features/gamoto.py` | `tests/unit/test_gamoto_service.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `cat_shrine` | `core/game/gamoto/cat_shrine.py:135` | 구현 완료 | `gui/pages/misc.py`, `service/features/gamoto.py` | `tests/unit/test_gamoto_service.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |

## 기타 게임 데이터 (`gui/pages/misc.py`) — Phase 4

| 기존 기능명 | 원본 코드 위치 | GUI 이식 상태 | 관련 GUI 모듈 | 테스트 | 남은 문제 |
|---|---|---|---|---|---|
| `rare/normal/event_gatya_seed` | `cli/edits/basic_items.py:354-362` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 (고급 항목·경고 표시) |
| `unlocked_slots` | `core/game/battle/slots.py:193` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `reset_gambling_events` | `core/game/catbase/gambling.py:107` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `restart_pack` | `cli/edits/basic_items.py:315` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `playtime` | `core/game/catbase/playtime.py` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `enemy_guide` | `cli/edits/enemy_editor.py:169` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `user_rank_rewards` | `core/game/catbase/user_rank_rewards.py:267` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 (수령 표시만 변경, 아이템 미지급: 원본과 동일) |
| `gold_pass` | `core/game/catbase/nyanko_club.py:230` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 (유료 혜택 부여: 경고·확인창 표시, 계정 제한 위험) |
| `medals` | `core/game/catbase/medals.py:91` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 (메달 이름은 게임 데이터 필요) |
| `missions` | `core/game/catbase/mission.py:202` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `밴 메시지 제거 (REMOVE_BAN_MESSAGE_ON_LOAD)` | `cli/feature_handler.py:296` | 테스트 완료 | `gui/pages/pages.py`(설정), `service/features/flags.py` | `tests/unit/test_flags.py`, `tests/gui/test_pages.py` | 열 때 자동 적용(설정으로 끌 수 있음, 기본 켜짐). 수정 내역에 기록되고 실행 취소 가능 |
| `unlock_equip_menu` | `cli/edits/basic_items.py:399` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 |
| `fix_gamatoto_crash / fix_ototo_crash / fix_time_errors / fix_officer_pass_crash` | `cli/edits/fixes.py:9-22, core/game/catbase/officer_pass.py:75` | 구현 완료 | `gui/pages/misc.py`, `service/features/misc_data.py` | `tests/unit/test_misc_data.py`, `tests/gui/test_misc_page.py` | 합성 세이브만 테스트 (오토토·오피서는 확인창) |

## 세이브 관리 (`gui/pages/save_manager.py`) — Phase 2

| 기존 기능명 | 원본 코드 위치 | GUI 이식 상태 | 관련 GUI 모듈 | 테스트 | 남은 문제 |
|---|---|---|---|---|---|
| `save_save / save_save_file / 문서 폴더 저장` | `cli/save_management.py:15,38` | 테스트 완료 | `gui/main_window.py`, `service/save_service.py` | `tests/unit/test_save_session.py`, `tests/gui/test_main_window.py` | 원본 `to_file`은 예외를 삼킴 → 서비스에서 원자적 저장으로 대체. '문서 폴더 저장'은 '다른 이름으로 저장'으로 대체. 저장 시 managed item 업로드 확인(`upload_items_checker`)은 서버 연동(Phase 4)에서 구현 |
| `export_save / load_save (JSON)` | `cli/save_management.py:235,488; cli/main.py:~230` | 테스트 완료 | `gui/pages/save_manager.py`, `service/json_io.py` | `tests/unit/test_json_io.py`, `tests/gui/test_pages.py` | 인증 정보는 기본 제외(옵트인 시 경고 확인). 가져오기는 열린 세이브를 건드리지 않고 새 파일에 원자적으로 쓰며 되읽기 검증·기존 파일 백업. JSON 왕복 시 튜플→리스트 차이는 검증에서 정규화(upstream from_dict 특성). 합성 세이브만 테스트, 게임 내 동작 미확인 |
| `convert_region / convert_version` | `cli/save_management.py:504,516` | 구현 완료 | `gui/pages/save_manager.py`, `service/convert.py` | `tests/unit/test_convert.py`, `tests/gui/test_pages.py` | 버전 변환은 원본과 동일(set_gv). 리전 변환은 set_cc까지만: 원본의 서버 `create_new_account` 단계는 D1 승인 전이라 미실행 → 리전 변환 세이브는 게임에서 거부될 수 있음(경고 표시). 적용 전 복사본 시험(직렬화→재파싱 검증)·디스크 백업·확인 체크박스+확인창·실행 취소 가능. 합성 세이브만 테스트, 게임 내 동작 미확인, 서버 단계 때문에 '테스트 완료'로 표기하지 않음 |
| `세이브 파일 선택/최근 세이브/ADB·루트·Waydroid에서 가져오기` | `cli/save_management.py, cli/recent_saves.py, core/io/adb_handler.py` | 보류 | `save_manager` | - | Windows 사용자 대상 우선순위 낮음. ADB는 후속 단계에서 검토 |
| `adb_push / adb_push_rerun / root_push / root_push_rerun` | `cli/save_management.py:118-217` | 보류 | `save_manager` | - | ADB(Windows 가능)만 Phase 4 이후 검토. root/Waydroid는 Windows 비대상 |

## 계정/서버 (`gui/pages/account.py`) — Phase 4 (D1: 이식 결정, 옵트인)

| 기존 기능명 | 원본 코드 위치 | GUI 이식 상태 | 관련 GUI 모듈 | 테스트 | 남은 문제 |
|---|---|---|---|---|---|
| `save_upload` | `cli/save_management.py:66` | 구현 완료 | `service/server.py`, `gui/pages/account.py` | `tests/unit/test_server.py`, `tests/gui/test_pages.py` | 모의 서버로만 테스트. 실제 서버 동작 미검증. 기본 꺼짐+동의, 복사본에서 실행 후 성공 시에만 반영 |
| `unban_account` | `cli/save_management.py:90` | 구현 완료 | `service/server.py`, `gui/pages/account.py` | `tests/unit/test_server.py` | 새 계정 생성(문의 코드·토큰 교체). 모의 서버 테스트만 |
| `upload_items` | `cli/save_management.py:250` | 구현 완료 | `service/server.py`, `gui/pages/account.py` | `tests/unit/test_server.py` | 모의 서버 테스트만 |
| `inquiry_code / password_refresh_token` | `cli/edits/basic_items.py:321,332` | 구현 완료 | `service/server.py`, `gui/pages/account.py` | `tests/unit/test_server.py` | 가림 표시·로그 마스킹·JSON 내보내기에서 제외(order_ids 내 토큰 포함) |
| `load_save_from_codes` (이전 코드로 세이브 받기) | `core/server/server_handler.py:520` (`ServerHandler.from_codes`) | 구현 완료 | `service/server.py`, `gui/pages/account.py` | `tests/unit/test_server.py`, `tests/gui/test_pages.py` | 모의 서버 테스트만, 실제 서버 미검증. 열린 세이브는 건드리지 않고 새 파일로 저장(받은 데이터는 `서버에서 받음` 백업). 슬라이스 21에서 사용자에게 알리지 않고 제외했던 것을 슬라이스 22에서 추가 |

## 편집기 자체 (`gui/pages/settings.py`) — Phase 2/5

| 기존 기능명 | 원본 코드 위치 | GUI 이식 상태 | 관련 GUI 모듈 | 테스트 | 남은 문제 |
|---|---|---|---|---|---|
| `config (21개 ConfigKey)` | `core/io/config.py:469` | 테스트 완료 | `gui/pages/pages.py`(SettingsPage), `service/core_config.py` | `tests/unit/test_core_config.py`, `tests/gui/test_pages.py` | 21개 키 전수 매핑(core_config.py 독스트링): 노출 7(DISABLE_MAXES·RESET_CAT_DATA·SET_CAT_CURRENT_FORMS·UNLOCK_CAT_ON_EDIT·FORCE_LANG_GAME_DATA·MAX_REQUEST_TIMEOUT·GAME_DATA_REPO), 앱 자체 설정으로 대체 4(LOCALE·THEME·MAX_BACKUPS·REMOVE_BAN_MESSAGE_ON_LOAD), CLI/ADB 전용·미사용 8, 의도적 비노출 2(IGNORE_PARSE_ERROR=항상 끔, STRICT_BAN_PREVENTION=서버 기능 D1 대기). 위험 항목은 확인창. 설정 페이지는 스크롤 영역으로 변경 |
| `update_external (업데이트·외부 locale/theme)` | `core/__init__.py:359` | 보류 | `settings` | - | PyPI 자동업데이트(`Updater`)는 EXE 환경에 부적합 → GitHub Releases 확인으로 대체 검토 |
| `manage_game_data` | `core/__init__.py:376` | 테스트 완료 | `gui/pages/game_data_card.py`(설정), `service/game_data.py` | `tests/unit/test_game_data_service.py`, `tests/gui/test_game_data_card.py`, `tests/contract/test_game_data_integration.py`(opt-in, KR 16.0.0 실다운로드) | 목록/받기/삭제/오래된 팩 정리/세이브 버전 불일치 경고. 안전 압축 해제(data 필터)·원자적 교체. KR 외 리전 실다운로드 미실행 |
| `locale/theme 추가·편집` | `core/io/config.py:259-466` | 보류 | `settings` | - | GUI 자체 i18n/테마 시스템으로 대체. 기존 locale은 게임 용어 참조용으로만 사용 |
| `exit (저장 전 확인)` | `cli/main.py:266` | 테스트 완료 | `gui/main_window.py`, `service/recovery.py` | `tests/unit/test_recovery.py`, `tests/gui/test_main_window.py` | 종료 시 미저장 확인(저장/버리기/취소), 작업 중 종료는 안내 후 거부. 원본 save.temp에 해당하는 충돌 복구 초안: 수정 5초 후 app data/recovery에 기록, 저장·버리기·정상 종료 시 삭제, 다음 실행 때 파일로 저장(검증)/백업 보관/삭제 선택. 실제 크래시 재현(프로세스 강제 종료)은 미실행 — 정상 경로와 파일 상태만 테스트 |

## 보충

- 카테고리 재매핑: 원본 CLI 메뉴(save_management / items / cats_special_skills / levels / gamototo / account / gatya / fixes / other / editor)는 GUI 사이드바(대시보드 / 재화 / 캐릭터 / 스테이지 / 보물 / 아이템 / 기타 / 세이브 관리 / 설정)로 재배치한다. 근거는 docs/ARCHITECTURE.md §6.
- 원본에 없는 GUI 신규 기능(대시보드, 변경 내역 비교, 되돌리기, 백업 복구 UI)은 `docs/ROADMAP.md`에서 추적한다.
