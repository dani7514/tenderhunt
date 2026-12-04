import type { ReactNode } from "react";

import { Badge, daysLeft, formatDate, Icon } from "@/components/ui";
import type { Tender } from "@/lib/api";

const CATEGORY: Record<string, string> = {
  goods: "Goods",
  works: "Works",
  "consulting services": "Consulting",
  "non-consulting services": "Services",
};

/** One tender in a list, with optional badge and reason from the AI. */
export default function TenderItem({
  tender,
  now,
  badge,
  children,
}: {
  tender: Tender;
  now: number | null;
  badge?: ReactNode;
  children?: ReactNode;
}) {
  const left = daysLeft(tender.deadline, now);
  return (
    <li className="px-5 py-4 sm:px-6">
      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
        {badge}
        {tender.category && <Badge>{CATEGORY[tender.category] ?? tender.category}</Badge>}
        <span>{tender.notice_type}</span>
      </div>
      <a
        href={tender.url}
        target="_blank"
        rel="noreferrer"
        className="mt-1.5 flex items-start gap-1.5 font-medium text-slate-900 hover:text-emerald-800"
      >
        <span>{tender.title}</span>
        <Icon.External className="mt-1 h-3.5 w-3.5 shrink-0 text-slate-400" />
      </a>
      {children}
      <dl className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-500">
        {tender.buyer && (
          <div>
            <dt className="sr-only">Buyer</dt>
            <dd>{tender.buyer}</dd>
          </div>
        )}
        <div>
          <dt className="inline">Deadline: </dt>
          <dd className="inline font-medium text-slate-700">
            {formatDate(tender.deadline)}
            {tender.deadline_note && `, ${tender.deadline_note}`}
            {left && <span className="ml-1 font-normal text-slate-500">({left})</span>}
          </dd>
        </div>
        <div>
          <dt className="inline">Published: </dt>
          <dd className="inline">{formatDate(tender.published_on)}</dd>
        </div>
      </dl>
    </li>
  );
}
