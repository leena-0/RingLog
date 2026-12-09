"use client";

import { useState, type FormEvent, type KeyboardEvent } from "react";
import { FormError, fieldClass, messageOf } from "@/components/auth/AuthShell";
import type { Department } from "@/lib/api/types";
import { useDepartmentActions, useDepartments } from "@/lib/hooks/queries";

/**
 * 부서 추가·이름 바꾸기 (관리자). 새 회사는 부서가 없어 아무도 가입을 마칠 수 없으므로
 * 첫 관리자는 가입 화면에서 이것으로 부서부터 만든다. 영문 코드는 서버가 만든다.
 *
 * 추가 입력은 <form>이 아니다. 가입 화면은 이것을 가입 <form> 안에 넣는데, form 안의 form은
 * 브라우저가 바깥 form 제출로 처리해 부서 추가 요청이 나가지 않는다. (빈 '소속 부서' 검사에 막힘)
 */
export function DepartmentManager({ compact = false }: { compact?: boolean }) {
  const departments = useDepartments();
  const { create } = useDepartmentActions();
  const [name, setName] = useState("");

  const add = () => {
    if (!name.trim() || create.isPending) return;
    create.mutate(name.trim(), { onSuccess: () => setName("") });
  };

  // Enter로도 추가한다. 바깥 form이 제출되지 않게 막고, 한글 조합 중 Enter는 무시한다.
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter" || e.nativeEvent.isComposing) return;
    e.preventDefault();
    add();
  };

  return (
    <div className="flex flex-col gap-2">
      {!compact && (
        <ul className="flex flex-col gap-2">
          {departments.data?.map((d) => <DepartmentRow key={d.id} department={d} />)}
          {departments.data?.length === 0 && <li className="text-[14px] text-ink-soft">아직 부서가 없어요</li>}
        </ul>
      )}
      <div className="flex gap-2">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={onKeyDown}
          maxLength={50}
          placeholder="부서 이름 (예: 경영관리팀)"
          aria-label="새 부서 이름"
          className={fieldClass}
        />
        <button type="button" onClick={add} className="candy candy-white shrink-0" disabled={!name.trim() || create.isPending}>
          {create.isPending ? "추가 중" : "부서 추가"}
        </button>
      </div>
      <FormError message={create.error ? messageOf(create.error) : null} />
    </div>
  );
}

function DepartmentRow({ department }: { department: Department }) {
  const { rename } = useDepartmentActions();
  const [name, setName] = useState(department.name);
  const [error, setError] = useState<string | null>(null);
  const changed = name.trim() && name.trim() !== department.name;

  const save = (e: FormEvent) => {
    e.preventDefault();
    if (!changed) return;
    setError(null);
    rename.mutate({ id: department.id, name: name.trim() }, { onError: (err) => setError(messageOf(err)) });
  };

  return (
    <li>
      <form onSubmit={save} className="flex gap-2">
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={50} aria-label={`${department.name} 이름`} className={fieldClass} />
        <button type="submit" className="candy candy-white shrink-0" disabled={!changed || rename.isPending}>
          이름 저장
        </button>
      </form>
      <FormError message={error} />
    </li>
  );
}
