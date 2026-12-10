# EVALUATION — RecallDesk (ContextCon) — 독립 평가

- **평가자:** 독립 평가자 (제작 에이전트와 별개). 심사위원 관점, 직접 실행 검증.
- **평가 일시:** 2026-12-11 01:45–01:53 KST (16:45–16:53 UTC)
- **평가 대상:** `~/workspace/hackathons/contextcon/`
- **대회:** ContextCon: Remember Everything (YugabyteDB/Meko, HackerEarth 개최).
  마감 2027-01-18 16:59 KST, 총상금 $10,000 (대상 $4,000 / 2위 $2,500 / 3위 $1,500 /
  Best use of shared memory $1,000 / People's choice $1,000). 등록자 약 2.2K.
- **프로젝트:** RecallDesk — Triage → Resolver → Auditor 3에이전트가 하나의 Meko
  datapack을 공유하는 고객지원 데스크. 주 트랙 02 Agentic Support, 부 트랙 08 Token Efficiency.

## ⚠️ 스냅샷 주의 (반드시 읽을 것)

**2차 개발이 평가 도중에 병렬로 진행 중이었고, 평가 중에 파일이 바뀌었다.**

- 평가 시작 시점 스냅샷은 v0.1이었으나, 평가 도중(16:47–16:50 UTC) `app/tokens.py`,
  `app/meko_client.py` v0.2, `app/agents.py` v0.2가 교체됐고, 이어서 `app/benchmark.py`,
  `tests/test_phase2.py`, `app/server.py` v0.2, `app/static/index.html` v0.2가 새로
  생기거나 교체됐다. 아래 검증 결과는 **최종 스냅샷(2026-12-11 약 01:52 KST 기준)**에
  대한 것이며, 그 이전 v0.1에 대한 관찰은 별도로 구분해 적었다.
- `data/recalldesk.db`는 병렬 개발 에이전트와 공유 상태라 평가 중에도 계속 변했다
  (평가자가 서버 기동으로 더럽힌 뒤 md5 검증 복원을 2회 했으나, 병렬 작업이 이후 다시
  덮어썼다. 최종 상태는 병렬 작업의 것으로, 평가자는 마지막에 DB를 건드리지 않았다).
  `-journal` 파일이 남아 있는 채로 프로세스가 없는 상태도 관찰됐다(강제 종료된
  프로세스의 잔재로 보임).
- 최종 스냅샷 파일 해시 (md5): `agents.py b2e44a01`, `meko_client.py 81a892e3`,
  `tokens.py c55f0f7d`, `benchmark.py 8f60a69e`, `server.py 28bd0808`,
  `test_recall.py fd3d0900`, `test_phase2.py 728284ed`, `README.md fecc77d0`,
  `RESEARCH.md b519aee9`, `ARCHITECTURE.md 756c498b`.

## 1. 직접 실행 검증 결과

### 1.1 테스트 스위트

| 스위트 | 결과 | 비고 |
|---|---|---|
| `python3 tests/test_recall.py` | **5/5 통과 (2회 실행 모두)** | 재사용·승격·트레이스·토큰 절감·무관 티켓 오재사용 방지 |
| `python3 tests/test_phase2.py` | **13/14 통과, 1 실패, 1 미실행 (2회 실행 모두 동일)** | 아래 참조 |
| `python3 -m pytest tests/ -q` | **실행 불가** | `No module named pytest` — README의 첫 테스트 명령이 클린 환경에서 실패한다. 직접 실행기는 동작한다. |

`test_phase2.py` 실패 내역 (재현됨, 2회 동일):
- `test_server_api`가 `POST /api/handle-all` 응답 대기 중 `TimeoutError` (http.client
  타임아웃 5초)로 실패. 그 뒤의 `test_token_estimators_agree_on_direction`은
  두 번 다 실행되지 않았다.
- 원인 분석: 단독 서버 기동 시 `/api/handle-all`은 실제로 동작하나 **3.8초**가 걸렸다
  (5개 티켓, SQLite 커밋 다수). 테스트의 클라이언트 타임아웃이 5초라, DB 경합이
  조금만 더해지면 그대로 터진다. 즉 테스트 자체의 타임아웃이 빠듯한 설계 결함이다.
  (병렬 에이전트의 DB 동시 쓰기가 경합을 키웠을 가능성도 있으나, 리스너가 없는
  상태의 재실행에서도 동일하게 실패하므로 코드/테스트 문제로 본다.)
- 나머지 13개는 통과: MCP 응답 파싱(plain JSON-RPC/SSE/에러), 클라우드 클라이언트의
  문서화된 파라미터(`memory_add`는 `text`+`agent_id`+`metadata`, `memory_promote`는
  `memory_ids` 리스트), context_search 버킷 정규화, 대화 역할 매핑, 모의 클라우드
  전체 플로우, Auditor 아티팩트 작성, 패러프레이즈 티켓 재사용, 메트릭 비율.

### 1.2 CLI 데모 (`python3 -m app.demo`, fresh DB)

2회 모두 동일하게 재현됐다 (v0.1, v0.2 각 1회):

```
T-101: resolved, reused=None,  baseline=244  meko=115  (런북 기반 해결 → 승격)
T-102: resolved, reused=<id>,  baseline=333  meko=207  (T-101 집단 메모리 재사용)
Metrics: tokens_baseline=577, tokens_meko=322, saved=255, token_reduction_pct=44.2
공유 메모리 1건 (중복 승격 없음), 트레이스 6건
```

**"44.2% 절감" 주장은 산술적으로 재현된다.** 단, 아래 1.3의 한계를 함께 봐야 한다.

### 1.3 토큰 44.2% 주장 — 측정 방법 검증

- 측정 방법: `~4자 = 1토큰` 길이 추정치 (`app/tokens.py`). 실제 LLM 과금 토큰이
  아니며, README/RESEARCH/benchmark docstring에 그 점이 명시돼 있다. 과장 없이
  "추정치"라고 밝힌 점은 평가한다.
- 베이스라인 정의: 런북 전체 + **그 시점의 모든 공유 메모리**를 프롬프트에 stuffing.
  Meko 측: 상위 2개 메모리 + 2개 KB 슬라이스만 전송. 정의 자체는 합리적이나,
  베이스라인이 공유 메모리 축적과 함께 커지도록 설계돼 있어 절감률이 시간에 따라
  부풀려지는 구조다.
- 교차 검증: 단어 기반 추정기(1단어 ≈ 1.33토큰)로 같은 텍스트를 재계산하면 런북
  197 vs 205토큰(4% 차이), 티켓 문장 40 vs 39, 31 vs 35로 두 추정기가 방향과
  규모에서 일치한다. 헤드라인이 특정 셈법의 인공물은 아니다.
- **그러나 헤드라인은 상태 의존적이다.** 같은 DB로 데모를 두 번째 실행하면
  670 → 456, **31.9%**로 떨어진다. T-101이 자기 자신의 승격 메모리를 재사용해
  "처음엔 배우고, 두 번째엔 재사용"이라는 데모 스토리가 깨진다
  (`reuse_rate 100%`, T-101의 `reused_memory_id`가 자기 티켓을 가리킴).
- **재사용이 토큰을 줄인다는 스토리는 절반만 맞다.** T-102의 meko 토큰(207)은
  T-101(115)보다 크다. 승격된 메모리가 런북 전문을 통째로 내장하고 있어 재사용
  슬라이스 자체가 길기 때문이다. 절감은 베이스라인도 함께 커져서 유지될 뿐이다.
- **벤치마크(신규, v0.2)가 더 강한 수치를 낸다.** `python3 -m app.benchmark`
  (fresh DB, 직접 실행): Phase A(T-101..T-105) 1771 → 593 (**-66.5%**),
  전체(A + 반복 10건) 7131 → 2883 (**-59.6%**), 단어 추정기 교차 검증 -64.0%,
  15/15 해결, 재사용 11건(73.3%), 공유 메모리 4건 중복 없음. 반복 티켓은
  baseline 536 → meko 229로 고정돼 스케일링 논증을 보여준다. 즉 44.2%는
  2개 티켓짜리 데모 수치이고, 정식 측정치는 벤치마크 쪽이다. 제출 문서에는
  벤치마크 수치를 쓰고 44.2%만 내세우지 말 것. 단, 벤치마크의 단어 추정기는
  최종 datapack 상태 기준으로만 계산된다고 코드가 스스로 밝히고 있다.
- **실제 Meko/LLM 사용량과는 아직 비교된 바 없다.** 클라우드 재측정은 Park의
  계정·키가 필요해 미수행 상태다. Track 08의 실측 요구조건은 아직 충족되지 않았다.

### 1.4 웹 서버

- v0.1 서버: 기동·`GET /` 200·`/api/metrics`·`/api/memory`·`POST /api/handle`
  (T-103 해결)·오류 처리(미지 티켓 400, 미지 경로 404) 모두 정상 동작 확인.
  단, 두 가지 결함이 있었다: (1) 출하된 `data/recalldesk.db`에 이미 T-101
  메모리가 들어 있어, 심사위원이 서버를 켜고 T-101을 먼저 누르면 "T-101의
  메모리를 재사용"해 데모 스토리가 첫 클릭부터 깨진다. (2) 티켓 기록은
  인메모리라 재시작하면 메트릭이 0으로 초기화되는 반면 메모리/트레이스는 DB에
  남아 상태가 어긋난다.
- **v0.2 서버는 위 문제를 정면으로 고쳤다** (코드+단독 기동 확인): `/api/status`
  (모드·백엔드·버전 0.2), `/api/knowledge`, `/api/artifacts`, `/api/handle-all`,
  커스텀 티켓 접수(`subject`+`body`), **`/api/reset`(로컬 전용, DB 파일 재생성)**,
  스레드 LOCK, 예외 시 500 JSON. 단독 기동에서 `/api/handle-all` 200 응답을
  확인했다. `/api/reset` 자체는 HTTP로 직접 실행해보지 못했다
  (`test_server_api`가 그 전에 타임아웃돼서 도달하지 못함) — 코드로만 확인.
- v0.2 UI: 모드 배지를 "Local mode · datapack recalldesk (not Meko — set
  MEKO_MODE=cloud with a key)"라고 솔직히 표시, 메트릭 카드, 티켓별 토큰 막대
  그래프, 메모리·트레이스·아티팩트 섹션, 커스텀 티켓 입력, Reset 버튼.
  기능적으로 충실한 편이다.
- **시드 중복 버그 (v0.2에도 남아 있음, 직접 확인):** `seed()`는
  `knowledgebase_search("login", limit=1)`이 비어 있을 때만 런북을 넣는데,
  검색 임계값이 ≥2단어 겹침이라 한 단어 "login"은 절대 매칭되지 않는다.
  결과: 새 `RecallDesk` 인스턴스마다 런북 4건이 중복 삽입된다. 실측 —
  데모용 temp DB에서 2회 실행 후 knowledge 행 8개(정상 4개), 서버 기동
  1회+핸들 1회 후 8→12개. `context_search`가 2개로 캡을 걸어 두어 체감
  피해는 작지만, DB가 계속 부풀고 심사위원이 DB를 열어보면 바로 보인다.
  `/api/reset`이 우회책은 되지만 근본 수정이 아니다.

### 1.5 실제 Meko Cloud 연동 — 미검증 (가장 큰 약점)

- 계정·API 키·datapack이 없어 **클라우드 모드를 단 한 번도 실행해보지 못했다.**
  평가자는 네트워크 호출을 하지 않았다 (키도 없고, 가짜 키로 호출하는 것은
  의미가 없다). 따라서 v0.2 클라우드 클라이언트의 정확성은 코드·모의 테스트
  수준에서만 평가했다.
- 코드 수준에서는 v0.2가 v0.1의 결함을 스스로 인정하고 고쳤다
  (v0.1은 `content`/`kind` 파라미터 오류, 인터페이스 대부분 누락으로 클라우드
  모드에서 조용히 성능이 저하됐다고 docstring에 기록). v0.2는 전체 인터페이스
  패리티를 구현했다: `memory_add(text, agent_id, metadata)`,
  `memory_promote(memory_ids=[...])`, `memory_get_all(promoted=...)`,
  `context_search` 버킷 분리(memory/knowledge_base/conversation),
  `knowledgebase_upload_document` presigned 업로드, artifact base64/SHA-256,
  `track_token_usage`, SSE 언랩, 무료 티어 한도 에러 표면화.
- 공식 문서와 교차 확인 (Meko MCP reference, `docs.mekodata.ai/reference/mcp-server/`,
  검색 결과 기준): 도구명(`memory_add/search/promote/get_all`,
  `context_search`, `knowledgebase_search/upload_document`, `artifact_put/get`,
  `conversation_create/add_message`, `track_token_usage`, `datapack_list`),
  context_search의 3개 버킷 + `match_quality`/`agent_hint`,
  무료 티어 한도(context search 1,000회 1회성 등), `memory_promote`의 단방향성이
  모두 v0.2 코드의 주장과 일치한다. **단, 파라미터 필드명(`text`, `agent_id`,
  `metadata` 키 등)은 프로젝트 자체의 모의 테스트가 주장하는 것일 뿐, 공식
  스키마와 대조해 독립 검증하지는 못했다.** 라이브 클라우드 실행이 유일한
  확실한 검증이다.
- 코드가 솔직하게 밝힌 한계: Meko에 "트레이스 목록" MCP 도구가 없어 클라우드
  모드의 트레이스는 로컬 미러이며 포털이 정본이다. 이 점은 문서화돼 있다.
- 결론: **"Use of Meko 30%"의 핵심이 로컬 SQLite 키워드 검색 스탠드인 + 모의
  테스트에 머물러 있다.** 심사위원이 실제로 보는 것은 Meko의 하이브리드 검색이
  아니라 키워드 겹침(≥3단어)이다. 룰 기반 Resolver에 LLM이 전혀 없다.
  (의도된 설계라고 코드에 명시돼 있고, 테스트 결정성을 위한 선택이지만,
  해커톤 심사 관점에서는 "에이전트"의 실체가 얇아 보인다.)

### 1.6 README / 문서 — 심사위원이 따라할 수 있는가

- README의 로컬 실행 경로(`python3 -m app.demo`, `python3 -m app.server`,
  `python3 tests/test_recall.py`)는 실제로 동작한다. 클라우드 모드 절차도
  명확하고, "키는 절대 커밋하지 말 것", "키 없으면 클라우드 모드 거부, 조용히
  로컬로 폴백하지 않음"이 명시돼 있다.
- **문서와 코드가 어긋나 있다 (v0.2 드리프트):** README 레이아웃 표에
  `tokens.py`, `benchmark.py`가 없고, `/api/reset`·`/api/status`·
  `handle-all`·커스텀 티켓·벤치마크에 대한 언급이 없다. `docs/ARCHITECTURE.md`는
  v0.1 시점 그대로라 artifact를 "next step"이라고 적고 있다 (v0.2에서 이미
  구현됨). README의 "All 5 context layers used" 주장은 v0.2에서야 사실이 됐다
  (아티팩트 사용 시작). 심사위원이 README만 읽으면 v0.2의 개선을 알 수 없다.
- `requirements.txt`·`pyproject`·버전 고정이 없다. 다행히 stdlib 전용이라
  설치 리스크는 낮다.
- RESEARCH.md는 공식 규칙·심사 기준·Park 단계·미확인 사항을 성실히 정리했다.
  HackerEarth 개최(Devpost 아님) 정정, 마감 환산, 상금 배분, 트랙 선택 근거가
  검증 가능하게 적혀 있다. 제출 요건(5분 미만 데모 영상, 공개 GitHub 레포)이
  정확히 정리돼 있다.

## 2. AI-slop 검사

- **진부한 카피·과장 문구 없음.** UI 카피는 건조하고 기능적이다
  ("agents that remember" 정도가 전부). "revolutionary", "game-changing"류의
  표현이 없다.
- **모의 데이터 포장 없음 — 오히려 모범적이다.** `knowledge.py` docstring에
  "No real customer data", README에 로컬 모드는 "NOT Meko — it exists so the
  demo works before Park creates a Meko account", UI 배지에 "not Meko"가
  그대로 노출된다. 합성 티켓 5건·런북 4건이라는 규모도 숨기지 않았다.
- **주의할 점 1:** 토큰 수치는 추정치임이 코드·문서에 명시돼 있으나, 심사
  제출물에서 "44.2%"만 따로 인용되면 실측으로 오해받기 쉽다. 벤치마크 수치와
  함께 "추정치, 클라우드 재측정 예정"이라는 단서를 같은 문장에 붙여야 한다.
- **주의할 점 2:** Meko 공식 발표 수치(93% 토큰 감소 등)를 본 프로젝트 수치와
  혼동하지 말라는 경고가 RESEARCH.md에 있다. 잘한 부분이다.
- **주의할 점 3:** `README.md`의 "why this wins points" 섹션은 자기 PR이라
  심사위원에게는 다소 뻔뻔하게 읽힐 수 있다. 사실 서술로 바꾸는 것이 낫다.

## 3. 제출 준비 상태

| 제출 요건 (공식) | 상태 |
|---|---|
| 데모 영상 (<5분, 필수) | ❌ 없음. 스크립트 초안은 RESEARCH.md §4 스토리뿐 |
| GitHub 공개 레포 (필수) | ❌ 없음. **git 저장소 자체가 없다** (`git status` 실패). 코드만 로컬 폴더에 있음 |
| 문서 (권장: 아키텍처, Meko 사용법, 토큰 지표) | △ README + ARCHITECTURE.md + RESEARCH.md + 벤치마크 코드 있음. 단 v0.2 드리프트 있음 (1.6 참조) |
| 라이브 링크 / 배포 | ❌ 없음 (로컬 서버만) |
| HackerEarth 등록 | ❌ Park 대기 (미수행) |
| Meko 계정·datapack·API 키 | ❌ Park 대기 (미수행) — 클라우드 실측 불가 |
| Final Demo Day 준비 | 해당 없음 (결선 진출 시) |

**현 스냅샷으로는 제출 자체가 불가능하다.** 마감까지 약 5주 남아 회복 가능하지만,
제출 준비도는 평가 항목 중 가장 낮다.

## 4. 공식 심사 기준별 점수 (0–10)

| 기준 (비중) | 점수 | 근거 1줄 |
|---|---|---|
| Use of Meko (30%) | **6** | 도구 수준 패리티·공식 문서와 일치하나, 실제 Meko 실행은 0회이고 심사위원이 보는 것은 SQLite 키워드 검색 |
| Impact & usefulness (25%) | **7** | "같은 티켓 두 번 풀지 않기"는 실제 문제이고 벤치마크가 스케일링을 숫자로 보여주나, 시드 데이터가 5건으로 얇음 |
| Technical execution (20%) | **7** | 데모·서버·벤치마크 동작, 테스트 대부분 통과이나 Phase 2 서버 테스트 타임아웃 재현 + 시드 중복 버그 |
| Innovation (15%) | **6** | Auditor 게이트·중복 승격 방지·아티팩트는 진짜 차별점이나, 트랙 02 개념 자체는 가장 뻔한 아이디어이고 Resolver는 키워드 조회 |
| Presentation (10%) | **7** | UI가 메모리·트레이스·메트릭을 잘 보여주고 문서가 성실하나, 데모 영상이 없고 README가 v0.2를 반영하지 못함 |

가중 합계: 0.3×6 + 0.25×7 + 0.2×7 + 0.15×6 + 0.1×7 = **6.55 / 10**

## 5. 스코어카드 (과제 지정 6개 항목, 각 10점 만점)

| 항목 | 점수 | 근거 1줄 |
|---|---|---|
| 실행 가능성 | **8** | 테스트 5/5, 데모 44.2% 2회 재현, 벤치마크 59.6%, 서버 동작. 단 Phase 2 서버 테스트 타임아웃(2회 재현), pytest 미설치 |
| 완성도 | **7** | 아티팩트·커스텀 티켓·리셋·벤치마크까지 갖춘 루프이나 LLM 없음, 클라우드 미실행, 시드 중복 버그, 티켓 휘발성 |
| 심사 기준 부합 | **7** | Meko 도구 패리티는 공식 문서와 일치하나 실측 Meko가 없고, 토큰 트랙이 추정치에 의존 |
| UX / 이해 용이성 | **8** | v0.2 UI(모드 배지·토큰 막대·아티팩트·리셋)가 솔직하고 이해하기 쉬움. 단 영문 전용, README v0.2 미반영 |
| 독창성 | **6** | Auditor 게이트와 벤치마크 설계는 좋으나 핵심 아이디어는 트랙의 가장 뻔한 풀이 |
| 제출 준비도 | **2** | 공개 레포·데모 영상·라이브 링크·등록·Meko 계정 모두 없음. 코드만 있음 |

**총점: 38 / 60**

## 6. 수상 가능성: 3 / 10

- 현 스냅샷 기준 3점. 제출 자체가 불가능한 상태이고, 등록자 약 2.2K 규모의
  대회에서 "실제 Meko 사용"이라는 30%짜리 기준을 스탠드인으로만 보여주는
  상태로는 입상이 어렵다.
- 단, 잠재력은 있다. Park이 계정·레포·영상 3가지만 끝내고 클라우드 실측이
  벤치마크(59.6%)와 비슷한 수치를 내면 4–5점까지 올라갈 수 있다. 반대로
  클라우드 실측이 안 되면, 아무리 로컬이 좋아도 Meko 기준에서 깎인다.
- 특별상(Best use of shared memory $1,000)이 현실적인 노림수다. 대상($4,000)은
  LLM 추론층 + 실제 Meko 데모가 붙지 않는 한 어렵다고 본다.

## 7. 상위 3개 개선점 (우선순위 순)

1. **실제 Meko 클라우드 실행 + 실측 재측정 (Park 단계, 최우선).**
   HackerEarth 등록, Meko 계정·datapack·API 키 발급 후 `MEKO_MODE=cloud`로
   데모·벤치마크를 돌리고 `track_token_usage`로 실제 모델 사용량을 기록할 것.
   지금의 30% 기준은 전부 "언젠가 Meko를 쓸 코드"에 기대고 있다. 파라미터
   필드명도 라이브 실행으로만 검증된다. 이것이 안 되면 제출 문서에서 토큰
   수치를 전면에 내세우지 말 것.
2. **테스트를 녹색으로 만들고 시드 중복 버그를 고칠 것.**
   `test_phase2.py`는 13/14 + 타임아웃 2회 재현 상태로 두지 말 것.
   `/api/handle-all`이 4초 가까이 걸리는 원인을 확인하고(잦은 SQLite 커밋
   의심), 테스트의 5초 타임아웃을 여유 있게 바꾸거나 서버 응답을 나눌 것.
   `seed()`의 존재 검사는 `knowledgebase_search("login")` 대신 중복 방지가
   확실한 방법(예: 제목 기준 조회 또는 `list` 후 비교)으로 바꿀 것.
   `pytest`가 없으면 README에서 `python3 tests/test_recall.py`를 1순위로
   안내할 것.
3. **제출물 3종 + 문서 v0.2 동기화.**
   공개 GitHub 레포 생성·푸시, 5분 미만 데모 영상(T-101 학습 → T-102 재사용 →
   메트릭·트레이스 화면), HackerEarth 제출. 동시에 README·ARCHITECTURE.md를
   v0.2에 맞게 고칠 것(benchmark, `/api/reset`, 클라우드 패리티 수정 내역,
   아티팩트 "next step" 문구 삭제). 심사위원이 처음 읽는 문서가 낡아 있으면
   코드의 개선이 보이지 않는다.

## 8. 기타 관찰 (사소한 것들)

- T-104(청구) 티켓의 meko 토큰이 43으로 유난히 작다 — 관련 슬라이스 1개만
  매칭된 결과로 보이며, 벤치마크 Phase A 수치에 영향을 준다. 이상은 아니나
  제출 문서에서 티켓별 편차를 언급하면 신뢰도가 올라간다.
- 서버 재시작 시 티켓 기록이 휘발되는 문제: `/api/reset`이 생겼지만,
  재시작 후에도 DB의 메모리·트레이스와 메트릭이 어긋나는 구조는 그대로다.
  서버 기동 시 DB의 기존 티켓을 복원하거나, 메트릭을 DB 기준으로 계산하는
  편이 낫다.
- `benchmark.py`는 `--db` 경로가 이미 존재하면 삭제한다. 실수로 프로젝트
  DB 경로를 주면 데이터가 날아가니, 기본값(temp DB) 사용을 문서에 못 박는
  것이 안전하다.
- `test_phase2.py`의 서버 테스트는 고정 포트 18099를 쓰고, 실행 시 실제
  `data/recalldesk.db`를 건드린 뒤 `/api/reset`으로 삭제한다. 테스트 격리가
  안 돼 있어 병렬 실행·심사위원 실행 환경에서 간섭이 생길 수 있다.

## 9. 평가 방법 요약 (재현용)

```bash
cd ~/workspace/hackathons/contextcon
python3 tests/test_recall.py            # 5/5 통과 (2회)
python3 tests/test_phase2.py            # 13/14, test_server_api 타임아웃 (2회)
python3 -m pytest tests/ -q             # No module named pytest
RECALLDESK_DB=/tmp/eval2-demo.db python3 -m app.demo   # 577 -> 322, 44.2% (fresh DB)
RECALLDESK_DB=/tmp/eval2-demo.db python3 -m app.demo   # 670 -> 456, 31.9% (재실행)
python3 -m app.benchmark --db /tmp/eval-bench.db --json /tmp/eval-bench.json
# Phase A -66.5%, 전체 -59.6%, 단어 추정기 -64.0%, 15/15 해결
PORT=18097 python3 -m app.server        # /api/handle-all 200, 3.8초
```

- 평가 중 생성된 임시 파일은 `/tmp`에만 두었다 (`/tmp/eval-*.db`,
  `/tmp/eval-*.log`, `/tmp/eval-bench.json`). 프로젝트 코드는 수정하지 않았다.
- `data/recalldesk.db`는 평가자의 서버 기동으로 오염된 뒤 md5 검증 복원을
  2회 했으나, 병렬 개발 작업이 이후 다시 변경했으므로 최종 상태는 그대로 두었다.
- 클라우드 모드는 키가 없어 실행하지 않았다. 모의 테스트 + 공식 문서 대조로만
  평가했다.
