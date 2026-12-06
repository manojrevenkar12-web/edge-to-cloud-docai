export type CI = { mean: number | null; lo: number | null; hi: number | null; n: number };
export type SweepRow = { factor: number; docs_per_day: number; designs: Record<string, Record<string, number>> };
export type Split = {
  split: string;
  seeds: number[];
  designs: Record<string, Record<string, CI>>;
  paired: Record<string, CI>;
  models: Record<string, CI>;
  reading: Record<string, Record<string, CI>>;
  gate: { cls: number; ocr: number; accept: number; silent: number };
  arrivals: CI;
  sweep?: SweepRow[];
};
export type Claim = { id: string; owner: string; claim: string; value: number | boolean | null; against: number | boolean | null; passed: boolean };
export type Report = {
  primary: "dev" | "heldout";
  dev: Split;
  heldout: Split | null;
  claims: Claim[];
  names: Record<string, string>;
  what: Record<string, string>;
  quality: Record<string, string>;
};
