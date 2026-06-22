"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { API_BASE_URL, type DebateRoundData, type RankedFileInfo, type VerdictData } from "@/lib/types";
import AgentBubble from "./AgentBubble";
import FileGraph from "./FileGraph";
import VerdictCard from "./VerdictCard";

interface DebateStreamProps {
  jobId: string;
  totalRounds: number;
  repoLabel?: string;
}

type StreamStatus = "connecting" | "streaming" | "done" | "error" | "timeout";

export default function DebateStream({ jobId, totalRounds, repoLabel }: DebateStreamProps) {
  const [rankedFiles, setRankedFiles] = useState<RankedFileInfo[] | null>(null);
  const [rounds, setRounds] = useState<DebateRoundData[]>([]);
  const [verdict, setVerdict] = useState<VerdictData | null>(null);
  const [status, setStatus] = useState<StreamStatus>("connecting");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const sourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    const source = new EventSource(`${API_BASE_URL}/stream/${jobId}`);
    sourceRef.current = source;

    source.addEventListener("open", () => setStatus("streaming"));

    source.addEventListener("files", (event) => {
      const payload = JSON.parse((event as MessageEvent).data);
      setRankedFiles(payload.ranked_files);
    });

    source.addEventListener("round", (event) => {
      const payload: DebateRoundData = JSON.parse((event as MessageEvent).data);
      setRounds((prev) => [...prev, payload]);
    });

    source.addEventListener("verdict", (event) => {
      const payload: VerdictData = JSON.parse((event as MessageEvent).data);
      setVerdict(payload);
      setStatus("done");
      source.close();
    });

    source.addEventListener("timeout", () => {
      setStatus("timeout");
      source.close();
    });

    // Fires both for server-sent "error" SSE events (job failed, has a
    // parseable JSON payload) and for the browser's own connection
    // errors (no payload at all) — handle both without crashing.
    source.addEventListener("error", (event) => {
      const messageEvent = event as MessageEvent;
      let message = "Connection to the debate stream was lost.";
      if (messageEvent.data) {
        try {
          message = JSON.parse(messageEvent.data).error ?? message;
        } catch {
          // non-JSON payload, keep the default message
        }
      }
      setErrorMessage(message);
      setStatus("error");
      source.close();
    });

    return () => {
      source.close();
    };
  }, [jobId]);

  const latestRoundNum = rounds.length > 0 ? rounds[rounds.length - 1].round_num : 0;
  const roundsLabel = verdict
    ? "Debate complete"
    : `Round ${Math.min(latestRoundNum || 1, totalRounds)} of ${totalRounds}`;

  return (
    <div>
      <div className="mb-8">
        <Link
          href="/"
          className="font-mono text-xs text-text-muted hover:text-optimist transition-colors"
        >
          ← new debate
        </Link>
        {repoLabel && (
          <p className="font-mono text-sm text-text-primary mt-2 truncate">{repoLabel}</p>
        )}
        <div className="flex items-center justify-between mt-3">
          <p className="font-mono text-xs uppercase tracking-wider text-judge">{roundsLabel}</p>
          {status === "connecting" && (
            <span className="font-mono text-xs text-text-muted">connecting…</span>
          )}
        </div>
      </div>

      {rankedFiles && <FileGraph files={rankedFiles} />}

      {status === "error" && (
        <div role="alert" className="border border-skeptic/50 bg-skeptic/10 rounded-md px-4 py-3 mb-6">
          <p className="font-mono text-sm text-skeptic">{errorMessage}</p>
        </div>
      )}

      {status === "timeout" && (
        <div role="alert" className="border border-fixfirst/50 bg-fixfirst/10 rounded-md px-4 py-3 mb-6">
          <p className="font-mono text-sm text-fixfirst">
            This is taking longer than expected. The job may still be running —
            check back, or start a new debate.
          </p>
        </div>
      )}

      <div className="space-y-4">
        {rounds.map((round) => (
          <AgentBubble key={round.id} round={round} />
        ))}
      </div>

      {rounds.length === 0 && status === "streaming" && (
        <p className="font-mono text-sm text-text-muted mt-8 animate-pulse motion-reduce:animate-none">
          waiting for the skeptic to open…
        </p>
      )}

      {verdict && (
        <div className="mt-10">
          <VerdictCard verdict={verdict} />
        </div>
      )}
    </div>
  );
}