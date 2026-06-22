"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { API_BASE_URL, type AnalyzeResponseBody } from "@/lib/types";

const EXAMPLE_REPOS = [
  "https://github.com/pallets/flask",
  "https://github.com/expressjs/express",
  "https://github.com/psf/requests",
];

export default function HomePage() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [rounds, setRounds] = useState(3);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function startDebate(githubUrl: string) {
    setError(null);
    setIsSubmitting(true);
    try {
      const res = await fetch(`${API_BASE_URL}/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ github_url: githubUrl, rounds, max_files: 40, top_n: 12 }),
      });

      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(
          body?.detail ? JSON.stringify(body.detail) : `Request failed (${res.status})`
        );
      }

      const data: AnalyzeResponseBody = await res.json();
      router.push(`/debate/${data.job_id}?rounds=${rounds}&repo=${encodeURIComponent(githubUrl)}`);
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Could not reach the API. Is the backend running on localhost:8000?";
      setError(message);
      setIsSubmitting(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!url.trim() || isSubmitting) return;
    startDebate(url.trim());
  }

  return (
    <main className="min-h-screen flex flex-col items-center px-6 py-20">
      <div className="w-full max-w-2xl">
        <p className="font-mono text-sm text-optimist mb-3">$ reporace --analyze</p>
        <h1 className="font-mono text-4xl sm:text-5xl font-bold tracking-tight leading-tight">
          Two agents debate
          <br />
          your code.
          <span
            aria-hidden="true"
            className="inline-block w-3 h-9 sm:h-11 bg-optimist ml-2 align-middle animate-blink"
          />
        </h1>
        <p className="mt-4 text-text-muted max-w-md">
          Paste a public GitHub repo. A paranoid SRE and a pragmatic CTO argue it
          out, round by round, until a judge delivers a verdict.
        </p>

        <form onSubmit={handleSubmit} className="mt-10 space-y-4">
          <div className="flex flex-col sm:flex-row gap-3">
            <label htmlFor="repo-url" className="sr-only">
              GitHub repository URL
            </label>
            <input
              id="repo-url"
              type="text"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="github.com/owner/repo"
              className="flex-1 bg-bg-elevated border border-border rounded-md px-4 py-3 font-mono text-sm text-text-primary placeholder:text-text-muted focus:outline-none focus:ring-2 focus:ring-optimist/60"
              disabled={isSubmitting}
            />
            <button
              type="submit"
              disabled={isSubmitting || !url.trim()}
              className="bg-optimist text-bg font-mono font-semibold text-sm px-6 py-3 rounded-md hover:bg-optimist/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors focus:outline-none focus:ring-2 focus:ring-optimist/60"
            >
              {isSubmitting ? "Starting…" : "Start debate"}
            </button>
          </div>

          <div className="flex items-center gap-3 text-xs">
            <label htmlFor="rounds" className="font-mono text-text-muted">
              rounds
            </label>
            <input
              id="rounds"
              type="range"
              min={1}
              max={5}
              value={rounds}
              onChange={(e) => setRounds(Number(e.target.value))}
              className="w-32 accent-optimist"
              disabled={isSubmitting}
            />
            <span className="font-mono text-text-primary">{rounds}</span>
          </div>
        </form>

        {error && (
          <p role="alert" className="mt-4 text-sm text-skeptic font-mono">
            {error}
          </p>
        )}

        <div className="mt-12">
          <p className="text-xs uppercase tracking-wider text-text-muted mb-3 font-mono">
            try one
          </p>
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_REPOS.map((repo) => (
              <button
                key={repo}
                type="button"
                onClick={() => {
                  setUrl(repo);
                  startDebate(repo);
                }}
                disabled={isSubmitting}
                className="font-mono text-xs text-text-muted border border-border rounded-full px-3 py-1.5 hover:border-optimist hover:text-optimist transition-colors disabled:opacity-50"
              >
                {repo.replace("https://github.com/", "")}
              </button>
            ))}
          </div>
        </div>
      </div>
    </main>
  );
}