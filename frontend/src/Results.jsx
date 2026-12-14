import { useState } from 'react'
import { costSummary, MARKUPS } from './costs.js'
import { metres, money, qty } from './format.js'
import { sameType } from './roles.js'

// Money is recomputed here from the current unit prices so price edits show
// instantly. Like the server, each line is rounded to centavos before summing;
// the server stays the source of truth on the next estimate / export.
const lineAmount = (quantity, price) => Math.round(quantity * price * 100) / 100

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`

const typedHeight = (typeHeights, type) => typeHeights.find((h) => sameType(h, type.kind, type.width_m))?.height_m

export default function Results({
  estimate,
  stale,
  prices,
  unitPrices,
  onPriceChange,
  onResetPrices,
  typeHeights,
  onTypeHeight,
  onResetTypeHeights,
  onHoverMark,
  onWallMode,
  markups,
  markupsChanged,
  onMarkupChange,
  onResetMarkups,
  onExport,
  onPrint,
  exporting,
}) {
  const [splitHover, setSplitHover] = useState(null) // the part of the cost bar under the pointer
  // `?? []`: the frontend and API deploy separately, so tolerate an API a version behind.
  const { walls, openings, bom, materials, warnings, opening_types: openingTypes = [], column_types: columnTypes = [] } =
    estimate
  const amountOf = (line) => lineAmount(line.quantity, unitPrices[line.code] ?? line.unit_price)
  const grandTotal = bom.reduce((sum, line) => sum + amountOf(line), 0)
  // A plain loop rather than Object.groupBy, which Safari before 17.4 lacks.
  const sections = {}
  for (const line of bom) (sections[line.section] ??= []).push(line)
  const wallTotal = (key) => walls.reduce((sum, w) => sum + w[key], 0)
  // Layers whose geometry shows another drawing style than the one they were measured in.
  const styleFixes = Object.entries(estimate.detected_wall_modes ?? {}).filter(
    ([layer, mode]) => mode && walls.find((w) => w.layer === layer)?.wall_mode !== mode,
  )
  const netArea = wallTotal('net_area_m2')
  const cost = costSummary(grandTotal, markups, netArea)
  // The amount each markup row adds.
  const markupAmount = { labor_pct: cost.labor, contingency_pct: cost.contingency, overhead_profit_pct: cost.overheadProfit, vat_pct: cost.vat }
  // The parts of the total, in row order; each one's colour is a fixed categorical slot.
  const parts = [
    { row: 'A', name: 'Materials', amount: cost.materials },
    ...MARKUPS.map((m) => ({ row: m.row, name: m.label, amount: markupAmount[m.key] })),
  ].map((part, i) => ({ ...part, slot: i + 1, share: cost.total > 0 ? (part.amount / cost.total) * 100 : 0 }))
  const slotOf = Object.fromEntries(parts.map((part) => [part.row, part.slot]))
  const describe = (part) => `${part.name}: ${money(part.amount)} (${part.share.toFixed(1)}%)`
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
        {styleFixes.length > 0 && (
          <div className="fixes">
            {styleFixes.map(([layer, mode]) => (
              <button key={layer} type="button" onClick={() => onWallMode(layer, mode)}>
                Measure {layer} {mode === 'centerline' ? 'as centerlines' : 'as double lines'}
              </button>
            ))}
          </div>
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

      {openingTypes.length > 0 && (
        <section className={card} aria-busy={stale}>
          <div className="card-head">
            <h2>Door and window schedule</h2>
            <button type="button" onClick={onResetTypeHeights} disabled={typeHeights.length === 0}>
              Reset heights
            </button>
          </div>
          <p className="muted">
            Openings of the same kind and width are one type. A plan has no heights, so set each type's height from the
            plans' schedule (e.g. 0.60 m for toilet windows). Point at a row to find its openings on the plan.
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Mark</th>
                  <th scope="col">Kind</th>
                  <th scope="col" className="num">Width (m)</th>
                  <th scope="col" className="num">Height (m)</th>
                  <th scope="col" className="num">Qty</th>
                  <th scope="col" className="num">Area (m²)</th>
                </tr>
              </thead>
              <tbody>
                {openingTypes.map((type) => (
                  <tr
                    key={type.mark}
                    className="schedule-row"
                    onPointerEnter={() => onHoverMark(type.mark)}
                    onPointerLeave={() => onHoverMark(null)}
                  >
                    <th scope="row" className={`mark role-${type.kind}`}>
                      {type.mark}
                    </th>
                    <td>{type.kind === 'door' ? 'Door' : 'Window'}</td>
                    <td className="num">{metres(type.width_m)}</td>
                    <td className="num">
                      <input
                        type="number"
                        className="pct"
                        min="0.1"
                        max="10"
                        step="0.05"
                        aria-label={`Height of ${type.mark}, in metres`}
                        value={typedHeight(typeHeights, type) ?? type.height_m}
                        onFocus={() => onHoverMark(type.mark)}
                        onChange={(e) => onTypeHeight(type.kind, type.width_m, e.target.value)}
                      />
                    </td>
                    <td className="num">{type.count}</td>
                    <td className="num">{metres(type.area_m2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {columnTypes.length > 0 && (
        <section className={card} aria-busy={stale}>
          <h2>Column schedule</h2>
          <p className="muted">
            Columns of the same shape and size are one type. Bars and ties follow the Columns specs; check them against
            the structural plans. Point at a row to find its columns on the plan.
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Mark</th>
                  <th scope="col">Size (mm)</th>
                  <th scope="col" className="num">Height (m)</th>
                  <th scope="col" className="num">Qty</th>
                  <th scope="col" className="num">Concrete (m³)</th>
                </tr>
              </thead>
              <tbody>
                {columnTypes.map((type) => (
                  <tr
                    key={type.mark}
                    className="schedule-row"
                    tabIndex={0}
                    onPointerEnter={() => onHoverMark(type.mark)}
                    onPointerLeave={() => onHoverMark(null)}
                    onFocus={() => onHoverMark(type.mark)}
                    onBlur={() => onHoverMark(null)}
                  >
                    <th scope="row" className="mark role-column">
                      {type.mark}
                    </th>
                    <td>{columnSize(type)}</td>
                    <td className="num">{metres(type.height_m)}</td>
                    <td className="num">{type.count}</td>
                    <td className="num">{qty3(type.volume_m3)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row" colSpan={3}>
                    Total
                  </th>
                  <td className="num">{columnTypes.reduce((n, t) => n + t.count, 0)}</td>
                  <td className="num">{qty3(columnTypes.reduce((v, t) => v + t.volume_m3, 0))}</td>
                </tr>
              </tfoot>
            </table>
          </div>
        </section>
      )}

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
                <th scope="row" colSpan={4}>Total materials cost</th>
                <td className="num">{money(grandTotal)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </section>

      <section className={card} aria-busy={stale}>
        <div className="card-head">
          <h2>Project cost</h2>
          <button type="button" onClick={onResetMarkups} disabled={!markupsChanged}>
            Reset to default rates
          </button>
        </div>
        <p className="muted">Labor and markups on top of the materials, the way a contractor prices the job. Set any rate to 0.</p>
        {cost.total > 0 && (
          <div className="cost-split">
            <div className="split-bar" role="img" aria-label={`Total project cost split: ${parts.map(describe).join('; ')}`}>
              {parts
                .filter((part) => part.amount > 0)
                .map((part) => (
                  <span
                    key={part.row}
                    className={`series-${part.slot}`}
                    style={{ flexGrow: part.amount }}
                    tabIndex={0}
                    aria-label={describe(part)}
                    onPointerEnter={() => setSplitHover(part)}
                    onPointerLeave={() => setSplitHover(null)}
                    onFocus={() => setSplitHover(part)}
                    onBlur={() => setSplitHover(null)}
                  />
                ))}
            </div>
            <p className="split-readout muted" aria-live="polite">
              {splitHover ? describe(splitHover) : 'Point at the bar to see each part of the total.'}
            </p>
          </div>
        )}
        <div className="table-wrap">
          <table className="cost-summary">
            <tbody>
              <tr>
                <th scope="row">
                  <i className={`swatch-block series-${slotOf.A}`} />A
                </th>
                <td>Materials</td>
                <td />
                <td className="num">{money(cost.materials)}</td>
              </tr>
              {MARKUPS.map(({ key, row, label, base, hint }) => (
                <MarkupRows key={key} row={key} cost={cost}>
                  <tr>
                    <th scope="row">
                      <i className={`swatch-block series-${slotOf[row]}`} />
                      {row}
                    </th>
                    <td>
                      {label} <span className="muted">(% of {base}{hint ? `; ${hint}` : ''})</span>
                    </td>
                    <td className="num">
                      <input
                        type="number"
                        className="pct"
                        min="0"
                        max="200"
                        step="0.5"
                        aria-label={`${label}, percent of ${base}`}
                        value={markups[key]}
                        onChange={(e) => onMarkupChange(key, e.target.value)}
                      />{' '}
                      %
                    </td>
                    <td className="num">{money(markupAmount[key])}</td>
                  </tr>
                </MarkupRows>
              ))}
            </tbody>
            <tfoot>
              <tr className="grand-total">
                <th scope="row" colSpan={3}>Total project cost</th>
                <td className="num">{money(cost.total)}</td>
              </tr>
              {cost.perM2 !== null && (
                <tr>
                  <td colSpan={3} className="muted">
                    Per m² of net wall area ({metres(netArea)} m²)
                  </td>
                  <td className="num">{money(cost.perM2)}</td>
                </tr>
              )}
            </tfoot>
          </table>
        </div>
        <div className="actions">
          <button type="button" onClick={onPrint} disabled={stale}>
            Print report
          </button>
          <button type="button" className="primary" onClick={onExport} disabled={exporting || stale}>
            {exporting ? 'Preparing Excel file…' : stale ? 'Updating estimate…' : 'Download Excel estimate'}
          </button>
        </div>
      </section>
    </>
  )
}

// The running subtotals sit between the markup rows: C after labor, F after overhead and profit.
function MarkupRows({ row, cost, children }) {
  const after = {
    labor_pct: ['C', 'Direct cost (A + B)', cost.direct],
    overhead_profit_pct: ['F', 'Subtotal (C + D + E)', cost.subtotal],
  }[row]
  return (
    <>
      {children}
      {after && (
        <tr className="subtotal-row">
          <th scope="row">{after[0]}</th>
          <td>{after[1]}</td>
          <td />
          <td className="num">{money(after[2])}</td>
        </tr>
      )}
    </>
  )
}

// 250 × 250, or ⌀ 300 for a round column; sides to the nearest 5 mm, as columns are specified.
function columnSize(c) {
  const mm = (m) => Math.round((m * 1000) / 5) * 5
  return c.shape === 'round' ? `⌀ ${mm(c.width_m)}` : `${mm(c.width_m)} × ${mm(c.depth_m)}`
}

const qty3 = (n) => n.toLocaleString('en-PH', { minimumFractionDigits: 3, maximumFractionDigits: 3 })
