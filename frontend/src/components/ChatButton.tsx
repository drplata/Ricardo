"use client";

import { useState, useEffect } from "react";
import { Chat } from "@phosphor-icons/react";

interface ChatButtonProps {
  onClick: () => void;
}

export function ChatButton({ onClick }: ChatButtonProps) {
  const [pulse, setPulse] = useState(true);

  // Disable the attention pulse after 5 seconds
  useEffect(() => {
    const timer = setTimeout(() => setPulse(false), 5_000);
    return () => clearTimeout(timer);
  }, []);

  return (
    <button
      onClick={onClick}
      className={`fixed bottom-20 right-6 lg:bottom-6 z-50 flex items-center justify-center w-14 h-14 rounded-full bg-primary hover:bg-secondary text-primary-foreground shadow-lg transition-all hover:scale-105 active:scale-95 ${
        pulse ? "animate-pulse" : ""
      }`}
      title="AI Assistant"
      aria-label="Open AI assistant"
    >
      <Chat size={26} weight="fill" />
    </button>
  );
}

export default ChatButton;
