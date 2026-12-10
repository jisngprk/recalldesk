# ContextCon: Remember Everything — Research + Build Report

- **조사일:** 2026-12-11 (KST)
- **상태:** 기초 조사 완료, 프로토타입 동작 검증 완료 (테스트 5/5, 서버 검증 완료)
- **우선순위:** 10개 동시 진행 해커톤 중 10위 / 2차(기간 여유) 대상
- **코드:** `~/workspace/hackathons/contextcon/` (본 파일 포함)

## 0. 정정 — Devpost 개최가 아니다

> **과제 지시문의 "Devpost 개최"는 사실과 다르다. 공식 개최 플랫폼은 HackerEarth이다.**
> 2차 출처(agenthustles 등)도 "Devpost 페이지에서 확인"이라는 문구를 쓰지만, 실제 공식
> 페이지는 HackerEarth이며 Devpost에는 ContextCon 페이지가 확인되지 않았다.
> 이후 모든 제출·등록은 HackerEarth 기준으로 진행해야 한다.

## 1. 검증된 사실 (공식 페이지 기준)

| 항목 | 내용 | 출처 |
|---|---|---|
| 정식명 | ContextCon: Remember Everything | HackerEarth 공식 페이지 |
| 주최 | YugabyteDB (Yugabyte) | 공식 페이지 "Hosted By - YugabyteDB" |
| 플랫폼 | **HackerEarth (Devpost 아님)** | https://www.hackerearth.com/lp/challenges/contextcon |
| 형식 | 완전 온라인 / 글로벌 가상 해커톤 | 공식 FAQ "fully virtual" |
| 등록 시작 | 2026-11-07 | 공식 타임라인 |
| **제출 마감** | **2027-01-17 23:59 PT (일요일) = 2027-01-18 월요일 16:59 KST** | 공식 타임라인 + 환산 검증 (`date -d`, PST=UTC-8, KST=UTC+9) |
| 심사 | 2027-01-18 ~ 01-24, Yugabyte 전문가 심사 | 공식 타임라인 |
| Final Demo Day | 날짜 미정 (TBD), 온라인 라이브 데모 | 공식 타임라인 |
| 수상 발표 | 2027-02 (날짜 미정) | 공식 타임라인 |
| 참가비 | 무료, Meko 무료 티어 제공 | 공식 FAQ |
| 팀 | 솔로 가능, 최대 4명. 솔로와 팀이 같은 상 경쟁 | 공식 FAQ / 상금 섹션 |
| 등록자 수 | 약 2.2K registrations (2026-12-10 크롤 기준) | HackerEarth 검색 결과 |
| 필수 기술 | **모든 프로젝트는 Meko를 context layer로 사용해야 함.** 모델·MCP 클라이언트는 자유 (Claude, Cursor, Codex 등) | 공식 FAQ |
| Meko란 | YugabyteDB 기반 컨텍스트 엔진. 하나의 MCP/REST 엔드포인트(`https://mcp.mekodata.ai/mcp`)로 메모리·지식·대화·트레이스·아티팩트를 공유. 프로젝트마다 **datapack**(격리된 컨텍스트 환경) 하나. 오픈소스 Apache 2.0 (github.com/yugabyte/meko), Meko Cloud 무료 티어 있음 | docs.mekodata.ai / 공식 페이지 |
| YugabyteDB | 오픈소스 분산 SQL DB. Meko 하부에서 SQL·Vector·Graph·Full-Text·RAG를 하나의 엔진으로 통합 | 공식 페이지 |

### 상금 배분 (총 $10,000, 5개 상, 모든 테마 공통)

| 상 | 금액 |
|---|---|
| Grand prize (Best overall build) | **$4,000** |
| Runner-up (2nd) | **$2,500** |
| Second runner-up (3rd) | **$1,500** |
| Best use of shared memory (특별상) | **$1,000** |
| People's choice (커뮤니티 투표) | **$1,000** |

상금 지급 방식(송금 수단, 세금, 분할 규정 등)은 공식 랜딩 페이지에 없음 — **미확인**.
HackerEarth의 일반 약관/상금 지급 절차를 제출 전에 Park이 직접 확인할 것.

### 주제 / 트랙 (8개 — 6개 도메인 + 2개 오픈, 1개 선택)

| # | 트랙 | 슬로건 / 핵심 |
|---|---|---|
| 01 | Coding agents and ADLC | One Memory, Every Coding Agent — 표준을 한 번 가르치면 모든 코딩 에이전트가 따름 |
| 02 | **Agentic support ★채택** | **Never Solve It Twice — 어제 한 에이전트가 고쳤으면 오늘 모든 에이전트가 앎** |
| 03 | Agentic fraud detection | Remember the Attacker — 계정 탈취 흔적을 에이전트 간 공유 |
| 04 | Agentic marketing | Campaigns That Know the Customer |
| 05 | Financial planning | The Planner That Remembers |
| 06 | Medical record management | Patient Context, Governed (합성 데이터 사용 전제, 실제 환자 데이터 금지) |
| 07 | Best auditability (오픈) | Show Your Work — "왜 그랬나"를 2분 안에 답할 것 |
| 08 | Token efficiency (오픈) | Do More With Fewer Tokens — 베이스라인 대비 실측 |

### 심사 기준 (가중치, 공식 페이지)

| 기준 | 비중 | 심사 포인트 |
|---|---|---|
| Use of Meko | **30%** | 컨텍스트 전 요소 사용(대화·메모리·학습·지식·아티팩트·의사결정 트레이스), datapack 내 Postgres 활용, 컨텍스트 공유·협업 |
| Impact & usefulness | **25%** | 실제 사용자의 실제 문제 해결 |
| Technical execution | **20%** | 동작 데모, 코드 품질, 아키텍처 |
| Innovation | **15%** | 멀티 에이전트 메모리·공유 컨텍스트에 대한 새로운 접근 |
| Presentation | **10%** | 명확한 데모 영상과 문서 |

### 제출 요건 (공식 체크리스트)

1. **Recorded demo — 5분 미만 영상 링크 (필수)**
2. **GitHub repository — 공개/오픈소스, 설치 방법 포함 (필수)**
3. **Documentation — 선택(권장):** 아키텍처, Meko 사용법, 측정한 토큰/관련성 지표

## 2. 참가 자격 — 한국 거주자

- **공식 FAQ 원문:** "Developers from anywhere in the world, aged 18 or older.
  Students, professionals and indie builders are all welcome."
- **결론: 한국 거주, 온라인 참가, 솔로, 면접 없음 — 모두 조건에 부합한다.**
  학생 전용이 아니고, 국적·거주지 제한이 공식 페이지에 명시돼 있지 않다.
- **미확인 (제출 전 Park 확인 필요):**
  - HackerEarth 약관상의 제재국/제한 국가 목록에 한국이 포함되는지 — 공식 랜딩
    페이지에는 목록이 없어 확인 불가. 다만 "anywhere in the world" 문구와
    2차 출처들의 "open worldwide" 정리가 일치하므로, 제한 가능성은 낮다고 판단.
  - 상금 수령 시 필요한 신원 확인·세금 서류·송금 수단 (PayPal/은행 송금 등).
  - Final Demo Day가 온라인 라이브인데 시간대가 PT 기준일 가능성 — 일정 TBD라 미확인.

## 3. Park이 직접 해야 할 단계 (에이전트는 절대 하지 않음)

> 계정 생성·등록·제출·결제는 에이전트가 하지 않았다. 아래는 Park 본인만 할 수 있는 일이다.

| # | 단계 | 방법 / 필요 정보 | 상태 |
|---|---|---|---|
| 1 | **HackerEarth 계정 생성 + ContextCon 등록** | https://www.hackerearth.com/lp/challenges/contextcon — 이름, 이메일, 회사(Company), LinkedIn 프로필, GitHub 프로필 필요. 등록 마감은 제출 마감과 동일(2027-01-17)이나, 가급적 즉시 등록 권장 | ☐ Park 대기 |
| 2 | **Meko Cloud 계정 생성 + datapack 생성** | https://cloud.mekodata.ai — 가입 후 기본 datapack 생성 (무료 티어). Free 플랜 datapack 최대 10개 (Meko 문서 기준) | ☐ Park 대기 |
| 3 | **Meko API 키 발급** | Meko Cloud Settings → API Keys (`mko_tkn_…`, 한 번만 표시). 키를 에이전트에 그대로 붙여넣지 말고, 환경변수 `MEKO_API_KEY`로만 전달할 것. 키가 있으면 `MEKO_MODE=cloud`로 실측 가능 | ☐ Park 대기 |
| 4 | **(선택) Discord 참가** | mekodata.ai/discord — 팀원 찾기, 기술 질문, 크레딧 추가 요청 채널 | ☐ 선택 |
| 5 | **GitHub 공개 레포 생성** | 제출용 공개 레포. 에이전트가 코드를 준비해 두었으나, Park 계정으로의 생성·푸시는 Park 단계 | ☐ Park 대기 (코드 준비 완료) |
| 6 | **데모 영상 녹화·업로드 (<5분)** | 에이전트가 스크립트 초안을 만들 수 있으나, 최종 녹화·업로드는 Park 확인 후 | ☐ 미착수 |
| 7 | **HackerEarth에 최종 제출** | 데모 영상 링크 + GitHub 레포 링크 + (권장) 문서 제출. 마감 **2027-01-18 16:59 KST** 엄수 | ☐ 미착수 |
| 8 | **(결선 진출 시) Final Demo Day 온라인 라이브 데모** | 날짜 TBD. 진출 시 Park이 직접(또는 에이전트 보조로) 발표 | ☐ 해당 시 |

결제·유료 플랜은 필요 없다 (무료 참가 + 무료 Meko 티어). Meko 크레딧이 부족하면
Discord 채널로 추가 요청이 가능하다고 2차 출처에 있으나, 공식 확인은 **미확인**.

## 4. 아이디어 — RecallDesk (채택)

### 선택: 트랙 02 Agentic Support (주) + 트랙 08 Token Efficiency (부, 실측)

**한 줄:** "어제 고친 걸 오늘 또 묻지 않는" 멀티 에이전트 고객지원 데스크.
세 에이전트(Triage → Resolver → Auditor)가 하나의 Meko datapack을 공유한다.

### 왜 이 트랙인가 (Park 강점과 심사 기준의 교집합)

- Park 강점(AI 에이전트·웹앱·자동화)과 정확히 일치. 의료(06)는 실제 데이터·
  규제 리스크가 있고, 금융(05)·사기탐지(03)는 도메인 전문성이 더 필요하다.
- 코딩 에이전트(01)는 참가자가 가장 몰릴 것으로 예상되는 트랙이라 차별화가 어렵다.
- 지원(02)은 "두 번째 같은 티켓"이라는 60초 데모 스토리가 명확하고, 공유 메모리의
  효과를 토큰·시간으로 **숫자로 증명**할 수 있어 08번 트랙과 자연스럽게 결합된다.
- 심사 30%인 "Use of Meko"를 가장 직접적으로 보여준다: 메모리 재사용이 곧 제품이다.

### 데모 스토리 (60초)

1. **T-101:** "2FA 코드가 맞는데 로그인 루프" — Triage가 `context_search`로
   런북을 찾고, Resolver가 시계 동기화(Clock skew) 해결책을 제시,
   Auditor가 검증된 수정안을 **집단 메모리로 승격(promote)**.
2. **T-102:** 다른 사용자의 같은 증상 — Triage가 이번엔 런북이 아니라
   **T-101의 집단 메모리**를 찾아 재사용. 토큰↓, 근거(출처 티켓) 명시.
3. **화면:** 공유 메모리 목록 + "왜 이렇게 답했나" 의사결정 트레이스 + 토큰 절감 지표.

### 차별화 포인트 (Innovation 15% 겨냥)

- **Auditor 게이트:** 검증된 수정안만 집단 메모리로 승격하고, 신뢰도(0.9)와
  출처 티켓을 함께 저장한다. 재사용한 건은 중복 승격하지 않는다.
  대부분의 메모리 데모가 빼먹는 "메모리 썩음(memory rot) 방지"를 설계에 넣었다.
- **측정 우선:** "기억한다"는 주장이 아니라 베이스라인(전체 컨텍스트 stuffing)
  대비 실측 토큰 절감률을 제시한다.

### 기각한 대안

- 코딩 에이전트용 공유 표준(01): Park 방식과 맞지만 경쟁 과밀 + Meko Kode라는
  공식 확장이 이미 있어 차별화 어려움.
- 사기탐지(03): 데모용 합성 공격 시나리오가 가능하나, 오탐 시연이 설득력이 약함.
- 의료 기록(06): 실제 데이터 사용 불가, 합성 데이터만으로는 임팩트 입증이 약함.

## 5. 개발 진척 (2026-12-11 기준)

**위치:** `~/workspace/hackathons/contextcon/` — README, 코드, 테스트, 문서 포함.

| 구성 | 상태 | 비고 |
|---|---|---|
| `app/meko_client.py` | ✅ 완료 | datapack 추상화. `LocalDatapack`(SQLite, 오프라인용) + `MekoCloudClient`(실제 MCP JSON-RPC, `https://mcp.mekodata.ai/mcp`). 도구명 Meko와 동일 |
| `app/agents.py` | ✅ 완료 | Triage → Resolver → Auditor 3에이전트, datapack 경유만으로 동작 |
| `app/knowledge.py` | ✅ 완료 | 런북 4건 + 합성 티켓 5건 (실제 고객 데이터 없음) |
| `app/demo.py` | ✅ 완료 | CLI 데모 T-101→T-102 |
| `app/server.py` + `app/static/index.html` | ✅ 완료 | stdlib 전용 웹 UI + JSON API (`/api/tickets`, `/api/memory`, `/api/traces`, `/api/metrics`, `/api/handle`) |
| `tests/test_recall.py` | ✅ **5/5 통과** | 재사용·승격·트레이스·토큰 절감·무관 티켓 오재사용 방지 |
| `docs/ARCHITECTURE.md` | ✅ 완료 | 아키텍처 + 심사 기준 매핑 + 리스크 |
| 실제 Meko Cloud 연동 | ⏳ **Park 대기** | 계정·API 키·datapack이 필요 (위 3번 표 참조). 키 없이 클라우드 모드 진입 불가 설계 |
| 공개 GitHub 레포 | ☐ 미착수 | Park 계정 필요 |
| 데모 영상 (<5분) | ☐ 미착수 | 스크립트 초안은 §4 스토리 참조 |
| HackerEarth 제출 | ☐ 미착수 | 마감 2027-01-18 16:59 KST |

### 검증된 실행 결과 (로컬 모드, 2026-12-11)

```
테스트: 43/43 통과 (5 Phase-1 + 18 Phase-2 + 8 Loop-2 + 12 Loop-3)
데모: T-101 resolved (재사용 없음, 런북 기반)
      T-102 resolved (T-101 집단 메모리 재사용)
      토큰 baseline 577 → Meko 228, 절감 349 (60.5% char; BPE 553 → 249, 55.0%)
      공유 메모리 1건 (중복 승격 없음), 트레이스 6건 (에이전트별 기록)
벤치마크 (fresh datapack, v0.4): Phase A 1,771 → 431 (-75.7% char, BPE -74.3%),
      A+B 7,131 → 2,031 (-71.5% char, 범위 67.9–71.5%),
      Phase C 다양성 2,725 → 572 (-79.0%), 패러프레이즈 4/4 재사용,
      범위 밖 티켓(T-305 다크모드 요청)은 에스컬레이션·재사용 없음
검색 정밀도 (fresh datapack, 라벨 11건, v0.4): precision@2 0.857,
      recall@2 1.0, 오재사용률 0.2 (R-404 부정문 잔존 1건),
      KB precision@2 0.6 — `docs/retrieval-v0.4.json`
서버: http://127.0.0.1:18084 — POST /api/handle, GET /api/metrics·/api/traces 정상
```

> 토큰 수치는 **추정치**이다. v0.3(Loop 2)부터는 티켓마다 3가지 추정기
> (문자 ~4자=1토큰, 단어 ~1.33토큰/단어, 실제 cl100k_base BPE — 선택적
> `tiktoken` 필요)로 세어 절감률을 **범위**로 보고한다 (v0.4 A+B 67.9–71.5%).
> 실제 Meko의 하이브리드 검색·실제 모델 사용량과는 다를 수 있으며,
> 클라우드 연동 후 재측정해야 한다. 로컬 검색은 TF 점수 + 제목/제목어
> 가드(v0.4 수정)이며, 검색 정밀도는 라벨 11건으로 측정했다
> (precision@2 0.857, recall@2 1.0, 오재사용률 0.2).
> Meko 공식 발표 수치(93% 토큰 감소 등)는 주최 측 파일럿 측정값으로, 본 프로젝트의
> 실측이 아니다 — 제출 문서에서 혼동하지 말 것.

### 개발 중 발견·수정한 결함 (루프 반영)

1. 무관한 티켓(청구)이 로그인 메모리를 재사용함 → 메모리 검색에 **최소 3단어
   겹침 임계값** 추가, 테스트로 고정.
2. 두 번째 티켓이 같은 수정안을 중복 승격함 → Auditor가 재사용 건은 승격
   건너뛰고 "already shared"로 트레이스에 기록.
3. 토큰 절감률이 미미했음 → `context_search`는 상위 2+2개 슬라이스만 전송,
   베이스라인은 런북+전체 공유 메모리 stuffing으로 정의 (44.2% 달성).
4. 웹 서버 스레드에서 SQLite 사용 시 `ProgrammingError` → `check_same_thread=False`로 수정 후 재검증.
5. (Loop 3) T-105 SSO 티켓이 2FA 런북에서 해결돼 **잘못된 수정안이 집단 메모리로 승격**됨 → 원인이 집합 겹침 2–2 동점 + 삽입 순서 선순위였음을 확인, TF(발생 횟수) 점수로 교체해 SSO 런북이 이기게 수정, 테스트로 고정. 같은 수정으로 가짜 2순위 슬라이스 전송이 사라져 벤치마크 절감률이 A+B 59.0% → 71.5%로 상승(베이스라인 동일).
6. (Loop 3) 적대적 유사 티켓 4건이 수정안 본문 단어만 공유하고도 메모리를 오재사용(4/4) → 메모리 검색에 원본 티켓 제목 겹침 ≥2 가드, 런북 검색에 제목어 가드 추가. 수정 후 오재사용 1/5(R-404 부정문 "not a password reset" — 키워드 검색의 한계로 문서에 잔존 결함으로 기록).

## 6. 남은 일정 (제안)

| 시기 | 할 일 |
|---|---|
| 즉시 (Park) | HackerEarth 등록 + Meko 계정·datapack·API 키 (3번 표 1–3) |
| 12월 중 | 클라우드 모드 실측 (실제 토큰·관련성 수치), 선택적 LLM 추론층 추가 |
| 1월 초 | 공개 GitHub 레포, README·문서 정리, 데모 영상 녹화 (<5분) |
| **2027-01-18 16:59 KST** | **HackerEarth 최종 제출 (엄수)** |
| 01-18 ~ 01-24 | 심사 (대기) / 결선 시 Final Demo Day 준비 |

## 7. 출처

- 공식 HackerEarth 페이지 (2026-12-10 크롤): https://www.hackerearth.com/lp/challenges/contextcon
- Meko 문서: https://docs.mekodata.ai/llms.txt, https://docs.mekodata.ai/concepts/datapacks/
- Meko 오픈소스: https://github.com/yugabyte/meko
- 2차 정리 (교차 확인용): https://blog.himanshu.men/blog/30-11-2026_contextcon-copy/,
  https://eventnews.in/events/contextcon-2027,
  https://www.agenthustles.com/h/build-ai-agents-that-share-memory-for-yugabyte-s-contextcon-hackathon-10-000-in-prizes-closes-17-jan/
- 마감 환산: `date -d '2027-01-17 23:59:00 PST'` → 2027-01-18 월요일 16:59 KST (검증 완료)

## 8. 미확인 사항 목록

- [ ] HackerEarth 약관상 제한 국가 목록 및 한국 상금 수령 절차·세금·송금 수단
- [ ] Final Demo Day 날짜·시간대, People's choice 투표 방식·기간
- [ ] Meko 무료 티어의 크레딧 한도 및 추가 요청 절차 (공식 확인 필요)
- [ ] 상금 5개 수상작 간 중복 수상 가능 여부 (예: 대상 + Best use of shared memory 동시 수상)
