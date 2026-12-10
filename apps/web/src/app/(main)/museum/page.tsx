import { NotFoundScene } from "@/components/ui/NotFoundScene";

/**
 * 역사 박물관 (준비 중). 한 해의 나이테(Q1~Q4)가 다 차면 그해 마을이 이곳에 보관되고, 새해는 Q1부터 다시 시작한다.
 * 아직 만들지 않아서 없는 주소와 같은 공사장 화면을 보여 준다.
 */
export default function MuseumPage() {
  return (
    <main className="flex min-h-full flex-1 flex-col items-center justify-center">
      <NotFoundScene
        kicker="HISTORY MUSEUM · UNDER CONSTRUCTION"
        message={<>역사 박물관은 지금 짓고 있어요<br />한 해의 나이테가 다 차면 그해 마을이 이곳에 보관돼요</>}
      />
    </main>
  );
}
