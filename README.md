# Ringtopia

![Ringtopia 로고](apps/web/public/ringtopia-logo-brown.png)

Ringtopia는 매일의 업무일지를 목표와 연결하고, 쌓인 작업을 건물과 나이테로 보여줍니다.

직원이 보낸 시간이 사라지지 않고, 자신의 성장과 기여를 확인할 수 있는 역사로 남습니다.


## 폴더 구조

```
Ringtopia/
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
├── deploy/                # 운영 배포 (compose, Caddy, .env.example, README)
├── docs/
└── docker-compose.yml     # 로컬에서 이미지로 띄워 보기
```

## 배포

`main`에 머지하면 CD가 이미지를 GHCR에 올리고, 설정해 두었다면 서버까지 배포합니다. 서버 준비, Slack 앱 설정, 첫 관리자 설정, 백업과 되돌리기는 [deploy/README.md](deploy/README.md)에 있습니다.
