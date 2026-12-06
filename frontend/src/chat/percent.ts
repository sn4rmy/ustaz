// A probability from 0 to 1 as a whole percent, e.g. 0.314 -> 31.
export function percent(p: number): number {
  return Math.round(p * 100)
}
