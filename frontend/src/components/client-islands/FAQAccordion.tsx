"use client";

import { useState } from "react";
import { CaretDown, CaretUp } from "@phosphor-icons/react";

export interface FAQItem {
  question: string;
  answer: string;
  category: string;
}

export function FAQAccordion({ item }: { item: FAQItem }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="border-b border-border last:border-0">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between py-4 text-left hover:text-primary transition-colors"
      >
        <span className="font-medium text-sm pr-4">{item.question}</span>
        {open ? (
          <CaretUp size={18} weight="bold" className="shrink-0 text-muted-foreground" />
        ) : (
          <CaretDown size={18} weight="bold" className="shrink-0 text-muted-foreground" />
        )}
      </button>
      {open && (
        <p className="text-sm text-muted-foreground pb-4 pr-8">{item.answer}</p>
      )}
    </div>
  );
}
