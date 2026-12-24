-- The printed form of a question text, given on standard input: quarto pandoc lua tests/print_html.lua EXTENSION FORMAT WRITER.
-- [[input:NAME]] is a line to write on, [[radio:NAME]] a choice of two, [[steps:NAME]] steps to put in order. The warnings go to standard error.
local folder, format, writer = arg[1], arg[2], arg[3]
quarto = {base64 = {encode = function(text) return (text:gsub('%W', '')) end}, doc = {is_format = function(name) return name == format end, use_latex_package = function() end},
  utils = {resolve_path = function(name) return folder .. '/' .. name end}}
local function option(name) return '<div class="option"><label><input type="radio" value="' .. name .. '"> <span class="stack-choice-label">' .. name .. '</span></label></div>' end
local steps = pandoc.json.encode({mode = 'proof', items = {{key = 'a', text = 'First step'}, {key = 'b', text = 'Second step'}}}):gsub('"', '&quot;')
local MARKUP = {input = '<input class="stack-answer" size="15">', radio = '<div class="stack-answer stack-choice" data-choice="radio">' .. option('one') .. option('two') .. '</div>',
  steps = '<div class="stack-parsons" data-parsons-spec="' .. steps .. '"></div>'}
local TYPE = {input = 'algebraic', radio = 'radio', steps = 'parsons'}
local places, inputs, html, at = {}, {}, '', 1
local text = io.read('a')
for from, kind, name, to in text:gmatch('()%[%[(%a+):(%w+)%]%]()') do
  html = html .. text:sub(at, from - 1)
  places[#places + 1] = {kind = 'input', name = name, start = utf8.len(html), ['end'] = utf8.len(html) + #MARKUP[kind]}
  inputs[#inputs + 1] = {name = name, type = TYPE[kind]}
  html = html .. MARKUP[kind]; at = to
end
html = html .. text:sub(at)
local out = dofile(folder .. '/print-question.lua')({question_html = html, question_places = places}, inputs,
  {boardNote = '', fail = error, warn = function(message) io.stderr:write(message, '\n') end, file = function() end})
io.write(pandoc.write(pandoc.Pandoc(out), writer, {wrap_text = 'none'}))
