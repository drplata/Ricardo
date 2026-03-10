"use client";

import Image from "next/image";
import Link from "next/link";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

interface LogoProps {
  size?: "sm" | "md" | "lg";
  showText?: boolean;
  className?: string;
}

const sizeMap = {
  sm: { icon: 32, text: "text-lg" },
  md: { icon: 40, text: "text-xl" },
  lg: { icon: 56, text: "text-2xl" },
};

export function Logo({ size = "md", showText = true, className = "" }: LogoProps) {
  const { icon, text } = sizeMap[size];
  const { resolvedTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  // Use purple logo for light mode, dark logo for dark mode
  const logoSrc = mounted && resolvedTheme === "dark" ? "/logo-purple.png" : "/logo-purple.png";

  return (
    <Link href="/" className={`flex items-center gap-3 ${className}`}>
      {/* Logo icon */}
      <div
        className="flex items-center justify-center"
        style={{ width: icon, height: icon }}
      >
        <Image
          src={logoSrc}
          alt="Strategy Investor"
          width={icon}
          height={icon}
          className="object-contain"
          priority
        />
      </div>
      
      {showText && (
        <span className={`font-heading font-bold text-foreground ${text}`}>
          Strategy<span className="text-primary">Investor</span>
        </span>
      )}
    </Link>
  );
}

export default Logo;
