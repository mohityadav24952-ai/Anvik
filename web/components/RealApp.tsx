"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import type { WatchReport, WatchStatus } from "@/lib/types";

const time = (at: string) => new Date(at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const VERDICT: Record<WatchReport["status"], string> = {
  healthy: "No errors found",
  problem: "Something is failing",
  logs_missing: "The app answers, but its log is not connected",
};

export function RealApp() {
  const [status, setStatus] = useState<WatchStatus | null>(null);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    api.watchStatus().then(setStatus, (e: unknown) => setProblem(e instanceof ApiError ? e.message : "The status could not be loaded."));
  }, []);

  if (problem) return <p role="alert" className="sheet p-6">{problem}</p>;
  if (!status) return <p role="status" className="sheet p-6">Asking the real app. If it was asleep, this takes about a minute.</p>;
  if (!status.connected) return <p className="sheet p-6">No real app is connected to this server.</p>;
  const well = status.pages.length > 0 && status.pages.every((page) => page.status === 200);
  return (
    <div>
      <section aria-labelledby="now" className="sheet flex flex-wrap items-center gap-x-10 gap-y-4 px-6 py-5">
        <h3 id="now" className="mr-auto text-3xl">{status.app} {status.pages.length === 0 ? "has no health page set" : well ? "is answering" : "has a problem"}</h3>
        <ul className="grid gap-2">
          {status.pages.map((page) => (
            <li key={page.path} className="flex flex-wrap items-center gap-x-4 gap-y-1">
              <code className="break-all">{page.path}</code>
              <span className={page.status === 200 ? "status" : "status status-bad"}>{page.status === null ? "No answer" : `Answered ${page.status} in ${page.ms} ms`}</span>
            </li>
          ))}
        </ul>
        <p className="text-base text-soft">
          {status.deploy && <>Last deploy: <code>{status.deploy.sha}</code>, {time(status.deploy.at)}<br /></>}
          Checked {time(status.checked_at)}
        </p>
      </section>
      <p className="mt-4 text-soft">Health pages and public commits work today. The log reader is built, but it has not read a real log yet.</p>
      <details className="mt-3"><summary className="link inline-block py-1 font-semibold">Full check, for the owner</summary><FullCheck /></details>
    </div>
  );
}

function FullCheck() {
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [report, setReport] = useState<WatchReport | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem("");
    try {
      setReport(await api.watchCheck(token));
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : "The check did not finish.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label="Full check, for the owner" className="sheet mt-3 p-6">
      <p className="max-w-2xl text-soft">This reads the log of the last 24 hours and names a likely cause. A log can contain private text, so it needs the operator token of this server. The token is not saved in the browser.</p>
      <form onSubmit={submit} className="mt-5 flex flex-wrap items-end gap-3">
        <label className="grid gap-1 font-semibold">Operator token
          <input type="password" autoComplete="off" required value={token} onChange={(e) => setToken(e.target.value)} className="min-h-12 w-72 max-w-full rounded-lg border-2 border-line bg-wall px-3 font-normal" />
        </label>
        <button className="button button-main" disabled={busy}>{busy ? "Reading" : "Read the log"}</button>
      </form>
      {problem && <p role="alert" className="mt-4 text-bad">{problem}</p>}
      {report && (
        <div role="status" className="mt-8 border-t-2 border-ink pt-6">
          <h3 className="text-3xl">{VERDICT[report.status]}</h3>
          {report.cause && <><p className="mt-3 max-w-prose text-xl">{report.cause}</p><p className="mt-3 max-w-prose">{report.suggestion}</p><p className="mt-3 text-soft">{report.commit ? <>Suspected commit <code>{report.commit}</code>. </> : "No commit is blamed. "}Based on {report.cited.join(", ")}. This is a model&apos;s answer, so check it.</p></>}
          {report.limits.map((text) => <p key={text} className="mt-3">{text}</p>)}
          <details className="mt-5"><summary className="cursor-pointer font-semibold">Everything it read</summary>
            <ol className="mt-3 grid gap-3">{report.evidence.map((item) => <li key={item.id} className="border-t border-line pt-3"><strong>{item.id} {item.tool}</strong><p className="mt-1 break-words whitespace-pre-wrap text-soft">{item.summary}</p></li>)}</ol>
          </details>
        </div>
      )}
    </section>
  );
}
