import { CtaBand, Features, Trust } from "@/components/landing/features";
import { Faq, Footer } from "@/components/landing/faq";
import { Hero } from "@/components/landing/hero";
import { HowItWorks } from "@/components/landing/how-it-works";
import { Journey } from "@/components/landing/journey";
import { LandingNav } from "@/components/landing/landing-nav";
import { PageTiles } from "@/components/landing/page-tiles";
import { ZoneShell } from "@/components/zone-shell";

export default function Landing() {
  return (
    <ZoneShell zone="landing">
      <div className="landing-dark relative isolate min-h-dvh">
        <PageTiles />
        <a href="#top" className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[60] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-slate-900 focus:shadow-lg">Skip to content</a>
        <LandingNav />
        <main><Hero /><HowItWorks /><Journey /><Features /><Trust /><CtaBand /><Faq /></main>
        <Footer />
      </div>
    </ZoneShell>
  );
}
