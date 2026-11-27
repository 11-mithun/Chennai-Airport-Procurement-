import { notFound } from "next/navigation";
import { ZoneShell } from "@/components/zone-shell";
import { PageBody } from "@/components/domain/page-body";
import { PageFrame } from "@/components/domain/page-frame";
import { PAGES, ZONES } from "@/theme/zones";

export function generateStaticParams() { return PAGES.map((p) => ({ slug: p.slug })); }

export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params; const page = PAGES.find((p) => p.slug === slug);
  if (!page) notFound();
  return <ZoneShell zone={page.zone}><PageFrame group={ZONES[page.zone].name} title={page.title} blurb={page.blurb}><PageBody slug={slug} /></PageFrame></ZoneShell>;
}
