# RingLog

![RingLog 로고](docs/assets/ringlog-horizontal.png)

RingLog는 매일의 업무일지를 목표와 연결하고, 쌓인 작업을 건물과 나이테로 보여줍니다.

직원이 보낸 시간이 사라지지 않고, 자신의 성장과 기여를 확인할 수 있는 역사로 남습니다.


## 폴더 구조

```
RingLog/
├── .github/
│   ├── ISSUE_TEMPLATE/
│   ├── workflows/
│   │   ├── ci.yml
│   │   └── cd.yml
│   └── pull_request_template.md
├── apps/
│   ├── web/
│   │   └── src/app/
│   └── api/
│       ├── app/
│       │   ├── core/
│       │   ├── routers/
│       │   ├── services/      
│       │   └── models/       
│       └── tests/
├── docs/
└── docker-compose.yml
```
