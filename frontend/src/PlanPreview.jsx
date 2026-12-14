import { memo } from 'react'
import { ROLES } from './roles.js'

// Read-only SVG of every polyline from /api/parse, coloured by the role of
// its layer. Colours and line weights live in CSS (.role-*), shared with the
// layer picker and the legend.
function PlanPreview({ plan, roles, openings = [] }) {
  const { min_x, min_y, max_x, max_y } = plan.bounds
  const width = max_x - min_x
  const height = max_y - min_y
  const size = Math.max(width, height) || 1
  const pad = size * 0.04
  // DXF Y points up, SVG Y points down: the drawing is mirrored with
  // scale(1 -1), so the viewBox spans the mirrored range -max_y .. -min_y.
  const viewBox = `${min_x - pad} ${-max_y - pad} ${width + 2 * pad} ${height + 2 * pad}`

  return (
    <figure className="plan">
      <svg viewBox={viewBox} role="img" aria-label={`Floor plan of ${plan.filename}`}>
        <g transform="scale(1 -1)">
          {ROLES.map(({ value }) => (
            <g key={value} className={`lines role-${value}`}>
              {plan.geometry
                .filter((g) => (roles[g.layer] ?? 'ignore') === value)
                .map((g, i) =>
                  g.closed ? <polygon key={i} points={g.points.join(' ')} /> : <polyline key={i} points={g.points.join(' ')} />,
                )}
            </g>
          ))}
          {/* Mark each detected opening so the user can check what was counted. */}
          {openings.map((o, i) => (
            <circle key={i} className={`marker role-${o.kind}`} cx={o.center[0]} cy={o.center[1]} r={size * 0.012} />
          ))}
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
    </figure>
  )
}

// Plans can hold thousands of polylines; skip re-rendering them while the
// user types in unrelated fields (settings, prices).
export default memo(PlanPreview)
