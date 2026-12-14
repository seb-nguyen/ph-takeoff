import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { metres } from './format.js'

const COLORS = { wall4: 0x94a3b8, wall6: 0x0e7490, door: 0xd97706, window: 0x2563eb, column: 0x7c3aed }
const SIZE_OF_ROLE = { wall4: '4in', wall6: '6in' }

// The plan raised to wall height: every line on a wall layer becomes a wall
// face, so the model shows exactly what was measured. Above doors and around
// windows the wall is filled back in (the add-back in the takeoff), and the
// openings themselves are see-through panes. Click a wall or an opening to
// see the numbers behind it.
// DXF (x, y) maps to three.js (x, -z); height is +y.
export default function Plan3D({ plan, roles, estimate, settings, wallLayers }) {
  const mount = useRef(null)
  const view = useRef(null) // { scene, camera, renderer, controls, content }
  const [picked, setPicked] = useState(null)

  // Renderer, camera and controls live as long as the component.
  useEffect(() => {
    const el = mount.current
    const renderer = new THREE.WebGLRenderer({ antialias: true })
    renderer.setPixelRatio(window.devicePixelRatio)
    el.appendChild(renderer.domElement)
    const scene = new THREE.Scene()
    scene.background = new THREE.Color(0xf8fafc)
    scene.add(new THREE.HemisphereLight(0xffffff, 0x94a3b8, 2))
    const sun = new THREE.DirectionalLight(0xffffff, 1.5)
    sun.position.set(-1, 2, 1.5)
    scene.add(sun)
    const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 2000)
    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    view.current = { scene, camera, renderer, controls, content: null, framed: false }

    const resize = () => {
      const { clientWidth: w, clientHeight: h } = el
      renderer.setSize(w, h)
      camera.aspect = w / h
      camera.updateProjectionMatrix()
    }
    const observer = new ResizeObserver(resize)
    observer.observe(el)
    renderer.setAnimationLoop(() => {
      controls.update()
      renderer.render(scene, camera)
    })

    // A click (not the end of a drag) picks the nearest wall or opening.
    let down = null
    const onDown = (e) => (down = [e.clientX, e.clientY])
    const onUp = (e) => {
      if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return
      const box = renderer.domElement.getBoundingClientRect()
      const pointer = new THREE.Vector2(((e.clientX - box.left) / box.width) * 2 - 1, -((e.clientY - box.top) / box.height) * 2 + 1)
      const ray = new THREE.Raycaster()
      ray.setFromCamera(pointer, camera)
      const hit = view.current.content && ray.intersectObjects(view.current.content.children).find((h) => h.object.userData.pick)
      setPicked(hit ? hit.object.userData.pick : null)
    }
    renderer.domElement.addEventListener('pointerdown', onDown)
    renderer.domElement.addEventListener('pointerup', onUp)

    return () => {
      observer.disconnect()
      renderer.setAnimationLoop(null)
      controls.dispose()
      disposeTree(scene)
      renderer.dispose()
      renderer.domElement.remove()
    }
  }, [])

  // Rebuild the model whenever the drawing, roles, estimate or heights change.
  const { wall_height_m: wallH, door_height_m: doorH, window_height_m: windowH, region } = settings
  // Each wall layer's own height, as a string so the effect reruns only when one changes.
  const heights = JSON.stringify(Object.fromEntries(wallLayers.map((w) => [w.layer, w.height_m ?? wallH])))
  useEffect(() => {
    const heightOf = JSON.parse(heights)
    const v = view.current
    if (v.content) {
      v.scene.remove(v.content)
      disposeTree(v.content)
    }
    const { min_x, min_y, max_x, max_y } = region ?? plan.bounds
    // Same rule as the backend: a line counts if the centre of its box is inside the area.
    const inside = (pts) => {
      if (!region) return true
      const xs = pts.map((p) => p[0])
      const ys = pts.map((p) => p[1])
      const x = (Math.min(...xs) + Math.max(...xs)) / 2
      const y = (Math.min(...ys) + Math.max(...ys)) / 2
      return x >= min_x && x <= max_x && y >= min_y && y <= max_y
    }
    const cx = (min_x + max_x) / 2
    const cy = (min_y + max_y) / 2
    const at = (x, y) => [x - cx, -(y - cy)] // plan point -> three.js (x, z), centred
    const content = new THREE.Group()

    // One mesh per wall layer: two triangles per drawn segment.
    const byLayer = {}
    for (const g of plan.geometry) {
      if (!SIZE_OF_ROLE[roles[g.layer]] || !inside(g.points)) continue
      const pts = g.closed ? [...g.points, g.points[0]] : g.points
      const pos = (byLayer[g.layer] ??= [])
      const h = heightOf[g.layer] ?? wallH
      for (let i = 1; i < pts.length; i++) {
        const [ax, az] = at(...pts[i - 1])
        const [bx, bz] = at(...pts[i])
        pos.push(ax, 0, az, bx, 0, bz, bx, h, bz, ax, 0, az, bx, h, bz, ax, h, az)
      }
    }
    for (const [layer, pos] of Object.entries(byLayer)) {
      const geom = new THREE.BufferGeometry()
      geom.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
      geom.computeVertexNormals()
      const mesh = new THREE.Mesh(geom, wallMaterial(COLORS[roles[layer]]))
      mesh.userData.pick = { type: 'wall', layer, chb: SIZE_OF_ROLE[roles[layer]] }
      content.add(mesh)
    }

    // Openings: wall filled back in above (and below, for windows), plus a pane.
    // Window heads line up with door heads, the usual practice; a plan has no sill heights.
    for (const o of estimate?.openings ?? []) {
      if (!o.span) continue
      const [[x0, y0], [x1, y1]] = o.span
      const [ax, az] = at(x0, y0)
      const [bx, bz] = at(x1, y1)
      const length = Math.hypot(bx - ax, bz - az)
      const angle = -Math.atan2(bz - az, bx - ax)
      const color = COLORS[roles[o.wall_layer]] ?? COLORS.wall4
      const wallTop = heightOf[o.wall_layer] ?? wallH
      const bottom = o.kind === 'door' ? 0 : Math.max(Math.min(doorH, wallTop) - o.height_m, 0)
      const top = bottom + o.height_m
      const block = (y0b, y1b, material, depth, pick) => {
        if (y1b - y0b < 1e-3) return
        const mesh = new THREE.Mesh(new THREE.BoxGeometry(length, y1b - y0b, depth), material)
        mesh.position.set((ax + bx) / 2, (y0b + y1b) / 2, (az + bz) / 2)
        mesh.rotation.y = angle
        if (pick) mesh.userData.pick = pick
        content.add(mesh)
      }
      const wallPick = { type: 'wall', layer: o.wall_layer, chb: SIZE_OF_ROLE[roles[o.wall_layer]] }
      block(top, wallTop, wallMaterial(color), o.thickness_m, wallPick)
      block(0, bottom, wallMaterial(color), o.thickness_m, wallPick)
      const pane = new THREE.MeshLambertMaterial({ color: COLORS[o.kind], transparent: true, opacity: 0.35, side: THREE.DoubleSide })
      block(bottom, top, pane, 0.03, { type: 'opening', opening: o })
    }

    // Columns: solid boxes (cylinders when round), as tall as the takeoff counted them.
    for (const c of estimate?.columns ?? []) {
      const [x, z] = at(...c.center)
      const geom =
        c.shape === 'round'
          ? new THREE.CylinderGeometry(c.width_m / 2, c.width_m / 2, c.height_m, 24)
          : new THREE.BoxGeometry(c.width_m, c.height_m, c.depth_m)
      const mesh = new THREE.Mesh(geom, new THREE.MeshLambertMaterial({ color: COLORS.column }))
      mesh.position.set(x, c.height_m / 2, z)
      mesh.rotation.y = (c.angle_deg * Math.PI) / 180
      mesh.userData.pick = { type: 'column', column: c }
      content.add(mesh)
    }

    // 1 m grid under the plan, for scale.
    const size = Math.max(max_x - min_x, max_y - min_y, 1)
    const cells = Math.ceil(size) + 2
    const grid = new THREE.GridHelper(cells, cells, 0xcbd5e1, 0xe2e8f0)
    content.add(grid)

    v.scene.add(content)
    v.content = content
    // Frame the plan once per drawing; later rebuilds keep the user's view.
    if (v.framed !== (region ?? plan)) {
      // Small plans need extra distance for the wall height to fit in view.
      v.camera.position.set(0.55, 0.65, 0.75).multiplyScalar(size * 1.6 + 4)
      v.controls.target.set(0, wallH / 3, 0)
      v.framed = region ?? plan
    }
  }, [plan, roles, estimate, wallH, doorH, windowH, region, heights])

  return (
    <figure className="plan plan-3d">
      <div ref={mount} className="viewport" aria-label={`3D model of ${plan.filename}`} role="img" />
      <figcaption className="legend">
        <span><i className="swatch" style={{ '--c': '#94a3b8' }} />4" CHB wall</span>
        <span><i className="swatch" style={{ '--c': '#0e7490' }} />6" CHB wall</span>
        <span><i className="swatch role-door" />Door</span>
        <span><i className="swatch role-window" />Window</span>
        {estimate?.columns?.length > 0 && <span><i className="swatch role-column" />Column</span>}
        <span className="muted">Drag to orbit, scroll to zoom, click a wall, opening or column. Grid: 1 m.</span>
      </figcaption>
      <Picked pick={picked} walls={estimate?.walls ?? []} />
    </figure>
  )
}

function Picked({ pick, walls }) {
  if (!pick) return null
  if (pick.type === 'opening') {
    const o = pick.opening
    return (
      <p className="picked">
        <strong>
          {o.kind === 'door' ? 'Door' : 'Window'} {o.mark}
        </strong>{' '}
        on {o.layer}: {metres(o.width_m)} m wide × {metres(o.height_m)} m
        high = <strong>{metres(o.area_m2)} m²</strong> deducted from {o.wall_layer}.
      </p>
    )
  }
  if (pick.type === 'column') {
    const c = pick.column
    const size = c.shape === 'round' ? `⌀ ${mm(c.width_m)}` : `${mm(c.width_m)} × ${mm(c.depth_m)}`
    return (
      <p className="picked">
        <strong>Column {c.mark}</strong> on {c.layer}: {size} mm × {metres(c.height_m)} m high ={' '}
        <strong>{c.volume_m3.toFixed(3)} m³</strong> of concrete.
      </p>
    )
  }
  const w = walls.find((x) => x.layer === pick.layer)
  if (!w) return <p className="picked"><strong>{pick.layer}</strong>: calculating…</p>
  return (
    <p className="picked">
      <strong>{pick.layer}</strong> ({pick.chb === '6in' ? '6"' : '4"'} CHB): drawn {metres(w.drawn_length_m)} m + openings ={' '}
      {metres(w.gross_length_m)} m × {metres(w.height_m)} m = {metres(w.gross_area_m2)} m² − {metres(w.openings_area_m2)} m²
      openings = <strong>{metres(w.net_area_m2)} m² net</strong>.
    </p>
  )
}

const mm = (m) => Math.round(m * 1000)

function wallMaterial(color) {
  return new THREE.MeshLambertMaterial({ color, side: THREE.DoubleSide })
}

function disposeTree(root) {
  root.traverse((o) => {
    o.geometry?.dispose()
    o.material?.dispose()
  })
}
