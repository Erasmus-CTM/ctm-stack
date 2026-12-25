-- PDF, Word, EPUB and other formats without the page's scripts: the text of a question with room to write. The grading data, the worked solution,
-- the feedback and the question note are not printed. `display` is what the page gets as well (see questionFragment in ctm-stack.js): the text, and
-- where the build put the inputs, validations, feedback and boards into it.
return function(display, inputs, options)
  local declared = {}
  for _, input in ipairs(inputs or {}) do declared[input.name] = input end

  local function line(length) return pandoc.Str(('_'):rep(length)) end
  -- In two parts, so that it wraps in a narrow column. A longer line does not fit beside a few words.
  local function writingLines(count)
    local out = pandoc.Blocks({})
    for _ = 1, count do out:insert(pandoc.Para({line(25), pandoc.Space(), line(25)})) end
    return out
  end
  local function unescape(value)
    return (value:gsub('&lt;', '<'):gsub('&gt;', '>'):gsub('&quot;', '"'):gsub('&#0?39;', "'"):gsub('&amp;', '&'))
  end
  local function attribute(markup, name)
    local value = markup:match('^<[^>]-%s' .. name:gsub('%-', '%%-') .. '="([^"]*)"')
    return value and unescape(value)
  end
  -- The JSON data of an input. An empty value (null) is left out.
  local function data(markup, name)
    local value = pandoc.json.decode(attribute(markup, name), false)
    for key, item in pairs(value) do if item == pandoc.json.null then value[key] = nil end end
    return value
  end
  local function matrix(rows, columns)
    -- LaTeX's bmatrix has at most 10 columns.
    local wide = columns > 10
    local row = (wide and '\\underline{\\quad} & ' or '\\underline{\\quad\\quad\\quad} & '):rep(columns):sub(1, -4)
    local open, close = '\\begin{bmatrix} ', ' \\end{bmatrix}'
    if wide then open, close = '\\left[\\begin{array}{' .. ('c'):rep(columns) .. '} ', ' \\end{array}\\right]' end
    return pandoc.Math('InlineMath', open .. row .. (' \\\\[1ex] ' .. row):rep(rows - 1) .. close)
  end

  local latex, typst = quarto.doc.is_format('latex'), quarto.doc.is_format('typst')
  local convert = dofile(quarto.utils.resolve_path('print-tex.lua'))
  -- Typst runs what stands after a #, and Pandoc does not escape the name of an operator (\operatorname{\text{" #read(...) "}}). So no text of a formula
  -- can end a string, and in what Pandoc writes only its own functions may be left outside the strings. #hide[...] is not one of them: its content is no
  -- formula, so a string there ends at the first bracket. The text in a \mathop or \mathrel is written as names, not as a string.
  local function typstFormula(kind, tex)
    tex = tex:gsub('"', '”'):gsub('\\phantom%s*%b{}', '{\\,}')
    for _, name in ipairs({'op', 'rel', 'bin', 'ord', 'open', 'close', 'punct', 'inner'}) do tex = tex:gsub('\\math' .. name .. '%f[%A]', '') end
    if tex:find('\\operatorname', 1, true) and tex:find('backslash', 1, true) then return tex, '\\operatorname' end
    local code = pandoc.write(pandoc.Pandoc({pandoc.Plain({pandoc.Math(kind, tex)})}), 'typst'):gsub('\\.', ''):gsub('"[^"]*"', '')
      :gsub('#h%(%-?[%d.]+em%)', ''):gsub('#none%f[%W]', ''):gsub('#scale%(x: %d+%%, y: %d+%%%)%[[^%[%]#$]*%]', '')
    if code:find('#hide', 1, true) then return tex, '\\phantom' end
    code = code:gsub('#box%(stroke: black, inset: 3pt, %[%$ (.-) %$%]%)', '%1')
    return tex, code:match('#[%w.]*') or code:match('"')
  end
  local function formula(math)
    -- A backslash at the end of a line is a space.
    local tex, refused, cancel = convert(math.text:gsub('\\(.)', function(char) if char == '\n' then return '\\ ' end end), latex)
    if typst and not refused then tex, refused = typstFormula(math.mathtype, tex) end
    if refused and (latex or typst) then
      options.warn('a formula is printed as code, because ' .. (latex and 'LaTeX' or 'Typst') .. ' must not run `' .. refused .. '` from a question')
      return pandoc.Code(math.text)
    end
    if cancel and latex then quarto.doc.use_latex_package('cancel') end
    math.text = tex
    return math
  end

  local read
  local function inlines(html) return pandoc.utils.blocks_to_inlines(read(html)) end
  local function parsons(spec)
    local out, items, numbered = pandoc.Blocks({}), {}, not spec.columns and not spec.clone
    local function heading(html) if html then out:insert(pandoc.Para({pandoc.Strong(inlines(html))})) end end
    for _, item in ipairs(spec.items) do
      local content = inlines(item.text)
      if numbered then content = pandoc.Inlines({line(4), pandoc.Space()}) .. content end
      items[#items + 1] = {pandoc.Plain(content)}
    end
    if numbered then heading(spec.headers and spec.headers[1]) end
    heading(spec.availableHeader)
    out:insert(pandoc.BulletList(items))
    if spec.columns then
      -- An empty table: a grid has its rows, a grouping one for each item.
      local first = spec.index and 1 or 0
      local headers, aligns, widths, rows = {}, {}, {}, {}
      if spec.index then headers[1] = read(spec.index[1]) end
      for column = 1, spec.columns do headers[first + column] = read(spec.headers and spec.headers[column] or tostring(column)) end
      for column = 1, first + spec.columns do aligns[column], widths[column] = 'AlignDefault', 1 / (first + spec.columns) end
      for row = 1, spec.rows or #spec.items do
        rows[row] = {}
        if spec.index then rows[row][1] = read(spec.index[row + 1]) end
        for column = 1, spec.columns do rows[row][first + column] = {pandoc.Plain({line(first + spec.columns > 5 and 4 or 10)})} end
      end
      out:insert(pandoc.utils.from_simple_table(pandoc.SimpleTable({}, aligns, widths, headers, rows)))
    elseif spec.clone then
      heading(spec.headers and spec.headers[1])
      out:extend(writingLines(1))
    end
    return out
  end

  -- What stands in the place of an input: a list of inlines, or blocks.
  local function room(name, markup)
    local kind = declared[name] and declared[name].type
    if markup:match('^<span class="stack%-input%-error"') then return pandoc.Inlines({pandoc.Str(unescape(markup:match('>(.-)<') or ''))}) end
    if kind == 'matrix' then
      local spec = data(markup, 'data-matrix-spec')
      -- The size of a resizable matrix can be a part of the answer.
      return pandoc.Inlines({(spec.rows.auto or spec.cols.auto) and line(20) or matrix(spec.rows.initial, spec.cols.initial)})
    elseif kind == 'parsons' then
      return parsons(data(markup, 'data-parsons-spec'))
    elseif kind == 'equiv' then
      return writingLines(4)
    elseif markup:match('^<select') then
      local out = pandoc.Inlines({pandoc.Str('(')})
      for value, label in markup:gmatch('<option value="([^"]*)">(.-)</option>') do
        if value ~= '' then
          if #out > 1 then out:extend({pandoc.Space(), pandoc.Str('/'), pandoc.Space()}) end
          out:extend(inlines(label))
        end
      end
      out:insert(pandoc.Str(')'))
      return out
    elseif markup:match('^<div') then
      -- A list, and the same in a row for a place that takes no list (a term of a definition list). The fonts of LaTeX have no ☐.
      local items, row = {}, pandoc.Inlines({})
      for value, label in markup:gmatch('<input type="%a+" value="([^"]*)"> <span class="stack%-choice%-label">(.-)</span></label></div>') do
        if value ~= '' then
          items[#items + 1] = {pandoc.Plain(pandoc.Inlines({pandoc.Str('☐'), pandoc.Space()}) .. inlines(label))}
          if #row > 0 then row:extend({pandoc.Str(','), pandoc.Space()}) end
          row = row .. {latex and pandoc.Math('InlineMath', '\\square') or pandoc.Str('☐'), pandoc.Space()} .. inlines(label)
        end
      end
      return pandoc.Blocks({pandoc.BulletList(items)}), row
    end
    -- The syntax hint of the author stands in the box on the page as well.
    local hint = attribute(markup, 'value') or attribute(markup, 'placeholder')
    if markup:match('^<textarea') then
      hint = hint or unescape(markup:match('^<[^>]*>(.-)</textarea>') or '')
      local out = writingLines(4)
      if hint ~= '' then out:insert(1, pandoc.CodeBlock(hint)) end
      return out
    end
    local out = pandoc.Inlines({line(math.max(4, math.min(tonumber(attribute(markup, 'size')) or 15, 25)))})
    if hint and hint ~= '' then out = pandoc.Inlines({pandoc.Code(hint), pandoc.Space()}) .. out end
    return out
  end

  -- A place stands in the text as its number between two private characters, which Pandoc keeps wherever it is.
  local OPEN, CLOSE = '\u{E000}', '\u{E001}'
  local places = {}
  local function place(span)
    local found = places[tonumber(pandoc.utils.stringify(span):match('^' .. OPEN .. '(%d+)' .. CLOSE .. '$'))]
    if found then found.used = true end
    return found
  end
  -- In <pre> and <code>, where a place is a part of the text.
  local function codeText(text)
    return (text:gsub(OPEN .. '(%d+)' .. CLOSE, function(number)
      local found = places[tonumber(number)]
      local fits = found.inlines and not found.inlines:find_if(function(item) return item.t == 'Math' end)
      found.used = found.used or fits
      return fits and pandoc.utils.stringify(found.inlines) or ('_'):rep(20)
    end))
  end
  -- The parts of a text that has a list, a table or lines to write on in it, also inside bold text or a link: inlines and blocks in turn, or nil.
  local SPACE = {Space = true, SoftBreak = true, LineBreak = true}
  local function parts(content)
    local list, run, found = {}, pandoc.Inlines({}), false
    -- No space beside a block: **bold ** is not bold in Markdown.
    local function finish(last)
      while #list > 0 and run[1] and SPACE[run[1].t] do run:remove(1) end
      while not last and run[1] and SPACE[run[#run].t] do run:remove(#run) end
      list[#list + 1], run = run, pandoc.Inlines({})
    end
    for _, inline in ipairs(content) do
      local item = inline.t == 'Span' and place(inline)
      local inner
      if item then inner = item.blocks and {item.blocks}
      elseif pandoc.utils.type(inline.content) == 'Inlines' then inner = parts(inline.content) end
      if inner then
        found = true
        for _, part in ipairs(inner) do
          if pandoc.utils.type(part) == 'Blocks' then finish(); list[#list + 1] = part
          elseif #part > 0 then
            local copy = inline:clone(); copy.content = part; run:insert(copy)
          end
        end
      else run:insert(inline) end
    end
    finish(true)
    return found and list or nil
  end
  -- Such a paragraph, or heading, becomes several blocks.
  local function split(block)
    local list = parts(block.content)
    if not list then return nil end
    local out = pandoc.Blocks({})
    for _, part in ipairs(list) do
      if pandoc.utils.type(part) == 'Blocks' then out:extend(part)
      elseif #part > 0 then
        if block.t == 'Header' then part = pandoc.Inlines({pandoc.Strong(part)}) end
        out:insert(block.t == 'Plain' and pandoc.Plain(part) or pandoc.Para(part))
      end
    end
    return out
  end
  local DATA = {png = true, jpg = true, jpeg = true, gif = true, webp = true}
  local VOID = {area = true, base = true, br = true, col = true, embed = true, hr = true, img = true, input = true, link = true, meta = true, param = true,
    source = true, track = true, wbr = true}
  -- The elements that HTML lets stand without an end tag, and the tags that end them.
  local ENDED = {li = 'li', dt = 'dt dd', dd = 'dt dd', td = 'td th tr tbody tfoot', th = 'td th tr tbody tfoot', tr = 'tr tbody tfoot',
    p = 'address article aside blockquote center details dialog dir div dl fieldset figure footer form h1 h2 h3 h4 h5 h6 header hgroup hr main menu nav ol p pre search section summary table ul', option = 'option'}
  -- The elements that the web page removes with their content (DROP_HTML in ctm-stack.js), and those in which a tag is only text.
  local DROPPED, TEXT = {}, {script = true, style = true, iframe = true, noembed = true, noframes = true, noscript = true, xmp = true, textarea = true, title = true}
  for name in ([[script style iframe frame frameset object embed applet link meta base template noscript form textarea button title head
    xmp plaintext noembed noframes math dialog portal slot canvas map area track param select option optgroup datalist input keygen]]):gmatch('%a+') do DROPPED[name] = true end
  -- The elements that the web page keeps (SAFE_HTML). Of any other one it shows the content, without its style.
  local KEPT = {}
  for name in ([[a abbr b bdi bdo big blockquote br caption center cite code col colgroup dd del details dfn div dl dt em figcaption figure font h1 h2 h3 h4 h5 h6 hr i img
    ins kbd li ol p pre q rp rt ruby s samp small source span strike strong sub summary sup table tbody td tfoot th thead time tr tt u ul var video audio wbr]]):gmatch('[%a%d]+') do KEPT[name] = true end
  local function hides(name, style)
    if not KEPT[name] or not style then return false end
    style = style:lower()
    -- The page drops a style with one of these characters. Of two values of a property the last one counts.
    if style:gsub('rgba?%([^()]*%)', ''):gsub('hsla?%([^()]*%)', ''):gsub('calc%([^()]*%)', ''):find('[\\<>@{}!()]') or style:find('/*', 1, true) then return false end
    local value
    for property, text in style:gmatch('([%w-]+)%s*:%s*([^;]*)') do if property == 'display' then value = text:match('^%S+') end end
    return value == 'none'
  end
  -- The next tag from `at`: its first and last byte, '/' or '', its name and its attributes. A comment is no tag, and a quoted value can hold a '>'.
  local function nextTag(html, at)
    while true do
      local from = html:find('<', at, true)
      if not from then return nil end
      if html:sub(from, from + 3) == '<!--' then
        local _, stop = html:find('-->', from + 4, true)
        if not stop then return nil end
        at = stop + 1
      else
        local closing, name, next = html:match('^<(/?)(%a[%w:-]*)()', from)
        if name then
          local attributes = {}
          while true do
            next = html:match('^[%s/]*()', next)
            if html:sub(next, next) == '>' then return from, next, closing, name:lower(), attributes end
            local key, after = html:match('^([^%s>/][^%s=>/]*)%s*()', next)
            if not key then return nil end
            next = after
            local value = ''
            if html:sub(next, next) == '=' then
              next = html:match('^=%s*()', next)
              local quote = html:match('^["\']', next)
              if quote then
                local stop = html:find(quote, next + 1, true)
                if not stop then return nil end
                value, next = html:sub(next + 1, stop - 1), stop + 1
              else value, next = html:match('^([^%s>]*)()', next) end
            end
            attributes[key:lower()] = attributes[key:lower()] or unescape(value)
          end
        end
        at = from + 1
      end
    end
  end
  -- The last byte of the element whose start tag ends at `to`, or nil when its end is not in the text.
  local function elementEnd(html, name, to)
    if VOID[name] then return to end
    if TEXT[name] then
      local _, stop = html:lower():find('</' .. name .. '[^>]*>', to + 1)
      return stop
    end
    local open, at = {name}, to + 1
    while true do
      local from, stop, closing, tag = nextTag(html, at)
      if not from then
        for _, element in ipairs(open) do if not ENDED[element] then return nil end end
        return #html
      end
      if closing == '/' then
        local found
        for index = #open, 1, -1 do if open[index] == tag then found = index; break end end
        if found == 1 then return stop end
        if found then for index = #open, found, -1 do open[index] = nil end
        elseif #open == 1 and ENDED[name] then return from - 1 end   -- the end of the parent
      elseif not VOID[tag] and not (name == 'svg' and html:sub(stop - 1, stop) == '/>') then
        while ENDED[open[#open]] and (' ' .. ENDED[open[#open]] .. ' '):find(' ' .. tag .. ' ', 1, true) do
          if #open == 1 then return from - 1 end
          open[#open] = nil
        end
        open[#open + 1] = tag
      elseif #open == 1 and ENDED[name] and (' ' .. ENDED[name] .. ' '):find(' ' .. tag .. ' ', 1, true) then return from - 1 end
      at = stop + 1
    end
  end
  -- Without the elements that the web page hides (display: none) or removes. An input in a hidden one is hidden there as well.
  local function visible(html)
    -- Every search for a missing end reads the whole text, so only the first 100 are made.
    local at, endless = 1, 0
    while true do
      local from, to, closing, name, attributes = nextTag(html, at)
      if not from then return html end
      at = to + 1
      local hidden = closing == '' and hides(name, attributes.style)
      if closing == '' and (hidden or DROPPED[name]) and endless < 100 then
        local last = elementEnd(html, name, to)
        if last then
          if hidden then for number in html:sub(from, last):gmatch(OPEN .. '(%d+)' .. CLOSE) do places[tonumber(number)].used = true end end
          html, at = html:sub(1, from - 1) .. html:sub(last + 1), from
        else
          endless = endless + 1
          options.warn('an element that the web page does not show (`<' .. name .. (hidden and ' style="display: none"' or '') .. '>`) has no end, so the text after it is printed')
        end
      end
    end
  end
  -- MathJax reads a formula over a <br> or an empty line, one between $$ and $$, and an environment without delimiters. Pandoc does not.
  local function whole(html)
    local out, at = {}, 1
    while at <= #html do
      local from = html:find('[\\<$]', at)
      if not from then break end
      out[#out + 1] = html:sub(at, from - 1)
      local opening = html:sub(from, from + 1)
      local last = from
      local environment = html:match('^\\begin{(%a+%*?)}', from)
      if opening == '\\(' or opening == '\\[' or opening == '$$' or environment then
        local text
        if opening == '$$' or environment then
          local stop, close = html:find(environment and '\\end{' .. environment .. '}' or '$$', from + 2, true)
          text = stop and '\\[' .. (environment and html:sub(from, close) or html:sub(from + 2, stop - 1)) .. '\\]'
          last = close or from + 1
        else
          local close, next = opening == '\\(' and ')' or ']', from + 2
          while next do
            next = html:find('\\', next, true)
            if next and html:sub(next + 1, next + 1) == close then last = next + 1; text = html:sub(from, last); break end
            next = next and next + 2
          end
        end
        text = text and text:gsub('<!%-%-.-%-%->', ''):gsub('<wbr%s*/?>', ''):gsub('%s*<br%s*/?>%s*', '\n'):gsub('\n%s*\n', '\n')
        -- MathJax does not read a formula over any other tag: $$5 <b>or</b> $$6.
        -- Pandoc does not read \\(2\\times\\)3 as a formula and a digit.
        if text and opening == '\\(' and html:find('^%d', last + 1) then text = text .. '<span></span>' end
        if text and (opening == '$$' or environment) and (text:find('<', 1, true) or not text:sub(3, -3):find('%S')) then text = nil; last = from + 1 end
        out[#out + 1] = text or html:sub(from, last)
      else
        if opening == '\\\\' then last = from + 1
        elseif html:find('^<pre[%s>]', from) then last = select(2, html:find('</pre>', from, true)) or from
        elseif html:find('^<code[%s>]', from) then last = select(2, html:find('</code>', from, true)) or from end
        -- A formula in <code> is code. Pandoc would read it.
        out[#out + 1] = (html:sub(from, last):gsub(last > from + 1 and '\\([%(%[])' or '^$', '\\<span></span>%1'))
      end
      at = last + 1
    end
    return table.concat(out) .. html:sub(at)
  end
  -- LaTeX does not break the lines of a cell in a column without a width: a long sentence would leave the paper. The length of a text in characters:
  -- the line of the page has about 85, a line to write on is wider than its characters, and the gap between two columns has the width of 2.
  local function columnWidths(tbl)
    local count, longest, word, needed, total, given = #tbl.colspecs, {}, {}, false, 0, 0
    for index = 1, count do
      if tbl.colspecs[index][2] then given = given + 1 end
      longest[index], word[index] = 1, 1
    end
    -- A formula has about as many characters as its TeX without the names of the commands. Only a long one is broken.
    local function plain(cell, most)
      return pandoc.utils.stringify(cell.contents:walk({Math = function(item)
        return pandoc.Str(('x'):rep(math.min(#item.text:gsub('\\%a+', 'x'):gsub('[{}%s]', '') + 1, most)))
      end}))
    end
    local function length(text) return pandoc.text.len(text) + 0.6 * select(2, text:gsub('_', '')) end
    local function measure(rows)
      local open = {}   -- the rows that a cell from above still covers, for each column
      for _, row in ipairs(rows) do
        local column = 1
        local function skip()
          while column <= count and (open[column] or 0) > 0 do open[column] = open[column] - 1; column = column + 1 end
        end
        for _, cell in ipairs(row.cells) do
          skip()
          local text, span, part = plain(cell, 400), cell.col_span, 1
          for item in plain(cell, 20):gmatch('%S+') do part = math.max(part, length(item)) end
          for index = column, math.min(column + span - 1, count) do
            longest[index] = math.max(longest[index], length(text) / span); word[index] = math.max(word[index], part / span)
            open[index] = cell.row_span - 1
          end
          column = column + span
          -- LaTeX makes a cell of several rows as wide as the page when its column has no width.
          needed = needed or cell.row_span > 1 or #cell.contents > 1 or #cell.contents == 1 and cell.contents[1].t ~= 'Plain' and cell.contents[1].t ~= 'Para'
        end
        skip()
      end
    end
    measure(tbl.head.rows)
    for _, body in ipairs(tbl.bodies) do measure(body.head); measure(body.body) end
    measure(tbl.foot.rows)
    for _, value in ipairs(longest) do total = total + value end
    if total + 2 * count <= 80 and not needed and given == 0 then return end
    -- Every column gets room for its longest word (a line to write on is one), and the rest by the length of the text.
    -- The author's widths stay when every column has one that is enough for that.
    local least, room, enough = 0, 85 - 2 * count, given == count
    for index = 1, count do
      word[index] = (word[index] + 2) / room; least = least + word[index]
      enough = enough and tbl.colspecs[index][2] >= word[index]
    end
    local scale, rest = least > 1 and 1 / least or 1, math.max(0, 1 - least)
    for index = 1, enough and 0 or count do tbl.colspecs[index] = {tbl.colspecs[index][1], word[index] * scale + rest * longest[index] / total} end
    -- A line to write on is not longer than its column.
    return tbl:walk({Str = function(item)
      if item.text:match('^____+$') then
        return pandoc.RawInline('latex', '\\rule[-0.4ex]{\\ifdim' .. #item.text * 0.75 .. 'em<\\linewidth ' .. #item.text * 0.75 .. 'em\\else\\linewidth\\fi}{0.4pt}')
      end
    end})
  end
  -- LaTeX has no longtable in a longtable: the cells of the outer table one after the other.
  local function flat(tbl)
    local out, nested = pandoc.Blocks({}), false
    local function put(blocks) for _, block in ipairs(blocks) do out:insert(block.t == 'Plain' and pandoc.Para(block.content) or block) end end
    local function add(rows)
      for _, row in ipairs(rows) do
        for _, cell in ipairs(row.cells) do cell.contents:walk({Table = function() nested = true end}); put(cell.contents) end
      end
    end
    put(tbl.caption.long)
    add(tbl.head.rows)
    for _, body in ipairs(tbl.bodies) do add(body.head); add(body.body) end
    add(tbl.foot.rows)
    return nested and out or nil
  end
  -- Pandoc counts the columns by the cells that each row has itself, and drops a cell that one from above pushes further to the right: the first row gets
  -- the empty cells that are missing. The end tags that HTML lets out are written, because Pandoc stops at a missing one in a <dd>.
  local function complete(html)
    if not html:find('<[tT][aA][bB][lL][eE]') then return html end
    local added, tables, at = {}, {}, 1
    local function add(position, order, text) added[#added + 1] = {position, #added * 4 + order, text} end
    local function skip(tbl) while (tbl.covered[tbl.column] or 0) > 0 do tbl.covered[tbl.column] = tbl.covered[tbl.column] - 1; tbl.column = tbl.column + 1 end end
    local function endRow(tbl, position, written)
      if tbl.cell then add(position, 0, '</' .. tbl.cell .. '>'); tbl.cell = nil end
      if not tbl.row then return end
      skip(tbl)
      tbl.width, tbl.row = math.max(tbl.width, tbl.column - 1), false
      if not tbl.first then
        added[#added + 1] = {position, #added * 4 + 1, ''}
        tbl.first, tbl.gap = tbl.column - 1, added[#added]
      end
      if not written then add(position, 2, '</tr>') end
    end
    local function span(value) return math.max(1, math.min(tonumber((value or ''):match('^%s*(%d+)')) or 1, 1000)) end
    local function finish(tbl, position)
      endRow(tbl, position)
      if tbl.first and tbl.width > tbl.first then tbl.gap[3] = ('<td></td>'):rep(tbl.width - tbl.first) end
      tables[#tables] = nil
    end
    while true do
      local from, to, closing, name, attributes = nextTag(html, at)
      if not from then break end
      at = to + 1
      local tbl = tables[#tables]
      if name == 'table' then
        if closing == '' then tables[#tables + 1] = {covered = {}, width = 0, column = 1} elseif tbl then finish(tbl, from) end
      elseif not tbl then   -- a tag outside of a table
      elseif name == 'td' or name == 'th' then
        if tbl.cell and closing == '' then add(from, 0, '</' .. tbl.cell .. '>') end
        tbl.cell = nil
        if closing == '' then
          if not tbl.row then add(from, 3, '<tr>'); tbl.row, tbl.column = true, 1 end
          skip(tbl)
          for _ = 1, span(attributes.colspan) do tbl.covered[tbl.column] = span(attributes.rowspan) - 1; tbl.column = tbl.column + 1 end
          tbl.cell = name
        end
      elseif name == 'tr' then
        endRow(tbl, from, closing == '/')
        if closing == '' then tbl.row, tbl.column = true, 1 end
      elseif name == 'thead' or name == 'tbody' or name == 'tfoot' then endRow(tbl, from); tbl.covered = {} end
    end
    while #tables > 0 do finish(tables[#tables], #html + 1) end
    table.sort(added, function(one, two) return one[1] < two[1] or one[1] == two[1] and one[2] < two[2] end)
    local out, last = {}, 1
    for _, item in ipairs(added) do out[#out + 1] = html:sub(last, item[1] - 1) .. item[3]; last = item[1] end
    return table.concat(out) .. html:sub(last)
  end
  -- Pandoc takes only the first row of <th> as the head, and cuts a cell that goes on in the next row.
  local function heads(html)
    return (html:gsub('(<table[^>]*>%s*)(.-)(</table>)', function(open, inner, close)
      if inner:find('<thead', 1, true) or inner:find('<table', 1, true) then return nil end
      local tbody = inner:match('^<tbody[^>]*>%s*') or ''
      local rows, first = {}, #tbody + 1
      while true do
        local from, to = inner:find('^%s*<tr[^>]*>.-</tr>', first)
        if not from then break end
        rows[#rows + 1] = to; first = to + 1
      end
      local top = rows[1] and inner:sub(#tbody + 1, rows[1])
      if not top or top:find('<td', 1, true) then return nil end
      local covered = 1
      for number in top:gmatch('<th[^>]-%srowspan%s*=%s*["\']?(%d+)') do covered = math.max(covered, tonumber(number)) end
      if covered == 1 or not rows[covered] then return nil end
      return open .. '<thead>' .. inner:sub(#tbody + 1, rows[covered]) .. '</thead>' .. tbody .. inner:sub(rows[covered] + 1) .. close
    end))
  end
  local function bare(rows)
    for _, row in ipairs(rows) do
      row.attr = pandoc.Attr()
      for _, cell in ipairs(row.cells) do cell.attr = pandoc.Attr() end
    end
    return rows
  end
  -- A drawing becomes a picture before Pandoc lowercases SVG names such as viewBox.
  local function drawings(html)
    local out, at, copied = {}, 1, 1
    while true do
      local from, to, closing, name, attrs = nextTag(html, at)
      if not from then break end
      at = to + 1
      if name == 'svg' and closing == '' then
        local last = html:sub(to - 1, to) == '/>' and to or elementEnd(html, name, to)
        if last then
          local drawing = html:sub(from, last)
          if not attrs.xmlns then drawing = '<svg xmlns="http://www.w3.org/2000/svg"' .. drawing:sub(5) end
          local function dimension(key)
            local value = (attrs[key] or ''):match('^(%d+%.?%d*)p?x?$')
            return value and (' ' .. key .. '="' .. value .. '"') or ''
          end
          out[#out + 1] = html:sub(copied, from - 1)
          out[#out + 1] = '<img src="data:image/svg+xml;base64,' .. quarto.base64.encode(drawing) .. '"' .. dimension('width') .. dimension('height') .. '>'
          at, copied = last + 1, last + 1
        end
      end
    end
    out[#out + 1] = html:sub(copied)
    return table.concat(out)
  end
  function read(html)
    html = drawings(visible(html))
    html = heads(complete(whole(html))):gsub('<summary[^>]*>', '<p><strong>'):gsub('</summary>', '</strong></p>')
    -- Pandoc stops when one of these has no end tag. They have no form on paper.
    for _, name in ipairs({'kbd', 'mark', 'abbr', 'dfn'}) do html = html:gsub('</?' .. name .. '%f[%s/>][^>]*>', '') end
    html = html:gsub('<q%f[%s/>][^>]*>', '“'):gsub('</q%s*>', '”')
    -- With raw_html Pandoc does not download the page of an <iframe>. No raw HTML of the question is left after that.
    local function drop() return {} end
    local done, text = pcall(pandoc.read, html, 'html+raw_html+tex_math_single_backslash')
    if not done then options.fail('Pandoc cannot read the HTML of the question text: ' .. tostring(text)) end
    return text.blocks:walk({RawInline = drop, RawBlock = drop}):walk({Para = split, Plain = split, Header = split}):walk({
      Span = function(span)
        local found = place(span)
        return found and (found.inlines or pandoc.utils.blocks_to_inlines(found.blocks)) or span.content
      end,
      Math = formula,
      Inlines = function(list)
        for index = #list, 2, -1 do
          if list[index].t == 'Code' and list[index - 1].t == 'Code' then list[index - 1] = pandoc.Code(list[index - 1].text .. list[index].text); list:remove(index) end
        end
        return list
      end,
      Image = function(image)
        -- The sources that the web page takes. The files of the question are in the project's build folder.
        -- Quarto gives a picture named *.tex to LaTeX as its source.
        local name = image.src:match('^ctm%-stack%-file:(.*)$')
        -- LaTeX has no SVG, and the drawing is not a file that can be converted.
        local drawing = image.src:match('^data:image/svg%+xml[;,]')
        if drawing and latex then
          options.warn('a drawing in the text (`<svg>`) is not printed in a PDF: add it to the question as a picture file')
          return image.caption
        end
        local path = name and options.file(name)
        if not path and (image.src:lower():match('%.tex$') or not drawing and not image.src:match('^https?://') and not DATA[image.src:match('^data:image/(%a+)[;,]') or '']) then
          options.warn('the picture `' .. image.src:sub(1, 80) .. '` is not printed: it is not in the question, and not a web address')
          return image.caption
        end
        local function size(value) return value and value:match('^%s*(%d+%.?%d*%%?)') end
        image.attr = pandoc.Attr('', {}, {width = size(image.attributes.width), height = size(image.attributes.height)})
        image.title = ''
        if path then image.src = path end
        return image
      end,
      Link = function(link)
        if not link.target:match('^https?://') and not link.target:match('^mailto:') then return link.content end
        return pandoc.Link(link.content, link.target)
      end,
      -- An id or a class of the author's HTML means something else to Quarto (#thm-x, .callout-note, a code block of an exercise).
      Code = function(code) return pandoc.Code(codeText(code.text)) end,
      CodeBlock = function(code) return pandoc.CodeBlock(codeText(code.text)) end,
      Table = function(tbl)
        -- Pandoc and Quarto write attributes of a cell (typst:fill, onclick) as they are.
        tbl.attr = pandoc.Attr()
        tbl.head.attr, tbl.foot.attr = pandoc.Attr(), pandoc.Attr()
        tbl.head.rows, tbl.foot.rows = bare(tbl.head.rows), bare(tbl.foot.rows)
        for _, body in ipairs(tbl.bodies) do body.attr = pandoc.Attr(); body.head = bare(body.head); body.body = bare(body.body) end
        if latex then return flat(tbl) or columnWidths(tbl) or tbl end
        return tbl
      end,
      Figure = function(figure) return figure.content .. figure.caption.long end,
      Header = function(header) return pandoc.Para({pandoc.Strong(header.content)}) end,
      Div = function(div) return div.content end,
    })
  end

  -- The places are counted in UTF-16 units, as the page counts them.
  local html, offsets, units = display.question_html, {}, 0
  for byte, code in utf8.codes(html) do
    offsets[units] = byte
    units = units + (code > 0xFFFF and 2 or 1)
  end
  offsets[units] = #html + 1
  local pieces, at, boards = {}, 1, false
  for _, item in ipairs(display.question_places or {}) do
    local from, to = offsets[item.start], offsets[item['end']]
    assert(from and to and from >= at, 'ctm-stack: a place of the question text is malformed')
    pieces[#pieces + 1] = html:sub(at, from - 1)
    if item.kind == 'input' or item.kind == 'board' then
      if item.kind == 'board' then
        boards = true
        places[#places + 1] = {blocks = pandoc.Blocks({pandoc.Para({pandoc.Emph({pandoc.Str(options.boardNote)})})})}
      else
        local found, row = room(item.name, html:sub(from, to - 1))
        local block = pandoc.utils.type(found) == 'Blocks'
        places[#places + 1] = {blocks = block and found or nil, inlines = not block and found or row}
      end
      pieces[#pieces + 1] = '<span>' .. OPEN .. #places .. CLOSE .. '</span>'
    end
    at = to
  end
  pieces[#pieces + 1] = html:sub(at)
  local out = read(table.concat(pieces))
  -- No input gets lost, wherever the author's HTML had it.
  for _, item in ipairs(places) do
    if not item.used then out:extend(item.blocks or {pandoc.Para(item.inlines)}) end
  end
  -- The text of a question is not the author's page. Quarto replaces {{< env NAME >}} in code by the value, and reads {#eq-...} after a formula as its label.
  -- In LaTeX the text of a code block can end the block (\\end {verbatim}), so code is written there as text in the font of code.
  local function letters(text)
    local list = pandoc.Inlines({})
    for word, spaces in text:gmatch('([^ ]*)( *)') do
      if word ~= '' then list:insert(pandoc.Str(word)) end
      if spaces ~= '' then
        local first = #list > 0   -- the spaces at the start of a line stay
        if first then list:insert(pandoc.Space()) end
        if #spaces > 1 or not first then list:insert(pandoc.Str(('\u{A0}'):rep(#spaces - (first and 1 or 0)))) end
      end
    end
    return list
  end
  local function keep(code)
    if latex then
      local block, list = code.t == 'CodeBlock', pandoc.Inlines({})
      for text in (code.text .. '\n'):gmatch('([^\n]*)\n') do
        if #list > 0 then list:insert(block and pandoc.LineBreak() or pandoc.Space()) end
        if block and text:find('^%*') then list:insert(pandoc.RawInline('latex', '{}')) end   -- \\* is a command
        list:extend(block and text == '' and {pandoc.Str('\u{A0}')} or letters((text:gsub('\t', '    '))))
      end
      list = pandoc.Inlines({pandoc.RawInline('latex', block and '{\\ttfamily{}' or '\\texttt{')}) .. list .. {pandoc.RawInline('latex', '}')}
      return block and pandoc.Para(list) or list
    end
    if code.text:find('{{<', 1, true) then code.attributes.shortcodes = 'false' end
    return code
  end
  out = out:walk({Code = keep, CodeBlock = keep, Str = function(item) if item.text:find('^{#') then return {pandoc.Str('{'), pandoc.Str(item.text:sub(2))} end end})
  if options.notice then out:insert(1, pandoc.Para({pandoc.Strong({pandoc.Str(options.notice)})})) end
  if quarto.doc.is_format('pptx') then return out, boards end   -- Pandoc loses a table in a Div on a slide.
  -- In LaTeX the inner Div keeps the paragraphs apart in a layout cell.
  -- Ragged right: a line to write on that does not fit in its row moves to the next one, instead of into the margin.
  if latex then
    out = pandoc.Blocks({pandoc.RawBlock('latex', '{\\raggedright\\setcounter{MaxMatrixCols}{99}'), pandoc.Div(out), pandoc.RawBlock('latex', '\\par}')})
  end
  return pandoc.Div(out), boards
end
