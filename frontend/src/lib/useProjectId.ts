"use client";

import { useEffect, useState } from "react";

export function useProjectId(): number {
  const [pid, setPid] = useState<number>(1);

  useEffect(() => {
    const sync = () => {
      const saved = window.localStorage.getItem("engiai3_project_id");
      if (saved) setPid(Number(saved));
    };
    const raf = window.requestAnimationFrame(sync);
    const handler = (e: Event) => {
      const custom = e as CustomEvent<string>;
      if (custom.detail) setPid(Number(custom.detail));
    };
    window.addEventListener("engiai3-project-changed", handler);
    return () => {
      window.cancelAnimationFrame(raf);
      window.removeEventListener("engiai3-project-changed", handler);
    };
  }, []);

  return pid;
}
