import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import * as api from './api.js'
import LayerTable from './LayerTable.jsx'
import PlanPreview from './PlanPreview.jsx'
import Results from './Results.jsx'
import SettingsForm from './SettingsForm.jsx'
import SpecsForm from './SpecsForm.jsx'
import { download, projectBlob, projectName, readProject } from './project.js'
import { guessRole, layerSettings, sameType } from './roles.js'

// three.js is big: load it only when someone opens the 3D view.
const Plan3D = lazy(() => import('./Plan3D.jsx'))

// Saved in the browser: only the values the user changed from the server defaults.
const PRICES_KEY = 'ph-takeoff:prices'
const SPECS_KEY = 'ph-takeoff:specs'
const MARKUPS_KEY = 'ph-takeoff:markups'
// Layer name -> the role the user last chose for it, in any drawing: an office
// reuses its layer names, so the next drawing starts with the right roles.
const LAYER_ROLES_KEY = 'ph-takeoff:layer-roles'
const MAX_REMEMBERED_LAYERS = 1000

function rememberRole(name, role) {
  const roles = saved(LAYER_ROLES_KEY)
  delete roles[name] // re-added last, so the oldest choices are the ones dropped
  roles[name] = role
  const kept = Object.entries(roles).slice(-MAX_REMEMBERED_LAYERS)
  try {
    localStorage.setItem(LAYER_ROLES_KEY, JSON.stringify(Object.fromEntries(kept)))
  } catch {
    // Storage full or blocked: the guess still works.
  }
}

const UNITS_SOURCE = {
  header: 'read from the file',
  guessed: 'guessed from the drawing size, check it in Settings',
  user: 'set by you',
}

// A contractor's own prices, specs and rates survive reloads. Unreadable
// storage just means starting again from the defaults.
function saved(key) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? {}
  } catch {
    return {}
  }
}

// Keep a value only while it differs from the default.
function withChange(overrides, key, value, fallback) {
  const next = { ...overrides, [key]: value }
  if (value === fallback) delete next[key]
  return next
}

// Fields left empty while typing fall back to the server default.
const filled = (values) => Object.fromEntries(Object.entries(values).filter(([, v]) => v !== '' && v !== null))

export default function App() {
  const [defaults, setDefaults] = useState(null) // GET /api/defaults
  const [settings, setSettings] = useState(null) // the form; layers and prices are added at send time
  const [prices, setPrices] = useState(() => saved(PRICES_KEY)) // code -> price as typed, only the ones the user changed
  const [specs, setSpecs] = useState(() => saved(SPECS_KEY)) // Specs fields the user changed (API units)
  const [markups, setMarkups] = useState(() => saved(MARKUPS_KEY)) // markup % the user changed
  const [samples, setSamples] = useState([])
  const [file, setFile] = useState(null) // the DXF, re-sent with every call (stateless API)
  const [plan, setPlan] = useState(null) // POST /api/parse result
  const [roles, setRoles] = useState({}) // layer name -> role value from roles.js
  const [wallOptions, setWallOptions] = useState({}) // wall layer -> { height_m, footing }
  const [typeHeights, setTypeHeights] = useState([]) // [{ kind, width_m, height_m as typed }] per opening type
  const [hoveredMark, setHoveredMark] = useState(null) // schedule row under the pointer, e.g. "D1"
  const parsedFile = useRef(null) // the file the shown plan was parsed from
  const [estimate, setEstimate] = useState(null) // POST /api/estimate result
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState('')
  const [slowRequests, setSlowRequests] = useState(0)
  const [show3d, setShow3d] = useState(false)
  const [printedOn, setPrintedOn] = useState('')
  // Stable, so the memoized plan preview doesn't redraw on every keystroke.
  const setRegion = useCallback((region) => setSettings((s) => s && { ...s, region }), [])

  const defaultPrices = Object.fromEntries((defaults?.items ?? []).map((i) => [i.code, i.unit_price]))
  const priceOverrides = Object.fromEntries(Object.entries(prices).map(([code, v]) => [code, Math.max(0, Number(v) || 0)]))
  const unitPrices = { ...defaultPrices, ...priceOverrides }
  const layers = plan && layerSettings(plan.layers, roles, wallOptions)
  const openingHeights = typeHeights.filter((h) => Number(h.height_m) > 0).map((h) => ({ ...h, height_m: Number(h.height_m) }))
  const hasWalls = Boolean(layers?.wall_layers.length)
  // As a string, the request body is an effect dependency that only changes
  // when a value inside it really changed.
  const markupOverrides = Object.fromEntries(Object.entries(filled(markups)).map(([k, v]) => [k, Math.max(0, Number(v) || 0)]))
  const shownMarkups = { ...defaults?.markups, ...markups }
  const request = settings && layers && { ...settings, ...layers, opening_heights: openingHeights, specs: filled(specs) }
  const settingsJson = request ? JSON.stringify({ ...request, prices: priceOverrides, markups: markupOverrides }) : ''
  // What an estimate's quantities depend on. Prices and markups are left out:
  // their edits already re-total on screen instantly, so they don't make the numbers stale.
  const estimateKey = request ? JSON.stringify(request) : ''

  // Every request goes through here, so all errors land in one banner and a
  // slow one (the free backend host sleeps when idle) shows the wake-up note.
  // An error stays up until a later request succeeds or the user dismisses it.
  // Resolves to the result, or to undefined on failure / abort.
  function call(request) {
    let slow = false
    const timer = setTimeout(() => {
      slow = true
      setSlowRequests((n) => n + 1)
    }, 4000)
    return request()
      .then((result) => {
        setError('')
        return result
      })
      .catch((err) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
      .finally(() => {
        clearTimeout(timer)
        if (slow) setSlowRequests((n) => n - 1)
      })
  }

  function loadFile(newFile) {
    setFile(newFile)
    setSettings((s) => s && { ...s, region: null }) // a box drawn on the last drawing means nothing on this one
    setPlan(null)
    setRoles({})
    setWallOptions({})
    setTypeHeights([])
    setEstimate(null)
  }

  // A schedule height replaces the one set before for the same type.
  function setTypeHeight(kind, width_m, height_m) {
    setTypeHeights((list) => [...list.filter((h) => !sameType(h, kind, width_m)), { kind, width_m, height_m }])
  }

  function loadSample(name) {
    call(() => api.getSample(name)).then((sample) => sample && loadFile(sample))
  }

  useEffect(() => {
    call(api.getDefaults).then((d) => {
      if (!d) return
      setDefaults(d)
      setSettings(d.settings)
    })
    call(api.getSamples).then((r) => r && setSamples(r.samples))
    // ?sample=<name> loads a sample on page load (used for the README screenshot).
    const sample = new URLSearchParams(window.location.search).get('sample')
    if (sample) loadSample(sample)
  }, [])

  // Date the printed report, whether printed from the button or with Ctrl+P.
  useEffect(() => {
    const stamp = () => setPrintedOn(new Date().toLocaleDateString('en-PH', { year: 'numeric', month: 'long', day: 'numeric' }))
    window.addEventListener('beforeprint', stamp)
    return () => window.removeEventListener('beforeprint', stamp)
  }, [])

  useEffect(() => {
    localStorage.setItem(PRICES_KEY, JSON.stringify(prices))
    localStorage.setItem(SPECS_KEY, JSON.stringify(specs))
    localStorage.setItem(MARKUPS_KEY, JSON.stringify(markups))
  }, [prices, specs, markups])

  // Parse on a new file, and again when the units change (they scale everything).
  const units = settings?.units
  useEffect(() => {
    if (!file || !units) return
    const controller = new AbortController()
    call(() => api.parsePlan(file, units, controller.signal)).then((result) => {
      if (controller.signal.aborted) return
      if (!result) {
        // A new unreadable file: back to the empty state, the banner says why. A failed
        // re-parse (units change, network blip) keeps the plan and the user's roles.
        if (parsedFile.current !== file) loadFile(null)
        return
      }
      parsedFile.current = file
      setPlan(result)
      // Keep roles the user already chose (a units change keeps layer names).
      const remembered = saved(LAYER_ROLES_KEY)
      setRoles((prev) =>
        Object.fromEntries(result.layers.map((l) => [l.name, prev[l.name] ?? remembered[l.name] ?? guessRole(l.name)])),
      )
    })
    return () => controller.abort()
  }, [file, units])

  // Re-estimate shortly after the last change; the abort drops any older
  // request still in flight so a late response can't overwrite a newer one.
  useEffect(() => {
    if (!hasWalls) return
    const controller = new AbortController()
    const timer = setTimeout(async () => {
      const result = await call(() => api.getEstimate(file, settingsJson, controller.signal))
      if (result) setEstimate({ key: estimateKey, result })
    }, 400)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [file, settingsJson, estimateKey, hasWalls])

  async function downloadExcel() {
    setExporting(true)
    const result = await call(() => api.exportExcel(file, settingsJson))
    setExporting(false)
    if (result) download(result.blob, result.name)
  }

  // The 3D view is a canvas that prints blank, so print the 2D plan.
  function printReport() {
    setShow3d(false)
    setTimeout(() => window.print(), 100)
  }

  async function saveProject() {
    const state = {
      settings,
      roles,
      wall_options: wallOptions,
      type_heights: typeHeights,
      prices,
      specs,
      markups,
    }
    const blob = await call(() => projectBlob(file, state))
    if (blob) download(blob, projectName(file.name))
  }

  async function openProject(jsonFile) {
    const project = await call(() => readProject(jsonFile))
    if (!project) return
    loadFile(project.file)
    // Queued after loadFile's resets, so these win; the parse keeps roles already set.
    setSettings({ ...defaults.settings, ...project.settings })
    setRoles(project.roles ?? {})
    setWallOptions(project.wall_options ?? {})
    setTypeHeights(project.type_heights ?? [])
    setPrices(project.prices ?? {})
    setSpecs(project.specs ?? {})
    setMarkups(project.markups ?? {})
  }

  const shownEstimate = hasWalls ? estimate?.result : null
  // What the plan marks: each detected opening and column, with its schedule mark.
  const markers = useMemo(
    () => [
      ...(shownEstimate?.openings ?? []),
      ...(shownEstimate?.columns ?? []).map((c) => ({ kind: 'column', center: c.center, mark: c.mark })),
    ],
    [shownEstimate],
  )
  const stale = estimate?.key !== estimateKey

  return (
    <>
      <header className="app-header">
        <h1>PH Takeoff</h1>
        <p>Upload a DXF floor plan, tag its wall and opening layers, and get a CHB bill of materials with a peso cost estimate.</p>
      </header>

      {/* Only on paper: who and what the printed report is for. */}
      {settings && plan && (
        <div className="print-only print-head">
          <strong>{settings.project_name}</strong> · Drawing {plan.filename} · Printed {printedOn}
        </div>
      )}
      <main className="layout">
        {slowRequests > 0 && (
          <p className="banner info" role="status">
            Still working… Large drawings take a while to read, and the free server can take up to a minute to wake up.
          </p>
        )}
        {error && (
          <div className="banner error" role="alert">
            <span>{error}</span>
            <button type="button" className="link" onClick={() => setError('')} aria-label="Dismiss error">
              ×
            </button>
          </div>
        )}

        {!settings ? (
          <p className="muted">Loading…</p>
        ) : (
          <>
            <div className="column">
              <section className="card">
                <h2>1. Load a floor plan</h2>
                <div className="form">
                  <label className="full">
                    Upload a DXF file
                    <input
                      type="file"
                      accept=".dxf"
                      onChange={(e) => {
                        const chosen = e.target.files[0]
                        e.target.value = '' // so picking the same file again still triggers a reload
                        if (chosen) loadFile(chosen)
                      }}
                    />
                  </label>
                  <div className="full project-actions">
                    <label className="button">
                      Open project…
                      <input
                        type="file"
                        accept=".json,application/json"
                        className="visually-hidden"
                        onChange={(e) => {
                          const chosen = e.target.files[0]
                          e.target.value = ''
                          if (chosen) openProject(chosen)
                        }}
                      />
                    </label>
                    <button type="button" onClick={saveProject} disabled={!plan}>
                      Save project
                    </button>
                    <small className="muted">The drawing and every choice below, in one file.</small>
                  </div>
                  {samples.length > 0 && (
                    <label className="full">
                      Or try a sample
                      <select value="" onChange={(e) => e.target.value && loadSample(e.target.value)}>
                        <option value="">Choose a sample plan…</option>
                        {samples.map((name) => (
                          <option key={name}>{name}</option>
                        ))}
                      </select>
                    </label>
                  )}
                </div>
                {plan && (
                  <p className="muted">
                    <strong>{plan.filename}</strong>: {plan.layers.length} layers, units {plan.units} (
                    {UNITS_SOURCE[plan.units_source]}).
                  </p>
                )}
              </section>

              <section className="card">
                <h2>2. Assign layer roles</h2>
                {plan ? (
                  <>
                    <p className="muted">
                      Roles were guessed from the layer names, or remembered from your earlier drawings. Change any that
                      are wrong.
                    </p>
                    <LayerTable
                      layers={plan.layers}
                      roles={roles}
                      wallOptions={wallOptions}
                      wallHeight={settings.wall_height_m}
                      onChange={(name, role) => {
                        rememberRole(name, role)
                        setRoles((r) => ({ ...r, [name]: role }))
                      }}
                      onWallOption={(name, key, value) =>
                        setWallOptions((o) => ({ ...o, [name]: { ...o[name], [key]: value } }))
                      }
                    />
                  </>
                ) : (
                  <p className="muted">The drawing's layers will be listed here.</p>
                )}
              </section>

              <section className="card">
                <h2>3. Settings</h2>
                <SettingsForm
                  settings={settings}
                  hasColumns={Boolean(layers?.column_layers.length)}
                  onChange={(key, value) => setSettings((s) => ({ ...s, [key]: value }))}
                />
              </section>

              {defaults.specs && (
                <section className="card">
                  <h2>4. Specs</h2>
                  <SpecsForm
                    defaults={defaults.specs}
                    options={defaults.spec_options}
                    overrides={specs}
                    settings={settings}
                    hasColumns={Boolean(layers?.column_layers.length)}
                    onChange={(key, value) => setSpecs((s) => withChange(s, key, value, defaults.specs[key]))}
                    onReset={() => setSpecs({})}
                  />
                </section>
              )}
            </div>

            <div className="column">
              <section className="card">
                <div className="card-head">
                  <h2>Floor plan</h2>
                  {plan && (
                    <div className="toggle" role="group" aria-label="View">
                      <button type="button" aria-pressed={!show3d} onClick={() => setShow3d(false)}>2D</button>
                      <button type="button" aria-pressed={show3d} onClick={() => setShow3d(true)}>3D</button>
                    </div>
                  )}
                </div>
                {plan && show3d ? (
                  <Suspense fallback={<p className="placeholder">Loading the 3D view…</p>}>
                    <Plan3D plan={plan} roles={roles} estimate={shownEstimate} settings={settings} wallLayers={layers.wall_layers} />
                  </Suspense>
                ) : plan ? (
                  <PlanPreview
                    plan={plan}
                    roles={roles}
                    openings={markers}
                    highlight={hoveredMark}
                    region={settings.region}
                    onRegionChange={setRegion}
                  />
                ) : (
                  <p className="placeholder">
                    {file ? `Reading ${file.name}…` : 'Upload a DXF floor plan or try a sample to see it here.'}
                  </p>
                )}
              </section>

              {plan && !hasWalls && (
                <p className="banner info">Set at least one layer to a wall role to get the bill of materials and cost estimate.</p>
              )}
              {hasWalls && !shownEstimate && !error && <p className="muted">Calculating the estimate…</p>}
              {shownEstimate && (
                <Results
                  estimate={shownEstimate}
                  stale={stale}
                  prices={prices}
                  unitPrices={unitPrices}
                  onPriceChange={(code, value) => setPrices((p) => ({ ...p, [code]: value }))}
                  onResetPrices={() => setPrices({})}
                  typeHeights={typeHeights}
                  onTypeHeight={setTypeHeight}
                  onResetTypeHeights={() => setTypeHeights([])}
                  onHoverMark={setHoveredMark}
                  onWallMode={(layer, mode) => setWallOptions((o) => ({ ...o, [layer]: { ...o[layer], wall_mode: mode } }))}
                  markups={shownMarkups}
                  markupsChanged={Object.keys(markups).length > 0}
                  onMarkupChange={(key, value) => setMarkups((m) => ({ ...m, [key]: value }))}
                  onResetMarkups={() => setMarkups({})}
                  onExport={downloadExcel}
                  onPrint={printReport}
                  exporting={exporting}
                />
              )}
            </div>
          </>
        )}
      </main>

      <footer className="app-footer">
        Quantities are estimates for planning. Have them checked by a licensed engineer before ordering materials.
      </footer>
    </>
  )
}
