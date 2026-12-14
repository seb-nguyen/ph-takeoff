import { memo, useEffect, useMemo, useRef, useState } from 'react'
import { ROLES } from './roles.js'

// SVG of every polyline from /api/parse, coloured by the role of its layer.
// Colours and line weights live in CSS (.role-*), shared with the layer
// picker and the legend. Scroll zooms at the pointer; the tools are:
// - Area: drag a box to count only what is inside it. Real drawings often
//   hold several views side by side (the same plan twice, a roof plan).
// - Measure: click two points, snapping to line ends and lines, to check a
//   dimension against the drawing before trusting the takeoff.
// - Pan: drag to move (the middle button pans in any tool).
const TOOLS = [
  ['select', 'Area', 'Drag a box around the part of the drawing to count'],
  ['measure', 'Measure', 'Click two points; snaps to line ends and lines'],
  ['pan', 'Pan', 'Drag to move the view'],
]
const SNAP_PX = 10
const fixed = (n, d = 3) => n.toLocaleString('en-PH', { minimumFractionDigits: d, maximumFractionDigits: d })

function PlanPreview({ plan, roles, openings = [], highlight, region, onRegionChange }) {
  const svgRef = useRef(null)
  const flipped = useRef(null)
  const { min_x, min_y, max_x, max_y } = plan.bounds
  const size = Math.max(max_x - min_x, max_y - min_y) || 1
  // DXF Y points up, SVG Y points down: the drawing is mirrored with
  // scale(1 -1), so the view spans the mirrored range -max_y .. -min_y.
  const home = useMemo(() => {
    const pad = size * 0.04
    return { x: min_x - pad, y: -max_y - pad, w: max_x - min_x + 2 * pad, h: max_y - min_y + 2 * pad }
  }, [min_x, min_y, max_x, max_y, size])
  const [view, setView] = useState(home)
  const [shownHome, setShownHome] = useState(home)
  if (shownHome !== home) {
    // A new drawing (or new units): fit it, during render rather than in an effect.
    setShownHome(home)
    setView(home)
  }
  const [tool, setTool] = useState('select')
  const [drag, setDrag] = useState(null) // { kind: 'box', from, to } | { kind: 'pan', client, view, upp }
  const [cursor, setCursor] = useState(null) // { point: [x, y], snap: 'end' | 'line' | null }
  const [measure, setMeasure] = useState(null) // { a: [x, y], b: [x, y] | null }

  // Every segment as a flat [ax, ay, bx, by, ...] array, for snapping.
  const segments = useMemo(() => {
    const out = []
    for (const g of plan.geometry) {
      const pts = g.closed ? [...g.points, g.points[0]] : g.points
      for (let i = 1; i < pts.length; i++) out.push(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1])
    }
    return Float64Array.from(out)
  }, [plan])

  // Cached so moving the pointer doesn't redraw thousands of lines.
  const lines = useMemo(
    () =>
      ROLES.map(({ value }) => (
        <g key={value} className={`lines role-${value}`}>
          {plan.geometry
            .filter((g) => (roles[g.layer] ?? 'ignore') === value)
            .map((g, i) =>
              g.closed ? <polygon key={i} points={g.points.join(' ')} /> : <polyline key={i} points={g.points.join(' ')} />,
            )}
        </g>
      )),
    [plan, roles],
  )

  // Wheel zoom around the pointer. A native listener: React's wheel handler
  // is passive, so it couldn't stop the page from scrolling instead.
  useEffect(() => {
    const svg = svgRef.current
    const onWheel = (e) => {
      e.preventDefault()
      const u = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse())
      setView((v) => {
        const f = Math.min(Math.max(Math.exp(e.deltaY * 0.0015), (size * 0.002) / v.w), (home.w * 4) / v.w)
        return { x: u.x - (u.x - v.x) * f, y: u.y - (u.y - v.y) * f, w: v.w * f, h: v.h * f }
      })
    }
    svg.addEventListener('wheel', onWheel, { passive: false })
    return () => svg.removeEventListener('wheel', onWheel)
  }, [home, size])

  useEffect(() => {
    if (!measure) return
    const onKey = (e) => e.key === 'Escape' && setMeasure(null)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [measure])

  // Screen point -> drawing coordinates, through the mirrored group; and the
  // size of one screen pixel in drawing metres.
  const toPlan = (e) => {
    const ctm = flipped.current.getScreenCTM()
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(ctm.inverse())
    return { at: [p.x, p.y], upp: 1 / ctm.a }
  }
  const pick = (e) => {
    const { at, upp } = toPlan(e)
    return tool === 'measure' ? snap(segments, at, SNAP_PX * upp) : { point: at, snap: null }
  }

  const box = drag?.kind === 'box' && {
    min_x: Math.min(drag.from[0], drag.to[0]),
    min_y: Math.min(drag.from[1], drag.to[1]),
    max_x: Math.max(drag.from[0], drag.to[0]),
    max_y: Math.max(drag.from[1], drag.to[1]),
  }
  const shown = box || region
  const vs = Math.max(view.w, view.h) // marks and labels keep their screen size at any zoom
  const end = measure && (measure.b ?? (tool === 'measure' ? cursor?.point : null))
  const distance = end && Math.hypot(end[0] - measure.a[0], end[1] - measure.a[1])

  function onPointerDown(e) {
    e.currentTarget.setPointerCapture(e.pointerId)
    if (e.button === 1 || tool === 'pan') {
      e.preventDefault()
      setDrag({ kind: 'pan', client: [e.clientX, e.clientY], view, upp: toPlan(e).upp })
    } else if (tool === 'select') {
      const { at } = toPlan(e)
      setDrag({ kind: 'box', from: at, to: at })
    } else if (tool === 'measure') {
      const { point } = pick(e)
      setMeasure((m) => (!m || m.b ? { a: point, b: null } : { ...m, b: point }))
    }
  }

  function onPointerMove(e) {
    if (drag?.kind === 'pan') {
      const [cx, cy] = drag.client
      setView({ ...drag.view, x: drag.view.x - (e.clientX - cx) * drag.upp, y: drag.view.y - (e.clientY - cy) * drag.upp })
      return
    }
    const picked = pick(e)
    setCursor(picked)
    if (drag?.kind === 'box') setDrag({ ...drag, to: picked.point })
  }

  function onPointerUp() {
    // A click or a tiny box is not a selection.
    if (box && box.max_x - box.min_x > size * 0.01 && box.max_y - box.min_y > size * 0.01) {
      onRegionChange(Object.fromEntries(Object.entries(box).map(([k, v]) => [k, Math.round(v * 1000) / 1000])))
    }
    setDrag(null)
  }

  return (
    <figure className="plan">
      <div className="plan-tools" role="toolbar" aria-label="Plan tools">
        <div className="toggle" role="group" aria-label="Tool">
          {TOOLS.map(([value, label, hint]) => (
            <button key={value} type="button" title={hint} aria-pressed={tool === value} onClick={() => setTool(value)}>
              {label}
            </button>
          ))}
        </div>
        <button type="button" onClick={() => setView(home)} title="Show the whole drawing">
          Fit
        </button>
        <span className="readout" aria-live="off">
          {cursor && `x ${fixed(cursor.point[0])}  y ${fixed(cursor.point[1])} m`}
        </span>
      </div>
      <svg
        ref={svgRef}
        viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
        role="img"
        aria-label={`Floor plan of ${plan.filename}`}
        className={`selectable tool-${drag?.kind === 'pan' ? 'panning' : tool}`}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => setDrag(null)}
        onPointerLeave={() => setCursor(null)}
        onMouseDown={(e) => e.button === 1 && e.preventDefault()} // no autoscroll on a middle-button pan
      >
        <g ref={flipped} transform="scale(1 -1)">
          {lines}
          {/* Mark each detected opening so the user can check what was counted. */}
          {openings.map((o, i) => (
            <circle
              key={i}
              className={`marker role-${o.kind}${highlight ? (o.mark === highlight ? ' active' : ' dim') : ''}`}
              cx={o.center[0]}
              cy={o.center[1]}
              r={vs * (o.mark === highlight ? 0.02 : 0.012)}
            />
          ))}
          {shown && (
            <rect
              className="region"
              x={shown.min_x}
              y={shown.min_y}
              width={shown.max_x - shown.min_x}
              height={shown.max_y - shown.min_y}
            />
          )}
          {measure && end && (
            <g className="measure">
              <line x1={measure.a[0]} y1={measure.a[1]} x2={end[0]} y2={end[1]} />
              {[measure.a, end].map(([x, y], i) => (
                <rect key={i} x={x - vs * 0.005} y={y - vs * 0.005} width={vs * 0.01} height={vs * 0.01} />
              ))}
            </g>
          )}
          {tool === 'measure' && cursor?.snap && (
            <rect
              className={`snap snap-${cursor.snap}`}
              x={cursor.point[0] - vs * 0.007}
              y={cursor.point[1] - vs * 0.007}
              width={vs * 0.014}
              height={vs * 0.014}
            />
          )}
        </g>
        {/* Text outside the mirrored group, so it isn't upside down. */}
        <g className="mark-labels" fontSize={vs * 0.018}>
          {openings.map(
            (o, i) =>
              o.mark && (
                <text
                  key={i}
                  className={`role-${o.kind}${highlight ? (o.mark === highlight ? ' active' : ' dim') : ''}`}
                  x={o.center[0] + vs * 0.016}
                  y={-o.center[1] - vs * 0.012}
                >
                  {o.mark}
                </text>
              ),
          )}
        </g>
        {distance > 0 && (
          <text
            className="measure-label"
            fontSize={vs * 0.022}
            x={(measure.a[0] + end[0]) / 2}
            y={-(measure.a[1] + end[1]) / 2 - vs * 0.012}
            textAnchor="middle"
          >
            {fixed(distance)} m
          </text>
        )}
      </svg>
      <figcaption className="legend">
        {ROLES.map((r) => (
          <span key={r.value}>
            <i className={`swatch role-${r.value}`} />
            {r.label}
          </span>
        ))}
        {openings.length > 0 && (
          <span>
            <i className="swatch-dot" />
            {openings.some((o) => o.kind === 'column') ? 'Detected opening or column' : 'Detected opening'}
          </span>
        )}
      </figcaption>
      <p className="region-note">
        {tool === 'measure' ? (
          distance > 0 ? (
            <>
              <strong>{fixed(distance)} m</strong> (Δx {fixed(Math.abs(end[0] - measure.a[0]))}, Δy{' '}
              {fixed(Math.abs(end[1] - measure.a[1]))}).{' '}
              {measure.b ? 'Click to measure again, Esc to clear.' : 'Click the second point.'}
            </>
          ) : (
            'Click two points to measure. Points snap to line ends (square) and lines (diamond).'
          )
        ) : region ? (
          <>
            Counting only the lines inside the box.{' '}
            <button type="button" className="link" onClick={() => onRegionChange(null)}>
              Count the whole drawing
            </button>
          </>
        ) : (
          'Counting the whole drawing. If it holds several views (the same plan twice, a roof plan), drag a box around the one to count. Scroll to zoom.'
        )}
      </p>
    </figure>
  )
}

// The nearest line end within tol, else the nearest point on a line within
// tol, else the point itself. segs is [ax, ay, bx, by, ...].
function snap(segs, [x, y], tol) {
  let best = null
  let bestD = tol
  for (let i = 0; i < segs.length; i += 2) {
    const d = Math.hypot(segs[i] - x, segs[i + 1] - y)
    if (d < bestD) {
      bestD = d
      best = [segs[i], segs[i + 1]]
    }
  }
  if (best) return { point: best, snap: 'end' }
  for (let i = 0; i < segs.length; i += 4) {
    const [ax, ay, bx, by] = [segs[i], segs[i + 1], segs[i + 2], segs[i + 3]]
    const dx = bx - ax
    const dy = by - ay
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)))
    const px = ax + t * dx
    const py = ay + t * dy
    const d = Math.hypot(px - x, py - y)
    if (d < bestD) {
      bestD = d
      best = [px, py]
    }
  }
  return best ? { point: best, snap: 'line' } : { point: [x, y], snap: null }
}

// Plans can hold thousands of polylines; skip re-rendering them while the
// user types in unrelated fields (settings, prices).
export default memo(PlanPreview)
