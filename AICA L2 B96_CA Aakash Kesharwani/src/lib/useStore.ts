import { useEffect, useState } from "react";

/** Re-render whenever local storage data changes (same tab via custom event, other tabs via storage). */
export function useStoreVersion() {
  const [v, setV] = useState(0);
  useEffect(() => {
    const bump = () => setV((x) => x + 1);
    window.addEventListener("catalk:change", bump);
    window.addEventListener("storage", bump);
    return () => {
      window.removeEventListener("catalk:change", bump);
      window.removeEventListener("storage", bump);
    };
  }, []);
  return v;
}
