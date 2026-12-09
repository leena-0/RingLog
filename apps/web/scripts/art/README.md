# 캐릭터 그림 만들기

마을 캐릭터는 **사람(모자 없음) + 옷 영역 + 사람별 모자** 세 가지 그림을 겹쳐 그린다.
결과는 `public/art/ringlog-v1/`에 저장되고, 앱 코드(`src/components/village/ArtSprite.tsx`)가 겹친다.

| 순서 | 스크립트 | 만드는 파일 |
|---|---|---|
| 1 | `python3 -I people.py <사람 원본.png>` | `people.png` — 모자 없는 4명(여자1·여자2·남자1·남자2) |
| 2 | `python3 -I cloth.py` | `people-cloth.png` — 옷 색을 입힐 영역 |
| 3 | `python3 -I hats.py <모자 원본.png>` | `hats-<사람>.png` — 사람마다 머리에 맞춘 모자 6종 |

- 원본 이미지는 투명 배경이어야 한다.
- 필요한 파이썬 패키지: `pillow`, `numpy`, `scipy`
- 사람 그림을 바꾸면 `cloth.py`의 옷 윤곽(`POLYS`)과 `hats.py`의 머리 위치(`HEAD`)를 다시 맞춰야 한다.
- 고른 모자가 곧 안전모라서 공사장 인부도 같은 모자를 쓴다.

## 방명록 게시판

`python3 -I guestbook.py <게시판 원본.png>` → `guestbook-board.webp`

- 원본은 회색 얼룩 바탕 위 게시판 그림(1024×1024). 바탕을 지우고 오른쪽 아래 생성기 반짝이 표시를 잔디로 덮는다.
- 다른 그림으로 바꾸면 `GAPS`(아치 밑·판 밑 틈), 반짝이 위치, 바깥 영역(`loose`)을 다시 맞춰야 한다.

## 로그인 입장 카드 틀

`python3 -I login-card.py <카드 원본.png>` → `login-card.webp` (941×847)

- 화면에서는 `globals.css`의 `.login-card::before`가 9칸 나누기(border-image)로 깐다. 위 279px·아래 223px은 그대로, 그 사이 띠(점선 23px × 15번)만 세로로 반복한다.
- 그림을 바꾸면 이 숫자들과 카드 안쪽 여백(`.login-card`의 padding)을 다시 맞춰야 한다.
