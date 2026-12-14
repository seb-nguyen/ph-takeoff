// Project specs: the factors.toml values an engineer most often changes per
// project (mix classes, rebar spacing, plaster, footing size, waste). Values
// are kept in API units (fractions, metres) and shown in friendlier ones.
// Only the fields the user changed are stored and sent; the rest stay on the
// server's defaults.

const pct = { toView: (v) => +(v * 100).toFixed(4), fromView: (v) => v / 100, min: 0, max: 50, step: 1 }
const mm = { toView: (v) => +(v * 1000).toFixed(3), fromView: (v) => v / 1000, min: 1, max: 50, step: 1 }
const m = { toView: (v) => v, fromView: (v) => v, step: 0.05 }

const GROUPS = [
  {
    title: 'Masonry',
    fields: [
      { key: 'chb_waste', label: 'CHB waste (%)', number: pct },
      { key: 'laying_mortar_class', label: 'Laying mortar', choices: 'mortar' },
    ],
  },
  {
    title: 'Plaster',
    off: (s) => !s.plaster_faces && 'No plaster faces in Settings.',
    fields: [
      { key: 'plaster_thickness_m', label: 'Thickness per face (mm)', number: mm },
      { key: 'plaster_mortar_class', label: 'Mortar', choices: 'mortar' },
    ],
  },
  {
    title: 'Reinforcement (10 mm bars)',
    fields: [
      { key: 'rebar_vertical_spacing', label: 'Vertical bars', choices: 'vertical' },
      { key: 'rebar_horizontal_every', label: 'Horizontal bars', choices: 'horizontal' },
      { key: 'rebar_bar_length_m', label: 'Commercial length', choices: 'barLength' },
      { key: 'rebar_waste', label: 'Cutting waste (%)', number: pct },
    ],
  },
  {
    title: 'Columns (RC)',
    off: (s, ctx) => !ctx.hasColumns && 'No layer has the Column role.',
    fields: [
      { key: 'column_concrete_class', label: 'Concrete', choices: 'concrete' },
      { key: 'column_main_bars', label: 'Main bars', choices: 'mainBars' },
      { key: 'column_main_bar_mm', label: 'Main bar size', choices: 'barSize' },
      { key: 'column_tie_spacing_m', label: 'Ties (10 mm) spacing (mm)', number: { ...mm, min: 50, max: 500, step: 10 } },
    ],
  },
  {
    title: 'Wall footing',
    off: (s) => !s.include_footing && 'Footing is turned off in Settings.',
    fields: [
      { key: 'footing_width_m', label: 'Width (m)', number: { ...m, min: 0.1, max: 3 } },
      { key: 'footing_thickness_m', label: 'Thickness (m)', number: { ...m, min: 0.05, max: 1 } },
      { key: 'footing_concrete_class', label: 'Concrete', choices: 'concrete' },
    ],
  },
]

function choicesFor(name, options) {
  switch (name) {
    case 'mortar':
      return options.mortar_classes.map((c) => [c.code, `Class ${c.code} (${c.mix})`])
    case 'concrete':
      return options.concrete_classes.map((c) => [c.code, `Class ${c.code} (${c.mix})`])
    case 'vertical':
      return options.rebar_vertical_spacings.map((s) => [s, `@ ${s} m on centre`])
    case 'horizontal':
      return options.rebar_horizontal_every.map((n) => [n, `Every ${n} courses (${(n * 0.2).toFixed(2)} m)`])
    case 'mainBars':
      return [4, 6, 8, 10, 12].map((n) => [n, `${n} bars`])
    case 'barSize':
      return (options.column_bar_sizes ?? []).map((d) => [d, `${d} mm`])
    default: // commercial bar lengths sold in PH hardware stores
      return [6, 7.5, 9, 12].map((l) => [l, `${l.toFixed(1)} m`])
  }
}

const NUMERIC_CHOICES = new Set(['barLength', 'mainBars', 'barSize'])

export default function SpecsForm({ defaults, options, overrides, settings, hasColumns, onChange, onReset }) {
  const changed = Object.keys(overrides).length

  return (
    <>
      <p className="muted">
        Defaults follow Fajardo and common PH practice. Match them to your plans and specs; your changes are saved in this
        browser.
      </p>
      {GROUPS.filter((group) => group.fields.every((f) => f.key in defaults)).map((group) => {
        const off = group.off?.(settings, { hasColumns })
        return (
          <fieldset key={group.title} className="specs" disabled={Boolean(off)}>
            <legend>
              {group.title}
              {off && <small> ({off})</small>}
            </legend>
            <div className="form">
              {group.fields.map(({ key, label, number, choices }) => {
                const value = overrides[key] ?? defaults[key]
                const isChanged = key in overrides && overrides[key] !== defaults[key]
                return (
                  <label key={key} className={isChanged ? 'changed' : undefined}>
                    {label}
                    {number ? (
                      <input
                        type="number"
                        min={number.min}
                        max={number.max}
                        step={number.step}
                        value={value === '' ? '' : number.toView(value)}
                        onChange={(e) => onChange(key, e.target.value === '' ? '' : number.fromView(Number(e.target.value)))}
                      />
                    ) : (
                      <select
                        value={value}
                        onChange={(e) => onChange(key, NUMERIC_CHOICES.has(choices) ? Number(e.target.value) : e.target.value)}
                      >
                        {choicesFor(choices, options).map(([v, text]) => (
                          <option key={v} value={v}>
                            {text}
                          </option>
                        ))}
                      </select>
                    )}
                  </label>
                )
              })}
            </div>
          </fieldset>
        )
      })}
      <div className="actions">
        <button type="button" onClick={onReset} disabled={!changed}>
          Reset specs to defaults
        </button>
      </div>
    </>
  )
}
