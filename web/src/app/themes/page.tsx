import { ZoneShell } from "@/components/zone-shell";
import { PAGES, ZONES, type ZoneId } from "@/theme/zones";

const ORDER: ZoneId[] = ["landing", "z1", "z2", "z3", "z4", "z5"];

// Design gallery: every zone rendered in its own palette + fonts (fonts load per zone wrapper).
export default function Themes() {
  return (
    <main>
      <h1 className="sr-only">Theme gallery</h1>
      {ORDER.map((id) => {
        const z = ZONES[id];
        return (
          <ZoneShell key={id} zone={id}>
            <section className="mx-auto max-w-5xl p-8">
              <p className="font-mono text-xs uppercase tracking-widest">{id === "landing" ? "Landing" : `Zone ${id.slice(1)}`}</p>
              <h2 className="font-display text-(length:--fs-title) font-bold">{z.name}</h2>
              <p className="max-w-prose">{z.concept}</p>
              <div className="glass mt-4 flex flex-wrap gap-2 rounded-2xl p-4">
                {PAGES.filter((p) => p.zone === id).map((p) => (
                  <span key={p.slug} className="scrim rounded-full px-4 py-1 text-sm">{p.title}</span>
                ))}
                {z.swatches.map((c) => (<i key={c} className="size-8 rounded-full" style={{ background: c }} />))}
              </div>
            </section>
          </ZoneShell>
        );
      })}
    </main>
  );
}
