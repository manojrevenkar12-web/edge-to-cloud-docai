const sign = (v: number, s: boolean) => (v < 0 ? "−" : s ? "+" : "");
export const num = (v: number | null | undefined, d = 0, s = false) =>
  v == null ? "–" : sign(v, s) + Math.abs(v).toLocaleString("en-GB", { maximumFractionDigits: d, minimumFractionDigits: d });
export const pct = (v: number | null | undefined, d = 0, s = false) =>
  v == null ? "–" : sign(v, s) + (100 * Math.abs(v)).toFixed(d) + "%";
export const eur = (v: number | null | undefined, d = 0) =>
  v == null ? "–" : "€" + v.toLocaleString("en-GB", { maximumFractionDigits: d, minimumFractionDigits: d });
