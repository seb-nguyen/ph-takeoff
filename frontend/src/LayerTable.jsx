import { metres } from './format.js'
import { ROLES } from './roles.js'

// One row per DXF layer with a role picker. The coloured edge of each select
// matches the layer's colour in the plan preview.
export default function LayerTable({ layers, roles, onChange }) {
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
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
