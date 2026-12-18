export function computeTieredMaxMp(soulPower: number): number {
  const sp = Math.max(0, Math.min(100, Math.floor(soulPower)));
  if (sp === 0) return 0;
  if (sp >= 100) return 30000;
  const tiers: Array<[number, number, number]> = [
    [1, 50, 5],
    [11, 120, 10],
    [21, 250, 15],
    [31, 450, 20],
    [41, 750, 30],
    [51, 1200, 50],
    [61, 2000, 100],
    [71, 3500, 200],
    [81, 6500, 300],
    [91, 12000, 1000],
  ];
  const idx = Math.min(9, Math.floor((sp - 1) / 10));
  const [startLv, baseMp, step] = tiers[idx];
  return baseMp + (sp - startLv) * step;
}
