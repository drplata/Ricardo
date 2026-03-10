"use client";

import { useState } from "react";
import { X, Sparkle, Gift } from "@phosphor-icons/react";

export function BetaBanner() {
  const [isVisible, setIsVisible] = useState(true);

  if (!isVisible) return null;

  return (
    <div className="relative gradient-deep-strategy text-white">
      <div className="max-w-7xl mx-auto px-4 py-3 sm:px-6 lg:px-8 pr-20">
        <div className="flex items-center justify-center gap-4 text-sm sm:text-base">
          <div className="flex items-center gap-2">
            <Sparkle weight="fill" className="w-5 h-5 animate-pulse text-yellow-200" />
            <span className="font-heading font-semibold">BETA</span>
          </div>
          
          <div className="hidden sm:block w-px h-5 bg-white/30" />
          
          <div className="flex items-center gap-2">
            <Gift weight="fill" className="w-5 h-5" />
            <span>
              Early Access: <strong className="text-yellow-200">80% OFF</strong> all plans!
            </span>
          </div>
          
          <div className="hidden md:block w-px h-5 bg-white/30" />
          
          <span className="hidden md:inline text-white/90">
            Use code <code className="bg-white/20 px-2 py-0.5 rounded font-mono font-bold">BETA80</code> at checkout
          </span>
        </div>
      </div>
      
      <button
        onClick={() => setIsVisible(false)}
        className="absolute right-14 top-1/2 -translate-y-1/2 p-1.5 rounded-full hover:bg-white/20 transition-colors"
        aria-label="Dismiss banner"
      >
        <X weight="bold" className="w-4 h-4" />
      </button>
    </div>
  );
}

export function BetaDisclaimer() {
  return (
    <div className="bg-accent border border-primary/20 rounded-card p-4 text-sm">
      <div className="flex items-start gap-3">
        <Sparkle weight="fill" className="w-5 h-5 text-primary mt-0.5 flex-shrink-0" />
        <div>
          <p className="font-heading font-semibold text-primary">
            Beta Version Disclaimer
          </p>
          <p className="mt-1 text-muted-foreground">
            This platform is currently in beta. Features may change, and you may encounter occasional issues. 
            Your feedback helps us improve! By using this service, you acknowledge that investment decisions 
            are your own responsibility.
          </p>
        </div>
      </div>
    </div>
  );
}
