-- Run by tests/test_print.py with `quarto pandoc lua`: prints a question that holds every kind of input, as the Maxima engine writes them.
-- Arguments: the extension folder, a Quarto format name (gfm, latex, pptx), a Pandoc writer.
local folder, format, writer = arg[1], arg[2], arg[3]
local warnings, packages = {}, {}
quarto = {base64 = {encode = function(text) return 'SVG' .. #text end}, doc = {is_format = function(name) return name == format end, use_latex_package = function(name) packages[#packages + 1] = name end},
  utils = {resolve_path = function(name) return folder .. '/' .. name end}}
local function attr(value) return (pandoc.json.encode(value):gsub('&', '&amp;'):gsub('"', '&quot;'):gsub('<', '&lt;'):gsub('>', '&gt;')) end
local null = pandoc.json.null
local inputs, places, html = {}, {}, ''
local function units(text) local n = 0; for _, code in utf8.codes(text) do n = n + (code > 0xFFFF and 2 or 1) end; return n end
local function write(text) html = html .. text end
local function place(kind, name, markup, type)
  places[#places + 1] = {start = units(html), ['end'] = units(html .. markup), kind = kind, name = name}
  if type then inputs[#inputs + 1] = {name = name, type = type, teacher = 'SECRET'} end
  write(markup)
end
write('<h3 id="thm-title">Title 𝒳</h3><div class="callout-note" id="exr-a"><p>Price $5, \\(x^2\\): ')
place('input', 'a', '<input class="stack-answer" data-name="a" aria-label="Answer a" size="12" autocomplete="off" value="x+&lt;y">', 'algebraic')
write(' ')
place('validation', 'a', '<span class="stack-validation" data-name="a">SECRET</span>')
write(' units ')
place('input', 'one', '<input class="stack-answer" data-name="one" aria-label="Answer one" size="1" maxlength="1">', 'singlechar')
write('</p></div><p>It is ')
place('input', 'd', '<select class="stack-answer stack-choice" data-choice="dropdown" data-name="d" aria-label="Answer d"><option value="">(No answer given)</option><option value="1">up \\(a\\)</option><option value="2">down</option></select>', 'dropdown')
write(' here.</p><p>Choose ')
place('input', 'r', '<div class="stack-answer stack-choice" data-choice="radio" data-name="r"><div class="option"><label><input type="radio" value=""> <span class="stack-choice-label">(No answer given)</span></label></div><div class="option"><label><input type="radio" value="1"> <span class="stack-choice-label">\\(b\\) one</span></label></div></div>', 'radio')
write(' and go on.</p><table class="t"><tr><td>Cell</td><td>')
place('input', 'm', '<span class="stack-answer stack-matrix" data-name="m" data-matrix-spec="' .. attr({name = 'm', rows = {auto = false, initial = 2}, cols = {auto = false, initial = 3}}) .. '" role="group"></span>', 'matrix')
write('</td></tr></table>')
place('input', 'v', '<span class="stack-answer stack-matrix" data-name="v" data-matrix-spec="' .. attr({name = 'v', rows = {auto = true, initial = 7}, cols = {auto = false, initial = 7}}) .. '" role="group"></span>', 'matrix')
write('<p>')
place('input', 'w', '<span class="stack-answer stack-matrix" data-name="w" data-matrix-spec="' .. attr({name = 'w', rows = {auto = false, initial = 1}, cols = {auto = false, initial = 11}}) .. '" role="group"></span>', 'matrix')
write('</p>')
local items = {{key = 'SECRET', text = 'First \\(p\\)'}, {key = 'k2', text = '<b>Second</b>'}}
place('input', 'p', '<span class="stack-answer stack-parsons" data-name="p" data-parsons-spec="' .. attr({name = 'p', mode = 'proof', columns = null, rows = null, clone = false, items = items, headers = {'Proof'}, availableHeader = 'Steps'}) .. '" role="group"></span>', 'parsons')
place('input', 'g', '<span class="stack-answer stack-parsons" data-name="g" data-parsons-spec="' .. attr({name = 'g', mode = 'grid', columns = 2, rows = 1, clone = false, items = items, headers = {'F', 'D'}, index = {'', 'row'}}) .. '" role="group"></span>', 'parsons')
write('<p>Work: ')
place('input', 'e', '<span class="stack-answer stack-equiv" data-name="e" data-equiv-spec="{}" role="group"></span>', 'equiv')
place('input', 't', '<textarea class="stack-answer" data-name="t" rows="5" cols="20">hint &lt;1&gt;</textarea>', 'textarea')
write('</p><details class="stack-hint"><summary class="btn">Hint</summary><div><p>Think.</p></div></details><pre class="{math-exercise}">_[code]</pre>')
place('board', 'board1', '<div class="stack-jsxgraph" data-board="board1"><script type="application/json" class="stack-jsxgraph-code">{"code":"SECRET"}</script><p class="stack-jsxgraph-note">SECRET</p></div>')
write('<p><img src="ctm-stack-file:0a1b2c3d-a.png" id="fig-x" alt="A picture" width="40"> \\[\\begin{align*}a&amp;=b\\end{align*}\\] \\(\\input{/etc/passwd}\\) \\(^^69nput\\)</p><p>\\({{{3}\\over{8}}}\\cdot{4}\\) \\({\\it foo}+{\\bf A}\\) \\(\\text{\\it so}\\)</p>')
write('<pre>for i in range(')
place('input', 'c', '<input class="stack-answer" data-name="c" size="5">', 'algebraic')
write('):</pre><p><b>Pick ')
place('input', 'q', '<div class="stack-answer stack-choice" data-choice="radio" data-name="q"><div class="option"><label><input type="radio" value="1"> <span class="stack-choice-label">one</span></label></div><div class="option"><label><input type="radio" value="2"> <span class="stack-choice-label">two</span></label></div></div>', 'radio')
write(' now</b></p><dl><dt>Term ')
place('input', 'q2', '<div class="stack-answer stack-choice" data-choice="radio" data-name="q2"><div class="option"><label><input type="radio" value="1"> <span class="stack-choice-label">one</span></label></div><div class="option"><label><input type="radio" value="2"> <span class="stack-choice-label">two</span></label></div></div>', 'radio')
write('</dt><dd>D</dd></dl><div class="a" style="color: red; display: none"><p>SECRET <span>note</span></p><div>')
place('input', 'h', '<input class="stack-answer" data-name="h" size="15">', 'algebraic')
write('SECRET</div></div><p>After the hidden part.<span style="display:none">SECRET</span></p>')
write('<figure id="fig-z"><img src="data:image/png;base64,iVBORw0KGgo=" alt="ALT"><figcaption>Caption ')
place('input', 'f', '<input class="stack-answer" data-name="f" size="6">', 'algebraic')
write('</figcaption></figure><p>Local <img src="../../SECRET.png" alt="picture"></p>')
write('<p>\\[ x = 1 \\\\<br> y = 2 \\] and \\[ a = 1\n\n+ b \\]</p><p>So $$c^2$$ costs $5. \\begin{align*}d&amp;=1\\end{align*} and $6</p><pre>$$e$$ \\(f\\)</pre>')
write('<table><tr><td>A box slides down a rough plane that makes an angle with the horizontal, and the coefficient of friction is one half.</td><td>')
place('input', 'z', '<input class="stack-answer" data-name="z" size="15">', 'algebraic')
write('</td></tr></table><p>\\(1 \\lt 2\\) \\(\\cancel{x}\\) \\(\\begin{pmatrix}1&amp;2&amp;3&amp;4&amp;5&amp;6&amp;7&amp;8&amp;9&amp;10&amp;11\\end{pmatrix}\\) \\(\\text{a_b}\\)</p>')
place('feedback', 'prt1', '<span class="stack-feedback" data-name="prt1">SECRET</span>')
local out, boards = dofile(folder .. '/print-question.lua')({question_html = html, question_places = places, generalfeedback_html = 'SECRET', questionnote_html = 'SECRET'}, inputs,
  {notice = 'Not approved', boardNote = 'See the web page.', warn = function(message) warnings[#warnings + 1] = message end, file = function(name) return 'files/' .. name end})
assert(boards == true)
io.write(pandoc.write(pandoc.Pandoc(out), writer, {wrap_text = 'none'}))
io.stderr:write(table.concat(warnings, '\n') .. '\npackages: ' .. table.concat(packages, ' ') .. '\n')
