import type { VerdictData } from "@/lib/types";

const VERDICT_BADGE_CLASSES: Record<string, string> = {
  "Ship It": "border-shipit text-shipit -rotate-2",
  "Fix First": "border-fixfirst text-fixfirst rotate-1",
  Rewrite: "border-rewrite text-rewrite -rotate-1",
  Unknown: "border-text-muted text-text-muted rotate-0",
};

export default function VerdictCard({ verdict }: { verdict: VerdictData }) {
  const badgeClasses = VERDICT_BADGE_CLASSES[verdict.verdict] ?? VERDICT_BADGE_CLASSES.Unknown;

  return (
    <div className="border-t border-border pt-8">
      <div className={`inline-block border-4 rounded-md px-6 py-3 ${badgeClasses}`}>
        <p className="font-mono text-2xl sm:text-3xl font-extrabold uppercase tracking-wide">
          {verdict.verdict}
        </p>
      </div>

      <p className="font-mono text-xs text-text-muted mt-4">
        confidence: <span className="text-text-primary">{verdict.confidence}</span>
      </p>

      {verdict.top_issues.length > 0 && (
        <div className="mt-4">
          <p className="font-mono text-xs uppercase tracking-wider text-judge mb-2">
            top issues
          </p>
          <ol className="space-y-1.5">
            {verdict.top_issues.map((issue, idx) => (
              <li key={idx} className="text-sm text-text-primary flex gap-2">
                <span className="font-mono text-text-muted">{idx + 1}.</span>
                <span>{issue}</span>
              </li>
            ))}
          </ol>
        </div>
      )}

      {verdict.reasoning && (
        <p className="text-sm text-text-muted mt-4 leading-relaxed">{verdict.reasoning}</p>
      )}
    </div>
  );
}