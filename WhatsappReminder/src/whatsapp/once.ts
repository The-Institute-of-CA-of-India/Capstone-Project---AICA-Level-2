/**
 * @fileoverview Ek page par ek hi zinda listener. Do listeners ek hi send message ko
 * do baar chala dete, isliye dobara inject hone par nayi copy tabhi chalti hai jab purani mar chuki ho.
 */

type Page = { __wcrAlive?: () => boolean };

export function claimPage(page: object, alive: () => boolean): boolean {
  const holder = page as Page;
  try {
    if (holder.__wcrAlive?.()) return false;
  } catch {
    // Extension reload ke baad purani copy ka context invalid ho jata hai
  }
  holder.__wcrAlive = alive;
  return true;
}
