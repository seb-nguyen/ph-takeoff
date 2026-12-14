import { metres, money, qty } from './format.js'

// Money is recomputed here from the current unit prices so price edits show
// instantly. Like the server, each line is rounded to centavos before summing;
// the server stays the source of truth on the next estimate / export.
const lineAmount = (quantity, price) => Math.round(quantity * price * 100) / 100

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`

export default function Results({ estimate, stale, prices, unitPrices, onPriceChange, onResetPrices, onExport, exporting }) {
  const { walls, openings, bom, materials, warnings } = estimate
  const amountOf = (line) => lineAmount(line.quantity, unitPrices[line.code] ?? line.unit_price)
  const grandTotal = bom.reduce((sum, line) => sum + amountOf(line), 0)
  // A plain loop rather than Object.groupBy, which Safari before 17.4 lacks.
  const sections = {}
  for (const line of bom) (sections[line.section] ??= []).push(line)
  const wallTotal = (key) => walls.reduce((sum, w) => sum + w[key], 0)
  const doors = openings.filter((o) => o.kind === 'door').length
  // Dimmed while a newer estimate is on its way (or failed), so old numbers never pass for current ones.
  const card = stale ? 'card stale' : 'card'

  return (
    <>
      <section className={card} aria-busy={stale}>
        <h2>Wall takeoff</h2>
        {warnings.length > 0 && (
          <ul className="banner warn">
            {warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        )}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Layer</th>
                <th scope="col">CHB</th>
                <th scope="col" className="num">Gross length (m)</th>
                <th scope="col" className="num">Gross area (m²)</th>
                <th scope="col" className="num">Openings (m²)</th>
                <th scope="col" className="num">Net area (m²)</th>
              </tr>
            </thead>
            <tbody>
              {walls.map((w) => (
                <tr key={w.layer}>
                  <td className="layer-name">{w.layer}</td>
                  <td>{w.chb_size === '6in' ? '6"' : '4"'}</td>
                  <td className="num">{metres(w.gross_length_m)}</td>
                  <td className="num">{metres(w.gross_area_m2)}</td>
                  <td className="num">{metres(w.openings_area_m2)}</td>
                  <td className="num">{metres(w.net_area_m2)}</td>
                </tr>
              ))}
            </tbody>
            {walls.length > 1 && (
              <tfoot>
                <tr>
                  <th scope="row" colSpan={2}>Total</th>
                  <td className="num">{metres(wallTotal('gross_length_m'))}</td>
                  <td className="num">{metres(wallTotal('gross_area_m2'))}</td>
                  <td className="num">{metres(wallTotal('openings_area_m2'))}</td>
                  <td className="num">{metres(wallTotal('net_area_m2'))}</td>
                </tr>
              </tfoot>
            )}
          </table>
        </div>
        <p className="muted">
          Openings detected: {plural(doors, 'door')}, {plural(openings.length - doors, 'window')}
          {openings.length > 0 && ' (circled on the plan)'}.
        </p>
      </section>

      <section className={card} aria-busy={stale}>
        <h2>Bill of materials</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Description</th>
                <th scope="col" className="num">Qty</th>
                <th scope="col">Unit</th>
                <th scope="col" className="num">Amount</th>
              </tr>
            </thead>
            {Object.entries(sections).map(([section, lines]) => (
              <tbody key={section}>
                <tr className="section-row">
                  <th scope="rowgroup" colSpan={3}>{section}</th>
                  <td className="num">{money(lines.reduce((sum, line) => sum + amountOf(line), 0))}</td>
                </tr>
                {lines.map((line) => (
                  <tr key={line.code}>
                    <td>{line.description}</td>
                    <td className="num">{qty(line.quantity)}</td>
                    <td>{line.unit}</td>
                    <td className="num">{money(amountOf(line))}</td>
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
        </div>
      </section>

      <section className={card} aria-busy={stale}>
        <div className="card-head">
          <h2>Cost estimate</h2>
          <button type="button" onClick={onResetPrices} disabled={Object.keys(prices).length === 0}>
            Reset to default prices
          </button>
        </div>
        <p className="muted">
          Default prices are rough 2025 Metro Manila samples, not quotes. Replace them with your supplier's prices; they are
          saved in this browser.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Material</th>
                <th scope="col" className="num">Qty</th>
                <th scope="col">Unit</th>
                <th scope="col" className="num">Unit price (PHP)</th>
                <th scope="col" className="num">Amount</th>
              </tr>
            </thead>
            <tbody>
              {materials.map((m) => (
                <tr key={m.code}>
                  <td>{m.description}</td>
                  <td className="num">{qty(m.quantity)}</td>
                  <td>{m.unit}</td>
                  <td className="num">
                    <input
                      type="number"
                      className="price"
                      min="0"
                      step="0.01"
                      inputMode="decimal"
                      aria-label={`Unit price of ${m.description}, in pesos`}
                      value={prices[m.code] ?? unitPrices[m.code] ?? m.unit_price}
                      onChange={(e) => onPriceChange(m.code, e.target.value)}
                    />
                  </td>
                  <td className="num">{money(amountOf(m))}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="grand-total">
                <th scope="row" colSpan={4}>Grand total</th>
                <td className="num">{money(grandTotal)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
        <div className="actions">
          <button type="button" className="primary" onClick={onExport} disabled={exporting || stale}>
            {exporting ? 'Preparing Excel file…' : stale ? 'Updating estimate…' : 'Download Excel estimate'}
          </button>
        </div>
      </section>
    </>
  )
}
