export interface RibbonInput { rulLo: number; rulMean: number; rulHi: number; leadP10: number; leadP50: number; leadP90: number; waitDays: number }
export interface RibbonGeometry {
  max: number; x: (days: number) => number;
  failure: { x0: number; xm: number; x1: number }; arrival: { x0: number; xm: number; x1: number };
  orderX: number; slackDays: number; tight: boolean;
}

/**
 * Horizon Ribbon geometry. Failure Horizon = RUL band from the model; Arrival Horizon = lead-time band shifted by the learned wait.
 * slackDays = failure median - arrival median. `tight` is purely geometric (arrival upper tail passes the failure lower tail).
 */
export function ribbonGeometry(i: RibbonInput, width: number, pad = 16): RibbonGeometry {
  const max = Math.max(1, i.rulHi, i.waitDays + i.leadP90) * 1.08;
  const x = (d: number) => pad + (Math.max(0, d) / max) * (width - 2 * pad);
  const a0 = i.waitDays + i.leadP10, am = i.waitDays + i.leadP50, a1 = i.waitDays + i.leadP90;
  return {
    max, x, failure: { x0: x(i.rulLo), xm: x(i.rulMean), x1: x(i.rulHi) }, arrival: { x0: x(a0), xm: x(am), x1: x(a1) },
    orderX: x(i.waitDays), slackDays: i.rulMean - am, tight: a1 > i.rulLo,
  };
}
