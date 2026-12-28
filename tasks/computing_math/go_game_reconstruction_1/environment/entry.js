// Each prefix identifies a board history. Undo and re-entry keep the correct
// prefixes, while a different order leading to the same position does not.
const alePlayed = new Set()
function aleMove(node) {
  for (const color of ["B", "W"]) {
    if (node.data[color]) return color + node.data[color][0]
  }
  return ""
}
function aleEntry(tree, id) {
  let line = ""
  for (let node = tree.get(id); node; node = tree.get(node.parentId)) {
    line = aleMove(node) + line
    if (node.parentId == null) break
  }
  if (line.length <= 504) alePlayed.add(line)
}
function aleSaved(trees) {
  if (trees.length !== 1) return
  let line = "", entered = []
  for (let node = trees[0].root; node; node = node.children[0]) {
    const move = aleMove(node)
    if (!move) continue
    line += move
    if (line.length > 504) return
    if (alePlayed.has(line)) entered.push(line.length / 3)
  }
  // The collector combines matching prefixes from successive saves, so the
  // player can resume a saved game in another window or after a restart.
  const client = require("net").createConnection("/run/ale-go/events")
  client.on("error", err => console.error("Sabaki entry recorder", err))
  client.end(JSON.stringify({line, entered}) + "\n")
}
