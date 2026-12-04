"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import ProfileForm from "@/components/ProfileForm";
import TenderItem from "@/components/TenderItem";
import { Button, Card, ErrorNote, Icon, Spinner } from "@/components/ui";
import { api, type ProfileInput, type TenderPage } from "@/lib/api";
import { useNow } from "@/lib/now";
import { profileLink, saveProfile, useSavedProfiles } from "@/lib/saved";

const STEPS = [
  { title: "Describe your business", text: "What you sell or do, a few keywords, and where you work." },
  { title: "The AI reads new tenders", text: "Every few hours it checks new tenders and judges which really fit you." },
  { title: "Get them on Telegram", text: "Each fit arrives once, with the deadline and why it fits." },
];

function LatestTenders() {
  const [page, setPage] = useState<TenderPage | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const now = useNow();

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      api
        .tenders({ q: query.trim() || undefined, limit: 10 })
        .then((result) => !cancelled && (setPage(result), setError(null)))
        .catch((e: Error) => !cancelled && setError(e.message));
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query]);

  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-6">
        <div>
          <h2 className="font-semibold text-slate-900">Open tenders now</h2>
          <p className="text-sm text-slate-500">{page ? `${page.total} open, newest first` : "Loading…"}</p>
        </div>
        <label className="relative w-full sm:w-64">
          <span className="sr-only">Search tenders</span>
          <Icon.Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search, e.g. laptops"
            className="w-full rounded-lg border border-slate-300 py-2 pl-8 pr-3 text-sm focus:border-emerald-600 focus:outline-none"
          />
        </label>
      </div>
      {error && (
        <div className="p-5">
          <ErrorNote>{error}</ErrorNote>
        </div>
      )}
      {!page && !error && (
        <div className="flex justify-center p-8 text-slate-400">
          <Spinner className="h-5 w-5" />
        </div>
      )}
      {page && page.items.length === 0 && <p className="p-6 text-sm text-slate-500">No open tenders match that search.</p>}
      {page && page.items.length > 0 && (
        <ul className="divide-y divide-slate-100">
          {page.items.map((tender) => (
            <TenderItem key={tender.id} tender={tender} now={now} />
          ))}
        </ul>
      )}
    </Card>
  );
}

export default function Home() {
  const router = useRouter();
  const saved = useSavedProfiles();
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function create(input: ProfileInput) {
    setBusy(true);
    setError(null);
    api
      .createProfile(input)
      .then((created) => {
        saveProfile({ id: created.id, name: created.name, key: created.edit_token });
        router.push(profileLink(created.id, created.edit_token) + "&new=1");
      })
      .catch((e: Error) => {
        setError(e.message);
        setBusy(false);
      });
  }

  return (
    <div className="mx-auto w-full max-w-5xl space-y-8 px-4 py-10 sm:px-6">
      <section className="max-w-2xl">
        <h1 className="text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">
          Public tenders in Ethiopia that fit your business
        </h1>
        <p className="mt-3 text-lg text-slate-600">
          Describe your business once. TenderHunt reads new tenders for you, and sends the ones that fit on Telegram,
          each with the reason why.
        </p>
      </section>

      <ol className="grid gap-4 sm:grid-cols-3">
        {STEPS.map((step, index) => (
          <li key={step.title} className="rounded-xl bg-white p-4 ring-1 ring-slate-200">
            <span className="flex h-7 w-7 items-center justify-center rounded-full bg-emerald-50 text-sm font-semibold text-emerald-800">
              {index + 1}
            </span>
            <p className="mt-2 font-medium text-slate-900">{step.title}</p>
            <p className="mt-0.5 text-sm text-slate-600">{step.text}</p>
          </li>
        ))}
      </ol>

      {saved.length > 0 && (
        <Card>
          <div className="border-b border-slate-100 px-5 py-4 sm:px-6">
            <h2 className="font-semibold text-slate-900">Your profiles</h2>
            <p className="text-sm text-slate-500">Saved in this browser.</p>
          </div>
          <ul className="divide-y divide-slate-100">
            {saved.map((profile) => (
              <li key={profile.id}>
                <Link
                  href={profileLink(profile.id, profile.key)}
                  className="flex items-center justify-between px-5 py-3 text-sm font-medium text-slate-900 hover:bg-slate-50 sm:px-6"
                >
                  {profile.name}
                  <Icon.Chevron className="h-4 w-4 -rotate-90 text-slate-400" />
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-6">
          <div>
            <h2 className="font-semibold text-slate-900">Set up your company profile</h2>
            <p className="text-sm text-slate-500">Free. No account: you get a private link to manage it.</p>
          </div>
          {!creating && (
            <Button icon={<Icon.Plus className="h-4 w-4" />} onClick={() => setCreating(true)}>
              Create profile
            </Button>
          )}
        </div>
        {creating && (
          <div className="px-5 py-5 sm:px-6">
            <ProfileForm
              submitLabel="Create profile"
              busy={busy}
              error={error}
              onSubmit={create}
              onCancel={() => setCreating(false)}
            />
          </div>
        )}
      </Card>

      <LatestTenders />
    </div>
  );
}
