"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import ProfileForm from "@/components/ProfileForm";
import TenderItem from "@/components/TenderItem";
import { Badge, Button, Card, ErrorNote, Icon, Spinner, formatDate } from "@/components/ui";
import { useNow } from "@/lib/now";
import { api, type Candidate, type MatchResult, type Profile, type ProfileInput } from "@/lib/api";
import { forgetProfile, profileLink, saveProfile, useHashParams, useSavedProfiles } from "@/lib/saved";

function CopyLink({ url }: { url: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-2">
      <code className="min-w-0 flex-1 truncate rounded-lg bg-white px-3 py-2 text-xs text-slate-700 ring-1 ring-slate-200">{url}</code>
      <Button
        variant="secondary"
        size="sm"
        icon={<Icon.Copy className="h-3.5 w-3.5" />}
        onClick={() => navigator.clipboard.writeText(url).then(() => setCopied(true))}
      >
        {copied ? "Copied" : "Copy"}
      </Button>
    </div>
  );
}

function TelegramCard({ id, editKey }: { id: string; editKey: string | null }) {
  const [connected, setConnected] = useState<boolean | null>(null);
  const [link, setLink] = useState<{ url: string; expires_at: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const check = () =>
      api.telegramStatus(id).then((status) => !cancelled && setConnected(status.connected)).catch(() => undefined);
    check();
    // While a link is out, watch for the chat to connect.
    const timer = link ? setInterval(check, 4000) : undefined;
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [id, link]);

  function connect() {
    if (!editKey) return;
    setBusy(true);
    setError(null);
    api
      .telegramLink(id, editKey)
      .then((result) => {
        setLink(result);
        window.open(result.url, "_blank", "noopener");
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setBusy(false));
  }

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 py-4 sm:px-6">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-8 w-8 items-center justify-center rounded-full bg-sky-50 text-sky-700">
            <Icon.Send className="h-4 w-4" />
          </span>
          <div>
            <h2 className="font-semibold text-slate-900">Telegram alerts</h2>
            <p className="text-sm text-slate-500">
              {connected === null
                ? "Checking…"
                : connected
                  ? "Connected: new tenders that fit are sent to your Telegram."
                  : "Not connected yet. Connect to get new tenders that fit as messages."}
            </p>
          </div>
        </div>
        {connected ? (
          <Badge tone="green">
            <Icon.Check className="h-3.5 w-3.5" /> Connected
          </Badge>
        ) : (
          editKey && (
            <Button loading={busy} icon={<Icon.Send className="h-4 w-4" />} onClick={connect}>
              Connect Telegram
            </Button>
          )
        )}
      </div>
      {link && !connected && (
        <div className="space-y-2 border-t border-slate-100 bg-slate-50 px-5 py-4 text-sm text-slate-700 sm:px-6">
          <p>
            Telegram should have opened: press <b>Start</b> in the chat with @tenderhunt_et_bot. On a computer without
            Telegram, open this link on your phone (it works once, for an hour):
          </p>
          <CopyLink url={link.url} />
          <p className="flex items-center gap-2 text-xs text-slate-500">
            <Spinner className="h-3.5 w-3.5" /> Waiting for you to press Start…
          </p>
        </div>
      )}
      {error && (
        <div className="px-5 pb-4 sm:px-6">
          <ErrorNote>{error}</ErrorNote>
        </div>
      )}
    </Card>
  );
}

function MatchesCard({ id, editKey, version }: { id: string; editKey: string | null; version: string }) {
  const [matches, setMatches] = useState<MatchResult[] | null>(null);
  const [candidates, setCandidates] = useState<Candidate[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const now = useNow();

  const load = useCallback(
    () =>
      Promise.all([api.matches(id), api.candidates(id)])
        .then(([found, keywordHits]) => {
          setMatches(found);
          setCandidates(keywordHits);
        })
        .catch((e: Error) => setError(e.message)),
    [id],
  );

  useEffect(() => {
    load();
  }, [load, version]);

  function findNow() {
    if (!editKey) return;
    setBusy(true);
    setError(null);
    setNote(null);
    api
      .runMatching(id, editKey)
      .then((run) => {
        setNote(
          run.judged === 0
            ? "Nothing new to judge: every candidate has been read."
            : `The AI read ${run.judged} tender${run.judged === 1 ? "" : "s"}: ${run.fit} fit, ${run.maybe} possible, ${run.no} not for you.` +
                (run.left ? ` ${run.left} more wait for the next round.` : ""),
        );
        return load();
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setBusy(false));
  }

  const unjudged = candidates?.length ?? 0;
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-6">
        <div>
          <h2 className="font-semibold text-slate-900">Tenders that fit</h2>
          <p className="text-sm text-slate-500">
            Open tenders the AI judged against your description. New ones are checked every few hours.
          </p>
        </div>
        {editKey && (
          <Button variant="secondary" loading={busy} icon={<Icon.Sparkles className="h-4 w-4" />} onClick={findNow}>
            {busy ? "The AI is reading…" : "Find matches now"}
          </Button>
        )}
      </div>
      {note && <p className="border-b border-slate-100 bg-emerald-50 px-5 py-2.5 text-sm text-emerald-900 sm:px-6">{note}</p>}
      {error && (
        <div className="px-5 pt-4 sm:px-6">
          <ErrorNote>{error}</ErrorNote>
        </div>
      )}
      {matches === null && !error && (
        <div className="flex justify-center p-8 text-slate-400">
          <Spinner className="h-5 w-5" />
        </div>
      )}
      {matches && matches.length === 0 && (
        <p className="px-5 py-6 text-sm text-slate-500 sm:px-6">
          {unjudged > 0
            ? `Your keywords found ${unjudged} open tender${unjudged === 1 ? "" : "s"}. ${
                editKey ? "Press Find matches now to let the AI judge them." : "The AI will judge them in the next round."
              }`
            : "No open tender uses your keywords yet. Try more or broader keywords (edit the profile), or wait: new tenders are checked every few hours."}
        </p>
      )}
      {matches && matches.length > 0 && (
        <ul className="divide-y divide-slate-100">
          {matches.map((match) => (
            <TenderItem
              key={match.tender.id}
              tender={match.tender}
              now={now}
              badge={match.verdict === "fit" ? <Badge tone="green">Good fit</Badge> : <Badge tone="amber">Possible fit</Badge>}
            >
              <p className="mt-1.5 text-sm text-slate-700">{match.reason}</p>
            </TenderItem>
          ))}
        </ul>
      )}
    </Card>
  );
}

export default function ProfileView() {
  const router = useRouter();
  const params = useHashParams();
  const saved = useSavedProfiles();
  const id = params.get("id");
  const editKey = params.get("key") ?? saved.find((p) => p.id === id)?.key ?? null;
  const isNew = params.get("new") === "1";

  const [profile, setProfile] = useState<Profile | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    api
      .profile(id)
      .then((found) => {
        if (cancelled) return;
        setProfile(found);
        const key = new URLSearchParams(window.location.hash.slice(1)).get("key");
        if (key) saveProfile({ id: found.id, name: found.name, key }); // opened from a private link
      })
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [id]);

  function save(input: ProfileInput) {
    if (!id || !editKey) return;
    setBusy(true);
    setFormError(null);
    api
      .updateProfile(id, editKey, input)
      .then((updated) => {
        setProfile(updated);
        saveProfile({ id: updated.id, name: updated.name, key: editKey });
        setEditing(false);
      })
      .catch((e: Error) => setFormError(e.message))
      .finally(() => setBusy(false));
  }

  function remove() {
    if (!id || !editKey || !profile) return;
    if (!window.confirm(`Delete the profile "${profile.name}"? Telegram alerts stop and this cannot be undone.`)) return;
    api
      .deleteProfile(id, editKey)
      .then(() => {
        forgetProfile(id);
        router.push("/");
      })
      .catch((e: Error) => setError(e.message));
  }

  if (!id) {
    return (
      <div className="mx-auto w-full max-w-3xl px-4 py-10 sm:px-6">
        <ErrorNote>
          No profile in this link. <Link href="/" className="underline">Go to the start page</Link>.
        </ErrorNote>
      </div>
    );
  }

  const privateLink = editKey && typeof window !== "undefined" ? `${window.location.origin}${profileLink(id, editKey)}` : null;

  return (
    <div className="mx-auto w-full max-w-3xl space-y-6 px-4 py-10 sm:px-6">
      {error && <ErrorNote>{error}</ErrorNote>}
      {!profile && !error && (
        <div className="flex justify-center p-10 text-slate-400">
          <Spinner className="h-6 w-6" />
        </div>
      )}

      {profile && isNew && privateLink && (
        <div className="space-y-2 rounded-2xl bg-amber-50 p-5 text-sm text-amber-950 ring-1 ring-amber-200">
          <p className="font-semibold">Keep this private link</p>
          <p>
            There is no password: this link is how you change your profile, from this or any other device. It is saved
            in this browser, but keep a copy somewhere safe and don&apos;t share it.
          </p>
          <CopyLink url={privateLink} />
        </div>
      )}

      {profile && (
        <Card>
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-6">
            <div className="min-w-0">
              <h1 className="text-xl font-semibold text-slate-900">{profile.name}</h1>
              <p className="text-xs text-slate-500">Profile since {formatDate(profile.created_at)}</p>
            </div>
            {editKey && !editing && (
              <div className="flex gap-2">
                <Button variant="secondary" size="sm" icon={<Icon.Pencil className="h-3.5 w-3.5" />} onClick={() => setEditing(true)}>
                  Edit
                </Button>
                <Button variant="ghost" size="sm" icon={<Icon.Trash className="h-3.5 w-3.5" />} onClick={remove}>
                  Delete
                </Button>
              </div>
            )}
          </div>
          <div className="px-5 py-4 sm:px-6">
            {editing ? (
              <ProfileForm
                initial={profile}
                submitLabel="Save changes"
                busy={busy}
                error={formError}
                onSubmit={save}
                onCancel={() => setEditing(false)}
              />
            ) : (
              <div className="space-y-3 text-sm">
                <p className="text-slate-700">{profile.description}</p>
                <div className="flex flex-wrap gap-1.5">
                  {profile.keywords.map((word) => (
                    <Badge key={word} tone="green">
                      {word}
                    </Badge>
                  ))}
                  {profile.exclude.map((word) => (
                    <Badge key={word} tone="red">
                      not {word}
                    </Badge>
                  ))}
                </div>
                <p className="text-slate-500">
                  {profile.categories.length ? profile.categories.join(", ") : "All kinds of tender"} ·{" "}
                  {profile.regions.length ? profile.regions.join(", ") : "Anywhere in Ethiopia"}
                </p>
                {!editKey && (
                  <p className="text-xs text-slate-500">To change this profile, open its private link.</p>
                )}
              </div>
            )}
          </div>
        </Card>
      )}

      {profile && <TelegramCard id={profile.id} editKey={editKey} />}
      {profile && <MatchesCard id={profile.id} editKey={editKey} version={profile.updated_at} />}
    </div>
  );
}
