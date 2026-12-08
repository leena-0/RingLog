"use client";

import { useState, type FormEvent } from "react";
import { FormError, fieldClass, messageOf } from "@/components/auth/AuthShell";
import type { Department } from "@/lib/api/types";
import { useDepartmentActions, useDepartments } from "@/lib/hooks/queries";

/**
 * 부서 추가·이름 바꾸기 (관리자). 새 회사는 부서가 없어 아무도 가입을 마칠 수 없으므로
 * 첫 관리자는 가입 화면에서 이것으로 부서부터 만든다. 영문 코드는 서버가 만든다.
 */
export function DepartmentManager({ compact = false }: { compact?: boolean }) {
  const departments = useDepartments();
  const { create } = useDepartmentActions();
  const [name, setName] = useState("");

  const add = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    create.mutate(name.trim(), { onSuccess: () => setName("") });
  };

  return (
    <div className="flex flex-col gap-2">
      {!compact && (
        <ul className="flex flex-col gap-2">
          {departments.data?.map((d) => <DepartmentRow key={d.id} department={d} />)}
          {departments.data?.length === 0 && <li className="text-[14px] text-ink-soft">아직 부서가 없어요</li>}
        </ul>
      )}
      <form onSubmit={add} className="flex gap-2">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={50}
          placeholder="부서 이름 (예: 경영관리팀)"
          aria-label="새 부서 이름"
          className={fieldClass}
        />
        <button type="submit" className="candy candy-white shrink-0" disabled={!name.trim() || create.isPending}>
          {create.isPending ? "추가 중" : "부서 추가"}
        </button>
      </form>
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
