import type { DebateRoundData } from "@/lib/types";

interface AgentBubbleProps {
  round: DebateRoundData;
}

interface ParsedLine {
  label: string | null;
  text: string;
}

function parseContent(content: string): ParsedLine[] {
  return content
    .split("\n")
    .filter((line) => line.trim().length > 0)
    .map((line) => {
      const match = line.match(/^([A-Z_]{3,}):\s*(.*)$/);
      if (match) {
        return { label: match[1], text: match[2] };
      }
      return { label: null, text: line };
    });
}

export default function AgentBubble({ round }: AgentBubbleProps) {
  const isSkeptic = round.agent === "skeptic";
  const lines = parseContent(round.content);

  return (
    <div
      className={
        isSkeptic
          ? "max-w-[85%] rounded-lg border px-4 py-3 border-skeptic/40 bg-skeptic/5 mr-auto"
          : "max-w-[85%] rounded-lg border px-4 py-3 border-optimist/40 bg-optimist/5 ml-auto"
      }
    >
      <p
        className={
          isSkeptic
            ? "font-mono text-xs uppercase tracking-wider mb-2 text-skeptic"
            : "font-mono text-xs uppercase tracking-wider mb-2 text-optimist"
        }
      >
        {isSkeptic ? "Skeptic" : "Optimist"} · round {round.round_num}
      </p>
      <div className="space-y-1.5">
        {lines.map((line, idx) => (
          <p key={idx} className="text-sm text-text-primary leading-relaxed">
            {line.label && (
              <span
                className={
                  isSkeptic
                    ? "font-mono text-xs font-semibold mr-2 text-skeptic"
                    : "font-mono text-xs font-semibold mr-2 text-optimist"
                }
              >
                {line.label}
              </span>
            )}
            <span>{line.text}</span>
          </p>
        ))}
      </div>
    </div>
  );
}