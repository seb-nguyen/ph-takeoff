// Each layer plays exactly one role. Choosing a CHB size *is* choosing the
// wall thickness (4" = 100 mm, 6" = 150 mm). The order here is also the
// paint order of the plan preview: ignored layers underneath, openings on top.
export const ROLES = [
  { value: 'ignore', label: 'Ignore' },
  { value: 'wall4', label: 'Wall 4" CHB (100 mm)' },
  { value: 'wall6', label: 'Wall 6" CHB (150 mm)' },
  { value: 'door', label: 'Door' },
  { value: 'window', label: 'Window' },
]

// A first guess from common English / Filipino / Spanish layer names, so a
// typical plan needs few clicks. It's only a starting point: every role can
// be changed. Exterior walls are usually 6" CHB, interior partitions 4".
export function guessRole(layerName) {
  // Electrical layers like ELIGHTWALL (wall-mounted lights) say "wall" but aren't walls.
  if (/light|lamp|elec|switch|power/i.test(layerName)) return 'ignore'
  if (/wall|pader|muro|chb/i.test(layerName)) return /ext|outer/i.test(layerName) ? 'wall6' : 'wall4'
  // "dr" / "win" only as word starts (A-DR, WIN-01), so a layer like DRAWING stays ignored.
  if (/door|pinto|puerta|(^|[^a-z])dr([^a-z]|$)/i.test(layerName)) return 'door'
  if (/window|(^|[^a-z])win|bintana|ventana/i.test(layerName)) return 'window'
  return 'ignore'
}

// Turns the per-layer roles into the `wall_layers` / `opening_layers`
// fields of Settings, in the layer table's order.
export function layerSettings(layers, roles) {
  const wall_layers = []
  const opening_layers = []
  for (const { name } of layers) {
    const role = roles[name]
    if (role === 'wall4' || role === 'wall6') wall_layers.push({ layer: name, chb_size: role === 'wall6' ? '6in' : '4in' })
    if (role === 'door' || role === 'window') opening_layers.push({ layer: name, kind: role })
  }
  return { wall_layers, opening_layers }
}
