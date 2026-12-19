import { createContext, useContext, useMemo, type ReactNode } from "react";
import type { User } from "@/types";
import { currentUser, getBalance, setSession } from "./storage";
import { useStoreVersion } from "./useStore";

interface AuthCtx { user: User | null; balance: number; logout: () => void }
const Ctx = createContext<AuthCtx>({ user: null, balance: 0, logout: () => {} });
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const v = useStoreVersion();
  const value = useMemo<AuthCtx>(() => {
    const user = currentUser();
    return { user, balance: user?.role === "client" ? getBalance(user.id) : 0, logout: () => setSession(null) };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [v]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
