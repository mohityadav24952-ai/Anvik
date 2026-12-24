import type { Metadata } from "next";
import { LiveRun } from "@/components/LiveRun";

export const metadata: Metadata = { title: "Live run", robots: { index: false } };

export default async function IncidentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <div><LiveRun key={id} id={id} /></div>;
}
