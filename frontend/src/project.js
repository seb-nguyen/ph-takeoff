// A project file: the drawing plus every choice made about it (roles, wall
// options, opening heights, settings, specs, prices, markups), so an estimate
// can be reopened, checked or handed to a colleague exactly as it was. The
// API is stateless, so the DXF travels inside the file.
const VERSION = 1
const NOT_A_PROJECT = 'This is not a PH Takeoff project file.'

export async function projectBlob(file, state) {
  const data = await new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
  const project = { app: 'ph-takeoff', version: VERSION, saved_at: new Date().toISOString(), drawing: { name: file.name, data }, ...state }
  return new Blob([JSON.stringify(project)], { type: 'application/json' })
}

export async function readProject(jsonFile) {
  let project
  try {
    project = JSON.parse(await jsonFile.text())
  } catch {
    throw new Error(NOT_A_PROJECT)
  }
  if (project?.app !== 'ph-takeoff' || !String(project.drawing?.data).startsWith('data:')) throw new Error(NOT_A_PROJECT)
  if (project.version > VERSION) throw new Error('This project was saved by a newer version of PH Takeoff. Reload the page and try again.')
  const blob = await (await fetch(project.drawing.data)).blob()
  return { ...project, file: new File([blob], project.drawing.name, { type: 'application/dxf' }) }
}

// Save a blob through the browser's download.
export function download(blob, name) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  // Revoke on the next tick: revoking synchronously can cancel the download in some browsers.
  setTimeout(() => URL.revokeObjectURL(url))
}

export const projectName = (drawingName) => `${drawingName.replace(/\.dxf$/i, '')}.takeoff.json`
