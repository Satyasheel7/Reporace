import DebateStream from "@/components/DebateStream";

interface DebatePageProps {
  params: { jobId: string };
  searchParams: { rounds?: string; repo?: string };
}

export default function DebatePage({ params, searchParams }: DebatePageProps) {
  const totalRounds = Number(searchParams.rounds) || 3;
  const repoLabel = searchParams.repo ? decodeURIComponent(searchParams.repo) : undefined;

  return (
    <main className="min-h-screen px-6 py-12 max-w-3xl mx-auto">
      <DebateStream jobId={params.jobId} totalRounds={totalRounds} repoLabel={repoLabel} />
    </main>
  );
}