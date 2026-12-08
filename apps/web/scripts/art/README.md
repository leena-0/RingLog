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
