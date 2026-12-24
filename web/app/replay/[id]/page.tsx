import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Player } from "@/components/Player";
import { getReplay, getReplays } from "@/lib/data";

type Props = { params: Promise<{ id: string }> };

export const dynamicParams = false;
export const generateStaticParams = async () => (await getReplays()).map(({ id }) => ({ id }));

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return { title: (await getReplay((await params).id))?.incident.title };
}

export default async function ReplayPage({ params }: Props) {
  const replay = await getReplay((await params).id);
  if (!replay) notFound();
  return <div>{/* The second event brings the first health numbers, so the town is there from the start. */}<Player replay={replay} start={2} /></div>;
}
