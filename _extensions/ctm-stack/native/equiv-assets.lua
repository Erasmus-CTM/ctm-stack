-- SPDX-License-Identifier: AGPL-3.0-or-later
-- The assets of the equivalence worker, for a consumer that is not a STACK card (math-exercise's equivalence reasoning cell). math-exercise loads this
-- file with dofile() from the ctm-stack installation that it finds, and calls the returned function once per page that has an equiv cell:
--
--   register({folder = <the ctm-stack extension folder>, project = <the project folder>, version = <string>}) -> packageHash, runtimeRoot
--
-- `runtimeRoot` is the folder of the staged Maxima runtime package, for the build-time check of the model answers (native/equiv-build-check.mjs).
--
-- It registers the HTML dependency "ctm-stack-equiv": the equivalence client (a script that does nothing until the first check), the worker and the
-- files that it imports, and the files of the owned Maxima runtime package. Everything is served from the site; nothing is fetched from another origin
-- when the page runs. The folder of the dependency is named after the version of this extension (ctm-stack-equiv-<version>), not the version that the
-- caller passes. (A page that also has a STACK card carries the runtime twice: the card's dependency has its own name; docs/equiv-input.md.)
local registered, registeredRoot

local function fail(message) error('ctm-stack equivalence assets: ' .. message, 0) end

-- The version of the ctm-stack extension (its _extension.yml): the folder of the dependency in the site is named after it, as the folders of
-- every other dependency are named after the version of the thing that ships the files.
local function extensionVersion(folder)
  local file = io.open(pandoc.path.join({folder, '_extension.yml'}), 'r')
  if not file then return nil end
  local text = file:read('*a')
  file:close()
  return ('\n' .. text):match('\nversion:%s*["\']?([%w%.%-%+]+)')
end

return function(spec)
  if registered then
    if spec.packageHash and registered ~= spec.packageHash then fail('a page must use one owned Maxima runtime package') end
    return registered, registeredRoot
  end
  local folder, project = spec.folder, spec.project
  if type(folder) ~= 'string' or folder == '' then fail('the ctm-stack folder is missing') end
  local python = spec.python or dofile(pandoc.path.join({folder, 'python-command.lua'})).choose(os.getenv, pandoc.system.os)
  local ok, output = pcall(pandoc.pipe, python, {pandoc.path.join({folder, 'native', 'runtime-resources.py'}), project or '.'}, '')
  if not ok then fail('the owned Maxima runtime package is not available: ' .. tostring(output)) end
  local runtime = quarto.json.decode(output)
  if type(runtime) ~= 'table' or type(runtime.root) ~= 'string' or type(runtime.files) ~= 'table' or type(runtime.packageHash) ~= 'string'
      or #runtime.packageHash ~= 64 or not runtime.packageHash:match('^[a-f0-9]+$') then
    fail('the runtime package record is invalid')
  end
  local resources = {}
  for _, name in ipairs({'equiv-worker.js', 'stack-pin.js', 'direct-runtime.js', 'browser-package.js', 'question-engine.js', 'equiv-engine.js',
      'feedback.js', 'equiv-language.json'}) do
    resources[#resources + 1] = {name = name, path = pandoc.path.join({folder, 'native', name})}
  end
  for _, name in ipairs(runtime.files) do
    if type(name) ~= 'string' or name:sub(1, 1) == '/' or name:find('\\', 1, true) or name:find('..', 1, true) or name:find('//', 1, true) then
      fail('unsafe runtime file path')
    end
    resources[#resources + 1] = {name = 'runtime-v4/' .. name, path = pandoc.path.join({runtime.root, name})}
  end
  quarto.doc.add_html_dependency({name = 'ctm-stack-equiv', version = extensionVersion(folder) or spec.version or '0',
    scripts = {{path = pandoc.path.join({folder, 'native', 'equiv-client.js'}), afterBody = true}},
    resources = resources})
  registered, registeredRoot = runtime.packageHash, runtime.root
  return registered, registeredRoot
end
