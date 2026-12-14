import { metres } from './format.js'
import { isWall, ROLES } from './roles.js'

// One row per DXF layer with a role picker. The coloured edge of each select
// matches the layer's colour in the plan preview. A wall layer also gets its
// own height (blank: the wall height in Settings) and a footing switch, since
// interior partitions are often lower and sit on the slab without a footing.
export default function LayerTable({ layers, roles, wallOptions, wallHeight, onChange, onWallOption }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Layer</th>
            <th scope="col" className="num">Entities</th>
            <th scope="col" className="num">Length (m)</th>
            <th scope="col">Role</th>
          </tr>
        </thead>
        <tbody>
          {layers.map(({ name, entity_count, total_length_m }) => {
            const role = roles[name] ?? 'ignore'
            const options = wallOptions[name] ?? {}
            return (
              <tr key={name}>
                <td className="layer-name">{name}</td>
                <td className="num">{entity_count}</td>
                <td className="num">{metres(total_length_m)}</td>
                <td>
                  <select
                    className={`role role-${role}`}
                    aria-label={`Role of layer ${name}`}
                    value={role}
                    onChange={(e) => onChange(name, e.target.value)}
                  >
                    {ROLES.map((r) => (
                      <option key={r.value} value={r.value}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                  {isWall(role) && (
                    <div className="wall-options">
                      <label>
                        Height
                        <input
                          type="number"
                          min="0.1"
                          max="20"
                          step="0.1"
                          placeholder={wallHeight}
                          aria-label={`Wall height of layer ${name}, in metres (blank: ${wallHeight} m)`}
                          value={options.height_m ?? ''}
                          onChange={(e) => onWallOption(name, 'height_m', e.target.value)}
                        />
                        m
                      </label>
                      <label>
                        <input
                          type="checkbox"
                          checked={options.footing ?? true}
                          onChange={(e) => onWallOption(name, 'footing', e.target.checked)}
                        />
                        Footing
                      </label>
                      <label>
                        Drawn
                        <select
                          aria-label={`Drawing style of layer ${name}`}
                          value={options.wall_mode ?? ''}
                          onChange={(e) => onWallOption(name, 'wall_mode', e.target.value || undefined)}
                        >
                          <option value="">as in Settings</option>
                          <option value="double_line">double line</option>
                          <option value="centerline">centerline</option>
                        </select>
                      </label>
                    </div>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
