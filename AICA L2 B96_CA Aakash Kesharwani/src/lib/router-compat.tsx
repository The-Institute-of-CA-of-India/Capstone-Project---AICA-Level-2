// Thin adapter so the IndianExpert.com views can use a react-router-like API on top of TanStack Router.
// Paths are plain strings (e.g. `/expert/${id}`); TanStack resolves concrete pathnames at runtime.
import { forwardRef, useEffect, type AnchorHTMLAttributes, type ReactNode } from "react";
import {
  Link as TLink,
  Outlet as TOutlet,
  useLocation,
  useNavigate as useTNavigate,
  useParams as useTParams,
} from "@tanstack/react-router";

export const Outlet = TOutlet;

type LinkProps = Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href"> & { to: string; children?: ReactNode };

export const Link = forwardRef<HTMLAnchorElement, LinkProps>(function Link({ to, children, ...rest }, ref) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  return <TLink ref={ref} to={to as any} {...(rest as any)}>{children}</TLink>;
});

type NavLinkProps = Omit<LinkProps, "className" | "children"> & {
  className?: string | ((s: { isActive: boolean }) => string);
  children?: ReactNode | ((s: { isActive: boolean }) => ReactNode);
};

export function NavLink({ to, className, children, ...rest }: NavLinkProps) {
  const { pathname } = useLocation();
  const isActive = pathname === to || pathname.startsWith(`${to}/`);
  return (
    <Link to={to} className={typeof className === "function" ? className({ isActive }) : className} {...rest}>
      {typeof children === "function" ? children({ isActive }) : children}
    </Link>
  );
}

export function useNavigate() {
  const nav = useTNavigate();
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  return (to: string, opts?: { replace?: boolean }) => nav({ to: to as any, replace: opts?.replace ?? false });
}

export function useParams(): Record<string, string | undefined> {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  return useTParams({ strict: false }) as any;
}

export function Navigate({ to, replace }: { to: string; replace?: boolean }) {
  const nav = useNavigate();
  useEffect(() => { nav(to, { replace: replace ?? false }); }, [to, replace]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}
