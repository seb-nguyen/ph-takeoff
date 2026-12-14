// Materials -> total project cost, the same steps as the backend's
// bom.cost_summary (and the Excel formulas), so edits re-total instantly.
// Each amount is rounded to centavos, like the server.
const centavos = (n) => Math.round(n * 100) / 100

export const MARKUPS = [
  { key: 'labor_pct', row: 'B', label: 'Labor', base: 'A', hint: 'masons and helpers' },
  { key: 'contingency_pct', row: 'D', label: 'Contingency', base: 'C' },
  { key: 'overhead_profit_pct', row: 'E', label: 'Overhead and profit', base: 'C', hint: '0 if done by your own crew' },
  { key: 'vat_pct', row: 'G', label: 'VAT', base: 'F', hint: '0 if the contractor is not VAT-registered' },
]

export function costSummary(materials, pct, netArea) {
  const rate = (key) => (Number(pct[key]) || 0) / 100
  const a = centavos(materials)
  const labor = centavos(a * rate('labor_pct'))
  const direct = centavos(a + labor)
  const contingency = centavos(direct * rate('contingency_pct'))
  const overheadProfit = centavos(direct * rate('overhead_profit_pct'))
  const subtotal = centavos(direct + contingency + overheadProfit)
  const vat = centavos(subtotal * rate('vat_pct'))
  const total = centavos(subtotal + vat)
  return {
    materials: a,
    labor,
    direct,
    contingency,
    overheadProfit,
    subtotal,
    vat,
    total,
    perM2: netArea > 0 ? centavos(total / netArea) : null,
  }
}
