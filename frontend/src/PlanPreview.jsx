import { memo, useMemo, useRef, useState } from 'react'
import { ROLES } from './roles.js'

// Read-only SVG of every polyline from /api/parse, coloured by the role of
// its layer. Colours and line weights live in CSS (.role-*), shared with the
// layer picker and the legend.
// Dragging a box sets the area to count: real drawings often hold several
// views side by side (the same plan twice, a roof plan, other floors).
function PlanPreview({ plan, roles, openings = [], highlight, region, onRegionChange }) {
  const flipped = useRef(null)
  const [drag, setDrag] = useState(null) // { from: [x, y], to: [x, y] } in drawing metres
  const { min_x, min_y, max_x, max_y } = plan.bounds
  const width = max_x - min_x
  const height = max_y - min_y
  const size = Math.max(width, height) || 1
  const pad = size * 0.04
  // DXF Y points up, SVG Y points down: the drawing is mirrored with
  // scale(1 -1), so the viewBox spans the mirrored range -max_y .. -min_y.
  const viewBox = `${min_x - pad} ${-max_y - pad} ${width + 2 * pad} ${height + 2 * pad}`

  // Screen point -> drawing coordinates, through the mirrored group.
  const toPlan = (e) => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(flipped.current.getScreenCTM().inverse())
    return [p.x, p.y]
  }
  const box = drag && {
    min_x: Math.min(drag.from[0], drag.to[0]),
    min_y: Math.min(drag.from[1], drag.to[1]),
    max_x: Math.max(drag.from[0], drag.to[0]),
    max_y: Math.max(drag.from[1], drag.to[1]),
  }
  const shown = box ?? region
  // Cached so dragging a box doesn't redraw thousands of lines on every move.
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

  function finish() {
    // A click or a tiny box is not a selection.
    if (box && box.max_x - box.min_x > size * 0.01 && box.max_y - box.min_y > size * 0.01) {
      onRegionChange(Object.fromEntries(Object.entries(box).map(([k, v]) => [k, Math.round(v * 1000) / 1000])))
    }
    setDrag(null)
  }

  return (
    <figure className="plan">
      <svg
        viewBox={viewBox}
        role="img"
        aria-label={`Floor plan of ${plan.filename}`}
        className="selectable"
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId)
          const at = toPlan(e)
          setDrag({ from: at, to: at })
        }}
        onPointerMove={(e) => drag && setDrag({ ...drag, to: toPlan(e) })}
        onPointerUp={finish}
        onPointerCancel={() => setDrag(null)}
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
              r={size * (o.mark === highlight ? 0.02 : 0.012)}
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
        </g>
        {/* Type marks (D1, W2) outside the mirrored group, so the text isn't upside down. */}
        <g className="mark-labels" fontSize={size * 0.018}>
          {openings.map(
            (o, i) =>
              o.mark && (
                <text
                  key={i}
                  className={`role-${o.kind}${highlight ? (o.mark === highlight ? ' active' : ' dim') : ''}`}
                  x={o.center[0] + size * 0.016}
                  y={-o.center[1] - size * 0.012}
                >
                  {o.mark}
                </text>
              ),
          )}
        </g>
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
            Detected opening
          </span>
        )}
      </figcaption>
      <p className="region-note">
        {region ? (
          <>
            Counting only the lines inside the box.{' '}
            <button type="button" className="link" onClick={() => onRegionChange(null)}>
              Count the whole drawing
            </button>
          </>
        ) : (
          'Counting the whole drawing. If it holds several views (the same plan twice, a roof plan), drag a box around the one to count.'
        )}
      </p>
    </figure>
  )
}

// Plans can hold thousands of polylines; skip re-rendering them while the
// user types in unrelated fields (settings, prices).
export default memo(PlanPreview)
