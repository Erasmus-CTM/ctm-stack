-- The `#|` options of a STACK card and the keys of the `stack:` section that options.yml lists, and a check of the options a card sets.
--
-- options.yml is the one list of options (tests/test_options.py compares it with the code). A `#|` option that is not in it is a
-- misspelling or an option that does not exist, and the card would be built without it: `#| feedbak: false` leaves the Feedback
-- button on. unknown(opts, text) names such options; ctm-stack.lua reports each one as a Quarto warning, which
-- `ctm-assessment: strict: true` turns into a stop. settingsKeys(text, section) is the list of keys that ctm-stack.lua gives to
-- ctm.settings.declare, so that ctm-libs reports a misspelt key under `stack:` in the same way.
--
-- The reading of options.yml and the suggestion of the nearest option are those of math-exercise's option-names.lua.
local M = {}

-- The entries of options.yml: {key, where, section} for every `- key:` line and the `where:` and `section:` lines under it.
-- A file with Windows line ends (a course copied from Windows and built elsewhere) reads the same: each line loses its `\r`.
local function entries(text)
  local list, entry = {}, nil
  for line in (text .. "\n"):gmatch("([^\n]*)\n") do
    line = line:gsub("\r$", "")
    local name = line:match("^%s*%-%s*key:%s*([%w%-]+)%s*$")
    if name then
      entry = {key = name}
      list[#list + 1] = entry
    elseif entry then
      local field, value = line:match("^%s+(%a+):%s*([%w%-]+)%s*$")
      if field == "where" or field == "section" then entry[field] = value end
    end
  end
  return list
end

-- The `#|` options of a card: the `where: cell` keys, as a set.
function M.cellKeys(text)
  local keys = {}
  for _, entry in ipairs(entries(text)) do
    if entry.where == "cell" then keys[entry.key] = true end
  end
  return keys
end

-- The keys of a settings section (`where: settings`, and `section:` that section when the entry names one), sorted.
function M.settingsKeys(text, section)
  local keys, seen = {}, {}
  for _, entry in ipairs(entries(text)) do
    if entry.where == "settings" and (entry.section == nil or entry.section == section) and not seen[entry.key] then
      seen[entry.key] = true
      keys[#keys + 1] = entry.key
    end
  end
  table.sort(keys)
  return keys
end

local function distance(a, b)
  local previous = {}
  for j = 0, #b do previous[j] = j end
  for i = 1, #a do
    local row = {[0] = i}
    for j = 1, #b do
      local cost = a:sub(i, i) == b:sub(j, j) and 0 or 1
      row[j] = math.min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + cost)
    end
    previous = row
  end
  return previous[#b]
end

-- The listed option closest to a name, when it is at most two edits away (and at most half the name's length).
function M.closest(name, keys)
  local best, bestDistance
  for key in pairs(keys) do
    local d = distance(name, key)
    if not bestDistance or d < bestDistance or (d == bestDistance and key < best) then best, bestDistance = key, d end
  end
  if best and bestDistance <= 2 and bestDistance * 2 <= #name then return best end
  return nil
end

-- The names in opts that options.yml does not list, sorted, each with the listed option it looks like (or nil).
-- `text` is the content of options.yml.
function M.unknown(opts, text)
  local keys = M.cellKeys(text)
  if next(keys) == nil then return {} end -- options.yml unreadable: say nothing rather than everything
  local names = {}
  for name in pairs(opts) do
    if not keys[name] then names[#names + 1] = name end
  end
  table.sort(names)
  local found = {}
  for _, name in ipairs(names) do found[#found + 1] = {name = name, suggestion = M.closest(name, keys)} end
  return found
end

return M
