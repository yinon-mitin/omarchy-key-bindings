// Loads a root *.js file the way QML does (minus the .pragma line) so node can test it.
const fs = require("fs"), path = require("path")
module.exports = function load(name) {
  const file = path.join(__dirname, "..", name)
  const code = fs.readFileSync(file, "utf8").replace(/^\.pragma library\s*$/m, "")
  const mod = { exports: {} }
  const imported = {}
  const stripped = code.replace(/^\.import\s+"([^"]+)"\s+as\s+(\w+)\s*$/gm, (_, f, n) => { imported[n] = module.exports(f); return "" })
  new Function("module", ...Object.keys(imported), stripped)(mod, ...Object.values(imported))
  return mod.exports
}
