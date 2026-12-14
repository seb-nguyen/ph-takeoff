const UNITS = [
  ['auto', 'Auto-detect'],
  ['mm', 'Millimetres (mm)'],
  ['cm', 'Centimetres (cm)'],
  ['m', 'Metres (m)'],
  ['in', 'Inches (in)'],
  ['ft', 'Feet (ft)'],
]

// The Settings fields a user sets by hand (layers and prices are set
// elsewhere). Field names match API_CONTRACT.md section 2.
export default function SettingsForm({ settings: s, hasColumns, onChange }) {
  // An emptied number field stays '' rather than snapping to 0 while the
  // user retypes; if it is sent that way, the server's message says why.
  const number = (key) => (e) => onChange(key, e.target.value === '' ? '' : Number(e.target.value))

  return (
    <div className="form">
      <label className="full">
        Project name
        <input type="text" maxLength={200} value={s.project_name} onChange={(e) => onChange('project_name', e.target.value)} />
      </label>
      <label>
        Drawing units
        <select value={s.units} onChange={(e) => onChange('units', e.target.value)}>
          {UNITS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label>
        Wall height (m)
        <input type="number" min="0.1" max="20" step="0.1" value={s.wall_height_m} onChange={number('wall_height_m')} />
      </label>
      {hasColumns && 'column_height_m' in s && (
        <label>
          Column height (m)
          <input
            type="number"
            min="0.1"
            max="20"
            step="0.1"
            placeholder={`${s.wall_height_m} (wall height)`}
            value={s.column_height_m ?? ''}
            onChange={(e) => onChange('column_height_m', e.target.value === '' ? null : Number(e.target.value))}
          />
        </label>
      )}
      <label className="full">
        Wall drawing style
        <select value={s.wall_mode} onChange={(e) => onChange('wall_mode', e.target.value)}>
          <option value="double_line">Both faces drawn (double line)</option>
          <option value="centerline">Centerline</option>
        </select>
      </label>
      <label className="check full">
        <input
          type="checkbox"
          checked={s.openings_break_walls}
          onChange={(e) => onChange('openings_break_walls', e.target.checked)}
        />
        <span>
          Wall lines stop at doors/windows
          <small>Adds each opening's width back to the wall before its area is subtracted.</small>
        </span>
      </label>
      <label>
        Door height (m)
        <input type="number" min="0.1" max="10" step="0.05" value={s.door_height_m} onChange={number('door_height_m')} />
      </label>
      <label>
        Window height (m)
        <input type="number" min="0.1" max="10" step="0.05" value={s.window_height_m} onChange={number('window_height_m')} />
      </label>
      <label>
        Plaster faces
        <select value={s.plaster_faces} onChange={(e) => onChange('plaster_faces', Number(e.target.value))}>
          <option value={0}>0 (no plaster)</option>
          <option value={1}>1 face</option>
          <option value={2}>2 faces</option>
        </select>
      </label>
      <label className="check full">
        <input type="checkbox" checked={s.include_footing} onChange={(e) => onChange('include_footing', e.target.checked)} />
        <span>Include wall footing (adds gravel)</span>
      </label>
    </div>
  )
}
