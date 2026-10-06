import type { ReactNode } from "react";

/** Anchor that keeps the hash router as the single source of navigation. */
export function Link({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a className="link" href={href}>
      {children}
    </a>
  );
}
