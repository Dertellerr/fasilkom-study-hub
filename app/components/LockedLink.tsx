"use client";

import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import { loginHref } from "../auth";
import { useAuth } from "./AuthProvider";

export default function LockedLink({
  href,
  locked = true,
  className,
  style,
  children,
}: {
  href: string;
  locked?: boolean;
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
}) {
  const { user } = useAuth();
  const target = locked && !user ? loginHref(href) : href;

  return (
    <Link href={target} className={className} style={style}>
      {children}
    </Link>
  );
}
