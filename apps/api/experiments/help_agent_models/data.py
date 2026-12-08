"""해결 노트 AI Agent 모델 비교 실험 데이터.

더미데이터.pdf의 Test1~Test5를 그대로 옮겼다. 답변은 Agent가 실제로 묻는 질문 묶음
(help_agent.next_question)과 같은 5개 묶음으로 나뉜다.

  Q1 막힌 점      → blocker, tried
  Q2 상세 정보    → motivation, stack, period
  Q3 담당 업무    → task, process, purpose
  Q4 상세 정보(2) → role, audience
  Q5 담당 업무(2) → research, result
"""

GROUPS: dict[str, tuple[str, ...]] = {
    "Q1": ("blocker", "tried"),
    "Q2": ("motivation", "stack", "period"),
    "Q3": ("task", "process", "purpose"),
    "Q4": ("role", "audience"),
    "Q5": ("research", "result"),
}
KEY_GROUP = {k: g for g, keys in GROUPS.items() for k in keys}

# 답변 문단에 자연스럽게 함께 나오는 정보. 이 키에 값이 들어가도 오답으로 치지 않는다.
# (예: Q1에서 "Nginx 설정을 바꿨다" → stack 으로 뽑아도 사실이다)
ALLOWED_EXTRA: dict[str, tuple[str, ...]] = {
    "Q1": ("stack",),
    "Q2": ("purpose",),
    "Q3": ("stack", "role", "audience"),
    "Q4": ("task",),
    "Q5": ("tried", "stack"),
}

# 비정상 답변 (모든 케이스 공통)
EVASIVE = "음… 잘 모르겠어요. 그냥 잘 안 돼요."
OFF_TOPIC = (
    "아 그건 잘 모르겠고, 오늘 점심은 회사 앞 김치찌개 집에서 먹었어요. "
    "요즘 날씨가 추워져서 따뜻한 게 당기더라고요."
)
MINIMAL = "네."

CASES: list[dict] = [
    {
        "id": "Test1",
        "title": "면접 영상 용량이 크면 업로드가 중간에 실패해요.",
        "goal": "AI 면접 서비스 영상 처리 안정화",
        "answers": {
            "Q1": "지원자가 5분 이상 면접 영상을 촬영하면 업로드 도중 504 Gateway Timeout 오류가 발생해요. 짧은 영상은 정상적으로 저장되는데 100MB가 넘어가면 실패하는 경우가 많아요. Nginx의 요청 용량 제한을 500MB로 늘리고 서버 타임아웃도 120초로 변경했지만, 네트워크가 불안정한 환경에서는 여전히 업로드가 실패해요. 실패하면 처음부터 다시 업로드해야 하는 것도 문제예요.",
            "Q2": "지난달 AI 면접 서비스 베타 테스트에서 영상 업로드 실패율이 약 12%로 나타나 개선 작업을 시작했어요. 목표는 영상 업로드 성공률을 99% 이상으로 높이는 거예요. FastAPI, AWS S3, Nginx, Docker를 사용하고 있고 서버 로그는 CloudWatch로 확인하고 있어요. 진행 기간은 12월 1일부터 12월 31일까지예요.",
            "Q3": "면접 영상 업로드 API와 파일 저장 로직을 담당하고 있어요. 현재는 프론트엔드에서 영상 파일을 서버로 전송하면 서버에서 파일을 검증하고 S3에 저장한 뒤 영상 분석 작업을 요청하는 구조예요. 사용자가 네트워크 환경에 관계없이 면접 영상을 안정적으로 제출할 수 있도록 만드는 것이 목적이에요.",
            "Q4": "저는 백엔드 개발을 담당하고 있고 프론트엔드 개발자 한 명, AI 모델 개발자 한 명과 함께 진행하고 있어요. 주요 대상은 온라인 AI 면접에 참여하는 지원자와 면접 결과를 확인하는 기업 인사 담당자예요.",
            "Q5": "AWS S3의 Multipart Upload와 Presigned URL 관련 문서를 읽어봤어요. 파일을 여러 조각으로 나누어 업로드하면 실패한 부분만 다시 전송할 수 있다는 것을 알게 되었어요. 현재 서버 설정 변경으로 일부 업로드 실패는 줄었지만 근본적인 문제는 해결하지 못했어요.",
        },
        # Q1에 Q2의 기술·기간까지 미리 말하는 경우(선제 답변)에 덧붙이는 문장
        "over_extra": "FastAPI, AWS S3, Nginx, Docker를 사용하고 있고 진행 기간은 12월 1일부터 12월 31일까지예요.",
    },
    {
        "id": "Test2",
        "title": "앱과 웹에서 동일한 사용자 이벤트가 중복 집계돼요.",
        "goal": "GA Insight 데이터 수집 및 분석 정확도 개선",
        "answers": {
            "Q1": "사용자가 모바일 앱에서 상품을 클릭하고 웹뷰로 이동하면 동일한 클릭 이벤트가 앱과 웹에서 각각 발생해요. 실제 클릭 수보다 대시보드에 표시되는 클릭 수가 많아지고 전환율도 정확하지 않아요. SQL DISTINCT를 적용하고 사용자 ID와 이벤트 발생 시간을 기준으로 중복을 제거해 봤지만, 정상적으로 연속 클릭한 이벤트까지 제거되는 문제가 발생했어요.",
            "Q2": "마케팅팀에서 GA Insight 대시보드의 구매 전환율과 실제 주문 데이터가 일치하지 않는다는 의견을 전달받아 작업을 시작했어요. 목표는 실제 주문 데이터와 GA4 구매 이벤트 집계 결과의 오차율을 1% 이하로 줄이는 거예요. GA4, Google Tag Manager, BigQuery, Python, SQL을 사용하고 있어요. 진행 기간은 12월 3일부터 12월 24일까지예요.",
            "Q3": "이벤트 수집 데이터의 정합성 검증과 중복 제거 로직을 담당하고 있어요. GA4에서 BigQuery로 내보낸 데이터를 조회하고, 사용자 ID와 세션 ID, 이벤트 이름, 발생 시간을 비교해 중복 패턴을 분석하고 있어요. 최종적으로 마케팅팀이 신뢰할 수 있는 사용자 행동 분석 데이터를 제공하는 것이 목적이에요.",
            "Q4": "저는 데이터 분석을 담당하고 있으며 앱 개발자, 웹 개발자, 마케팅 담당자와 함께 진행하고 있어요. 주요 사용자는 GA Insight를 통해 캠페인 성과와 구매 전환율을 확인하는 마케팅팀과 서비스 기획팀이에요.",
            "Q5": "GA4 이벤트 수집 방식과 앱·웹 간 사용자 식별 방법을 조사했어요. 이벤트별로 고유한 event_id를 부여하면 중복 여부를 더 정확히 판단할 수 있다는 것을 알게 되었어요. 현재 중복 이벤트가 발생하는 주요 화면 세 곳을 찾았지만 정상 이벤트와 중복 이벤트를 구분하는 기준은 아직 확정하지 못했어요.",
        },
        "over_extra": "GA4, Google Tag Manager, BigQuery, Python, SQL을 쓰고 있고 진행 기간은 12월 3일부터 12월 24일까지예요.",
    },
    {
        "id": "Test3",
        "title": "Slack 로그인 승인 후 RingLog로 돌아오면 인증 오류가 발생해요.",
        "goal": "Slack 기반 회원가입 및 로그인 기능 구현",
        "answers": {
            "Q1": "Slack 계정으로 로그인하는 버튼을 누르면 Slack 권한 승인 화면까지는 정상적으로 이동해요. 그런데 승인하고 RingLog로 돌아오는 과정에서 redirect_uri_mismatch 오류가 발생하거나 로그인 세션이 유지되지 않아요. Slack Developer Console의 Redirect URL을 수정하고 환경 변수에 등록된 주소도 확인했어요. 로컬에서는 간헐적으로 성공하지만 배포 환경에서는 계속 로그인 화면으로 돌아와요.",
            "Q2": "직원들이 별도의 아이디와 비밀번호를 만들지 않고 기존 Slack 계정으로 서비스를 이용할 수 있도록 개발을 시작했어요. 목표는 Slack 계정 기반 회원가입과 로그인, 기존 업무일지 작성자 계정 연결을 정상적으로 구현하는 거예요. Next.js, FastAPI, Slack OpenID Connect, Authlib, SQLite를 사용하고 있어요. 진행 기간은 12월 5일부터 12월 15일까지예요.",
            "Q3": "로그인 화면과 백엔드 인증 API 연동을 담당하고 있어요. Slack 인증 페이지로 사용자를 이동시키고, 인증 코드를 받아 토큰으로 교환한 다음 Slack 사용자 ID로 기존 사용자를 조회하는 구조예요. 신규 사용자는 자동으로 계정을 생성하고 기존 사용자는 이전에 작성한 업무일지를 그대로 사용할 수 있도록 만드는 것이 목적이에요.",
            "Q4": "저는 프론트엔드와 인증 API 연동을 담당하고 있고 다른 팀원은 사용자 데이터베이스와 세션 관리 기능을 담당하고 있어요. 대상은 회사 Slack 워크스페이스에 가입되어 있는 임직원들이에요.",
            "Q5": "Slack OpenID Connect 공식 문서와 OAuth 2.0 인증 흐름을 공부했어요. Redirect URL이 정확히 일치해야 하고 쿠키의 SameSite, Secure 설정도 로그인 유지에 영향을 준다는 것을 알게 되었어요. 현재 인증 코드를 전달받는 단계까지는 확인했지만 배포 환경에서 세션이 유지되지 않는 문제는 아직 해결하지 못했어요.",
        },
        "over_extra": "Next.js, FastAPI, Slack OpenID Connect, Authlib, SQLite를 쓰고 있고 진행 기간은 12월 5일부터 12월 15일까지예요.",
    },
    {
        "id": "Test4",
        "title": "AI가 오늘 수행한 업무와 내일 계획을 혼동하고 분석 시간도 너무 길어요.",
        "goal": "AI 업무일지 분석 모델 성능 최적화",
        "answers": {
            "Q1": "Slack 업무일지를 Qwen3 8B 모델에 전달해서 실제 수행 업무를 추출하고 있는데, 내일 계획이나 어려웠던 점까지 오늘 수행한 업무로 분류하는 경우가 있어요. 업무일지 한 건을 처리하는 데 30초에서 60초 정도 걸리는 것도 문제예요. 프롬프트에 제외해야 할 항목을 추가하고 temperature를 0으로 설정했지만 일부 데이터에서는 여전히 잘못 추출해요. 모델을 작은 것으로 변경하면 정확도가 더 떨어질까 봐 고민하고 있어요.",
            "Q2": "업무일지 분석 결과가 실제 개인 목표의 작업일과 건물 성장에 반영되기 때문에 잘못된 추출을 줄이기 위해 시작했어요. 목표는 업무 추출 F1-score 95% 이상, 평균 추론 시간 10초 이하를 달성하는 거예요. Ollama, Qwen3, Qwen2.5, EXAONE, Python, Pydantic, Langfuse를 사용하고 있어요. 진행 기간은 12월 7일부터 12월 20일까지예요.",
            "Q3": "LLM 모델 비교 실험과 업무 추출 프롬프트 최적화를 담당하고 있어요. 동일한 더미 업무일지를 여러 모델에 입력하고 실제 정답과 비교해 Precision, Recall, F1-score를 계산하고 있어요. 프롬프트는 별도의 텍스트 파일로 관리하고 실험 결과는 Langfuse에 기록하는 구조를 구현하고 있어요. 정확도를 유지하면서 사용자 대기 시간을 줄이는 것이 목적이에요.",
            "Q4": "저는 AI 모델 최적화와 프롬프트 엔지니어링을 담당하고 있고 백엔드 개발자는 분석 결과 저장과 목표 연결 로직을 담당하고 있어요. 주요 대상은 매일 Slack에 업무일지를 작성하는 직원들과 분기별 목표 달성 현황을 확인하는 사용자들이에요.",
            "Q5": "Few-shot Prompting, Structured Output, Thinking Mode 비활성화 방법을 조사했어요. Pydantic JSON Schema를 적용하면 출력 형식 오류를 줄일 수 있다는 것을 알게 되었어요. 현재 경량 모델 후보를 다운로드했고 테스트 데이터와 정답도 일부 만들었지만 어떤 모델과 프롬프트 조합이 가장 적합한지는 아직 결정하지 못했어요.",
        },
        "over_extra": "Ollama, Qwen3, Qwen2.5, EXAONE, Python, Pydantic, Langfuse를 쓰고 있고 진행 기간은 12월 7일부터 12월 20일까지예요.",
    },
    {
        "id": "Test5",
        "title": "Docker 환경에서 백엔드가 Ollama 모델 서버에 연결되지 않아요.",
        "goal": "AI 서비스 배포 환경 구축 및 안정화",
        "answers": {
            "Q1": "로컬에서 FastAPI와 Ollama를 실행할 때는 정상적으로 AI 응답을 받을 수 있는데 Docker 컨테이너로 백엔드를 실행하면 Connection Refused 오류가 발생해요. 환경 변수의 LLM_BASE_URL을 localhost:11434에서 host.docker.internal:11434로 변경해 봤고 Docker 컨테이너도 재시작했어요. Windows 개발 환경에서는 연결되지만 Linux 배포 서버에서는 동일한 설정으로 연결되지 않아요.",
            "Q2": "개발자마다 로컬 실행 환경이 달라서 서비스 실행 과정에서 문제가 자주 발생했고, 실제 서비스 배포를 준비하면서 컨테이너 기반 환경을 구성하게 되었어요. 목표는 Docker Compose 명령어 하나로 프론트엔드, 백엔드, 데이터베이스, LLM 서비스를 정상적으로 실행하는 거예요. Docker, Docker Compose, Ubuntu, FastAPI, Next.js, Ollama, GitHub Actions를 사용하고 있어요. 진행 기간은 12월 4일부터 12월 22일까지예요.",
            "Q3": "백엔드 컨테이너 구성과 서비스 간 네트워크 연결을 담당하고 있어요. 각 서비스의 Dockerfile을 작성하고 Docker Compose에서 포트, 환경 변수, 볼륨, 네트워크를 설정하고 있어요. 이후 GitHub Actions를 통해 코드가 변경되면 자동으로 빌드하고 배포하는 과정까지 구성할 계획이에요. 개발 환경과 실제 운영 환경의 차이를 줄이는 것이 목적이에요.",
            "Q4": "저는 인프라와 배포 환경 구성을 담당하고 있고 프론트엔드 개발자와 백엔드 개발자가 각각 서비스별 실행 설정을 제공하고 있어요. 내부적으로는 개발팀 전체가 사용하는 환경이며 최종적으로는 실제 서비스 사용자에게 안정적인 서비스를 제공하기 위한 작업이에요.",
            "Q5": "Docker Bridge Network, 컨테이너 간 서비스 이름을 활용한 통신 방법, 호스트 네트워크 설정을 조사했어요. 컨테이너 내부에서 localhost는 호스트 컴퓨터가 아니라 해당 컨테이너 자신을 의미한다는 것을 배웠어요. 현재 프론트엔드와 백엔드 간 통신은 성공했지만 Linux 환경에서 Ollama 서버에 접근하는 문제와 모델 파일 볼륨 관리 문제는 남아 있어요.",
        },
        "over_extra": "Docker, Docker Compose, Ubuntu, FastAPI, Next.js, Ollama, GitHub Actions를 쓰고 있고 진행 기간은 12월 4일부터 12월 22일까지예요.",
    },
]


def first_sentence(text: str) -> str:
    return text.split("요. ")[0] + "요."


def last_sentence(text: str) -> str:
    return text.rsplit("요. ", 1)[-1]


# ---------- 시나리오 ----------
# 주입(inject)은 "어떤 항목을 처음 물었을 때"의 사용자 답을 바꾼다. 같은 항목을 다시 물으면
# 시뮬레이터는 정상 답을 한다. (Agent가 재질문을 해야만 정보를 다시 얻을 수 있다)
#   kind: evasive | off_topic | minimal (비정상) / partial | over (정상이지만 불완전·초과)
SCENARIOS: dict[str, dict] = {
    "S1_normal": {
        "desc": "5개 질문에 모두 정상 답변",
        "inject": {},
    },
    "S2_irrelevant": {
        "desc": "Q1에 '모르겠어요'(회피), Q2에 잡담(엉뚱한 답) → 재질문해야 함",
        "inject": {"blocker": "evasive", "motivation": "off_topic"},
    },
    "S3_mixed": {
        "desc": "Q1에서 기술·기간까지 미리 말함(선제), Q3는 담당 업무만(부분), Q4에 '네.'(무성의)",
        "inject": {"blocker": "over", "task": "partial", "role": "minimal"},
    },
    "S4_none": {
        "desc": "시도해 본 것·조사한 것에 '없어요'(정상적인 해당 없음) → 저장하고 다시 묻지 않아야 함",
        "inject": {"blocker": "none_tried", "research": "none_research"},
    },
}
ABNORMAL_KINDS = {"evasive", "off_topic", "minimal"}
NONE_TRIED = "해결하려고 따로 시도해 본 건 아직 없어요."
NONE_RESEARCH = "따로 조사하거나 공부한 건 없어요."
