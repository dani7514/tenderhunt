"use client";

import { useEffect, useState } from "react";

import { Button, cx, ErrorNote, Icon } from "@/components/ui";
import { api, type Category, type ProfileInput } from "@/lib/api";

const CATEGORY_LABELS: Record<Category, string> = {
  goods: "Goods (supply)",
  works: "Works (construction)",
  "consulting services": "Consulting",
  "non-consulting services": "Other services",
};
const FALLBACK_REGIONS = [
  "Addis Ababa", "Afar", "Amhara", "Benishangul-Gumuz", "Central Ethiopia", "Dire Dawa", "Gambela", "Harari",
  "Oromia", "Sidama", "Somali", "South Ethiopia", "South West Ethiopia", "Tigray",
];

const input =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm placeholder:text-slate-400 focus:border-emerald-600 focus:outline-none";

function terms(text: string): string[] {
  return text.split(/[,\n]/).map((term) => term.trim()).filter(Boolean);
}

function Toggle({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={cx(
        "rounded-full px-3 py-1 text-sm ring-1 ring-inset transition-colors",
        on ? "bg-emerald-700 text-white ring-emerald-700" : "bg-white text-slate-700 ring-slate-300 hover:bg-slate-50",
      )}
    >
      {children}
    </button>
  );
}

interface Props {
  initial?: ProfileInput;
  submitLabel: string;
  busy: boolean;
  error: string | null;
  onSubmit: (input: ProfileInput) => void;
  onCancel?: () => void;
}

export default function ProfileForm({ initial, submitLabel, busy, error, onSubmit, onCancel }: Props) {
  const [name, setName] = useState(initial?.name ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [keywords, setKeywords] = useState(initial?.keywords.join(", ") ?? "");
  const [exclude, setExclude] = useState(initial?.exclude.join(", ") ?? "");
  const [categories, setCategories] = useState<Category[]>(initial?.categories ?? []);
  const [regions, setRegions] = useState<string[]>(initial?.regions ?? []);
  const [regionList, setRegionList] = useState<string[]>(FALLBACK_REGIONS);
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    api.options().then((options) => setRegionList(options.regions)).catch(() => undefined);
  }, []);

  function toggle<T>(list: T[], value: T): T[] {
    return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (name.trim().length < 2) return setLocalError("Give your company's name.");
    if (description.trim().length < 10) return setLocalError("Describe what your company sells or does, in a sentence or two.");
    if (terms(keywords).length === 0) return setLocalError("Give at least one keyword, such as a product you sell.");
    setLocalError(null);
    onSubmit({
      name: name.trim(),
      description: description.trim(),
      keywords: terms(keywords),
      exclude: terms(exclude),
      categories,
      regions,
    });
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <label className="block">
        <span className="text-sm font-medium text-slate-800">Company name</span>
        <input className={cx(input, "mt-1")} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Abebe Solar PLC" />
      </label>
      <label className="block">
        <span className="text-sm font-medium text-slate-800">What does your company sell or do?</span>
        <span className="block text-xs text-slate-500">
          The AI reads this to judge each tender, so be specific: products, services, licence grade, what you
          don&apos;t do. Don&apos;t include anything confidential.
        </span>
        <textarea
          className={cx(input, "mt-1 min-h-24")}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="e.g. We import and install solar panels, batteries and inverters for clinics and schools. We do not do civil works."
        />
      </label>
      <div className="grid gap-5 sm:grid-cols-2">
        <label className="block">
          <span className="text-sm font-medium text-slate-800">Keywords</span>
          <span className="block text-xs text-slate-500">Words a fitting tender would use, separated by commas.</span>
          <textarea
            className={cx(input, "mt-1 min-h-20")}
            value={keywords}
            onChange={(e) => setKeywords(e.target.value)}
            placeholder="solar panel, inverter, battery, solar pump"
          />
        </label>
        <label className="block">
          <span className="text-sm font-medium text-slate-800">
            Exclude <span className="font-normal text-slate-400">(optional)</span>
          </span>
          <span className="block text-xs text-slate-500">A tender with any of these words is skipped.</span>
          <textarea
            className={cx(input, "mt-1 min-h-20")}
            value={exclude}
            onChange={(e) => setExclude(e.target.value)}
            placeholder="consultancy, feasibility study"
          />
        </label>
      </div>
      <fieldset>
        <legend className="text-sm font-medium text-slate-800">Kinds of tender</legend>
        <p className="text-xs text-slate-500">None selected: all kinds.</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {(Object.keys(CATEGORY_LABELS) as Category[]).map((category) => (
            <Toggle key={category} on={categories.includes(category)} onClick={() => setCategories(toggle(categories, category))}>
              {CATEGORY_LABELS[category]}
            </Toggle>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className="text-sm font-medium text-slate-800">Regions</legend>
        <p className="text-xs text-slate-500">None selected: anywhere in Ethiopia.</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {regionList.map((region) => (
            <Toggle key={region} on={regions.includes(region)} onClick={() => setRegions(toggle(regions, region))}>
              {region}
            </Toggle>
          ))}
        </div>
      </fieldset>
      {(localError || error) && <ErrorNote>{localError || error}</ErrorNote>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={busy} icon={<Icon.Check className="h-4 w-4" />}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
