import { Reveal } from "./reveal";

export const FAQ = [
  { q: "Is this using real airline data?", a: "No. The engines, suppliers and orders in this version are simulated. Every result describes that simulated world, not a real airline." },
  { q: "Who makes the decisions?", a: "People do. The app recommends when and where to order. A person approves, delays or declines each recommendation, and each choice is recorded." },
  { q: "How does it decide when to order?", a: "It compares when a part is likely to wear out with how long delivery really takes. If the two dates are getting close, it recommends ordering now." },
  { q: "What if the predictions are not reliable?", a: "The app checks its own models. When one is no better than a simple guess, it says so and uses the simple method instead." },
  { q: "Do I need to understand the maths?", a: "No. Every page explains itself in plain words, and a guide in the app explains each technical term." },
  { q: "Does it work on a phone?", a: "Yes. The pages adapt to small screens, and the menu opens from a button." },
] as const;

export function Faq() {
  return (
    <section id="faq" className="mx-auto max-w-3xl scroll-mt-16 px-5 pb-24 md:px-8 md:pb-32">
      <Reveal><h2 className="text-3xl font-semibold md:text-4xl">Questions</h2></Reveal>
      <div className="mt-8 grid gap-3">{FAQ.map((f) => <details key={f.q} className="group rounded-2xl border border-[var(--line)] bg-[var(--panel)] backdrop-blur-md px-6 py-4 shadow-sm transition-shadow open:shadow-md"><summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-semibold [&::-webkit-details-marker]:hidden">{f.q}<span aria-hidden className="text-xl text-[var(--muted)] transition-transform duration-200 group-open:rotate-45">+</span></summary><p className="mt-3 leading-relaxed text-[var(--muted)]">{f.a}</p></details>)}</div>
    </section>
  );
}

export function Footer() {
  return <footer className="border-t border-[var(--line)] bg-[var(--panel)]"><div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-5 py-8 text-sm text-[var(--muted)] md:px-8"><p>MAA-Procure · spare-part planning for airport teams</p><p>Demo version: all fleet, supplier and shipment data are simulated.</p></div></footer>;
}
