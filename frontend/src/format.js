// Number formats shared by the tables (Philippine conventions).
const pesoFormat = new Intl.NumberFormat('en-PH', { style: 'currency', currency: 'PHP' })
const twoDecimals = new Intl.NumberFormat('en-PH', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const upToTwoDecimals = new Intl.NumberFormat('en-PH', { maximumFractionDigits: 2 })

export const money = (n) => pesoFormat.format(n)
export const metres = (n) => twoDecimals.format(n) // lengths and areas, aligned in columns
export const qty = (n) => upToTwoDecimals.format(n) // "1,344" pcs or "2.35" m3
