import type { RankedFileInfo } from "@/lib/types";

export default function FileGraph({ files }: { files: RankedFileInfo[] }) {
  if (files.length === 0) return null;

  return (
    <div className="border border-border rounded-md px-4 py-3 mb-6 bg-bg-elevated">
      <p className="font-mono text-xs uppercase tracking-wider text-judge mb-2">
        files under review · {files.length}
      </p>
      <div className="flex flex-wrap gap-1.5">
        {files.map((file) => (
          <span
            key={file.path}
            title={`import score: ${file.import_score}`}
            className={
              file.is_entry_point
                ? "font-mono text-xs px-2 py-1 rounded border border-optimist/50 text-optimist"
                : "font-mono text-xs px-2 py-1 rounded border border-border text-text-muted"
            }
          >
            {file.path}
          </span>
        ))}
      </div>
    </div>
  );
}