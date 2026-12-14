// Each layer plays exactly one role. Choosing a CHB size *is* choosing the
// wall thickness (4" = 100 mm, 6" = 150 mm). The order here is also the
// paint order of the plan preview: ignored layers underneath, openings on top.
export const ROLES = [
  { value: 'ignore', label: 'Ignore' },
  { value: 'wall4', label: 'Wall 4" CHB (100 mm)' },
  { value: 'wall6', label: 'Wall 6" CHB (150 mm)' },
  { value: 'column', label: 'Column (RC)' },
  { value: 'door', label: 'Door' },
  { value: 'window', label: 'Window' },
]

// A first guess from common English / Filipino / Spanish layer names, so a
// typical plan needs few clicks. It's only a starting point: every role can
// be changed. Exterior walls are usually 6" CHB, interior partitions 4".
export function guessRole(layerName) {
  // Electrical layers like ELIGHTWALL (wall-mounted lights) say "wall" but aren't walls.
  if (/light|lamp|elec|switch|power/i.test(layerName)) return 'ignore'
  // "col" only as a whole word (S-COL, COLS), so COLOR or COLLAB stay ignored. Haligi / poste: Filipino.
  if (/column|columna|haligi|poste|(^|[^a-z])cols?([^a-z]|$)/i.test(layerName)) return 'column'
  if (/wall|pader|muro|chb/i.test(layerName)) return /ext|outer/i.test(layerName) ? 'wall6' : 'wall4'
  // "dr" / "win" only as word starts (A-DR, WIN-01), so a layer like DRAWING stays ignored.
  if (/door|pinto|puerta|(^|[^a-z])dr([^a-z]|$)/i.test(layerName)) return 'door'
  if (/window|(^|[^a-z])win|bintana|ventana/i.test(layerName)) return 'window'
  return 'ignore'
}

export const isWall = (role) => role === 'wall4' || role === 'wall6'

// Turns the per-layer roles into the `wall_layers` / `opening_layers` /
// `column_layers` fields of Settings, in the layer table's order. wallOptions holds a wall
// layer's own height (empty: the global wall height), footing switch and
// drawing style (empty: the one in Settings).
export function layerSettings(layers, roles, wallOptions = {}) {
  const wall_layers = []
  const opening_layers = []
  const column_layers = []
  for (const { name } of layers) {
    const role = roles[name]
    if (isWall(role)) {
      const { height_m, footing = true, wall_mode } = wallOptions[name] ?? {}
      wall_layers.push({
        layer: name,
        chb_size: role === 'wall6' ? '6in' : '4in',
        ...(Number(height_m) > 0 && { height_m: Number(height_m) }),
        footing,
        ...(wall_mode && { wall_mode }),
      })
    }
    if (role === 'door' || role === 'window') opening_layers.push({ layer: name, kind: role })
    if (role === 'column') column_layers.push({ layer: name })
  }
  return { wall_layers, opening_layers, column_layers }
}

// Same rule as the backend (takeoff.TYPE_TOLERANCE_M): a height set for an
// opening type applies to openings of its kind within 3 cm of its width.
const TYPE_TOLERANCE_M = 0.03
export const sameType = (entry, kind, width) => entry.kind === kind && Math.abs(entry.width_m - width) <= TYPE_TOLERANCE_M + 1e-9
