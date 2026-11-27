# Design system: six themes, three pages each
Tokens live in `web/src/app/globals.css` (`[data-zone]`) and `web/src/theme/zones.ts`. Colours are oklch. Fonts load per zone via `next/font` (self-hosted at build, no runtime requests).
Glass rule: blur depth = hierarchy (map sharp, sheets medium, popovers heavy); text sits on a `.scrim`, never raw glass. All motion honours `prefers-reduced-motion`.
| Zone | Palette | Fonts | Presentation concept | Signature interactions |
|---|---|---|---|---|
| Landing: Solar Hangar | sunflower, tangerine, coral on warm paper | Bricolage Grotesque (variable width) + JetBrains Mono | 3D Order-Date Machine, real Chennai map, pinned timeline | scroll drives `window.__machine` camera; map zoom metro to Chennai-Hosur corridor |
| 1: Solar Cockpit (Command, Fleet, Prognostics) | sunflower, tangerine, sky | Bricolage + Mono | flight-deck HUD glass | swipe/keyboard Decision Deck, engine ECG strips, live model race |
| 2: Kolam Loom (Trigger, Lead-Time, Supplier 360) | coral, magenta, peach | Instrument Serif + Space Grotesk | woven threads, kolam geometry | draggable Horizon Ribbon warp, ridge-line distributions, supplier tapestry |
| 3: Marina Lagoon (Network, Quality, Inventory) | aqua, sea-green, lime | Syne + Geist | tidal data | WebGL constellation with risk pulses, quality tide ticker, stock lagoon pools |
| 4: Neon Bazaar (Price, Tender, Logistics) | electric lime, hot pink, cyan | Unbounded + Inter Tight | market floor | oversized tickers, fan-chart with PO audit lane, live shipments on map |
| 5: Violet Archive (Compliance, Model Ops, Copilot) | violet, mint, peach | Fraunces + DM Sans | dossiers and lab notebook | certificate folder with field highlights, model garage lineage, citing copilot, Cmd+K |
Shared objects: **Horizon Ribbon**, **Part Passport** (flippable card), **Time Scrubber**, **Cmd+K**.
Each zone must pass WCAG AA contrast for text on scrim. Landing: no tech stack shown; sections = hero, problem, what it solves, timeline, Chennai map, roles, FAQ, CTA.
## Components (shadcn-style, CVA variants, forwardRef, aria, keyboard, sm/md/lg)
Button, Input, Select, Textarea, Checkbox, Radio, Switch, Badge, Avatar, Card, Modal, Drawer, Tooltip, Toast, Dropdown, Tabs, Accordion, Table, Skeleton, Progress, CommandPalette. Built in Phase 4 under `web/src/components/ui`. Before building, search 21st.dev (when the builder has web access) for hero, glass card, timeline, FAQ, command palette, slider and table components and adapt them; do not invent component names.
