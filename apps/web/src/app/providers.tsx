"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api/client";
import { keys } from "@/lib/hooks/queries";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => {
    /**
     * 쓰는 중에 세션이 끝나면(401) 내 정보를 비운다. 그러면 로그인한 사람만 들어오는 화면(layout)이
     * 로그인 화면으로 보낸다. 오류 상자만 남아 사용자가 갇히지 않게 한다.
     */
    const onError = (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) qc.setQueryData(keys.me, null);
    };
    const qc: QueryClient = new QueryClient({
      queryCache: new QueryCache({ onError }),
      mutationCache: new MutationCache({ onError }),
      defaultOptions: {
        queries: { staleTime: 20_000, retry: (count, err) => count < 1 && !(err as { status?: number })?.status },
      },
    });
    return qc;
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
