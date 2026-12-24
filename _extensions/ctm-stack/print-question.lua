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

  local latex = quarto.doc.is_format('latex')
  local convert = dofile(quarto.utils.resolve_path('print-tex.lua'))
  local function formula(math)
    local tex, refused, cancel = convert(math.text, latex)
    if refused and latex then
      options.warn('a formula is printed as code, because LaTeX must not run `' .. refused .. '` from a question')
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
      found.used = true
      return found.inlines and not found.inlines:find_if(function(item) return item.t == 'Math' end) and pandoc.utils.stringify(found.inlines) or ('_'):rep(20)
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
  local VOID = {img = true, br = true, hr = true, wbr = true, col = true, source = true}
  -- Without the elements that the web page hides (display: none). An input in one is hidden there as well.
  local function visible(html)
    local at = 1
    while true do
      local from, to, name, attributes = html:find('<(%a%w*)(%s[^<>]*)>', at)
      if not from then return html end
      at = to + 1
      if (attributes:match('%sstyle="([^"]*)"') or ''):lower():find('display%s*:%s*none') then
        local depth, last = 1, VOID[name] and to or nil
        local next = to + 1
        while not last do
          local _, stop, closing, tag = html:find('<(/?)(%a%w*)[^<>]*>', next)
          if not stop then last = #html
          else
            if tag == name then depth = depth + (closing == '/' and -1 or 1) end
            next = stop + 1
            if depth == 0 then last = stop end
          end
        end
        for number in html:sub(from, last):gmatch(OPEN .. '(%d+)' .. CLOSE) do places[tonumber(number)].used = true end
        html, at = html:sub(1, from - 1) .. html:sub(last + 1), from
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
          local close = environment and '\\end{' .. environment .. '}' or '$$'
          local stop = html:find(close, from + 2, true)
          if stop then
            last = stop + #close - 1
            text = '\\[' .. (environment and html:sub(from, last) or html:sub(from + 2, stop - 1)) .. '\\]'
          end
        else
          local close, next = opening == '\\(' and ')' or ']', from + 2
          while next do
            next = html:find('\\', next, true)
            if next and html:sub(next + 1, next + 1) == close then last = next + 1; break end
            next = next and next + 2
          end
        end
        text = text or html:sub(from, last)
        if last > from then
          text = text:gsub('<!%-%-.-%-%->', ''):gsub('<wbr%s*/?>', ''):gsub('%s*<br%s*/?>%s*', '\n'):gsub('\n%s*\n', '\n')
        end
        out[#out + 1] = text
      else
        if opening == '\\\\' then last = from + 1
        elseif html:find('^<pre[%s>]', from) then last = select(2, html:find('</pre>', from, true)) or from
        elseif html:find('^<code[%s>]', from) then last = select(2, html:find('</code>', from, true)) or from end
        out[#out + 1] = html:sub(from, last)
      end
      at = last + 1
    end
    return table.concat(out) .. html:sub(at)
  end
  -- LaTeX does not break the lines of a cell in a column without a width: a long sentence would leave the paper.
  local function columnWidths(tbl)
    local longest, word, blocks, total = {}, {}, false, 0
    for index = 1, #tbl.colspecs do
      if tbl.colspecs[index][2] then return end
      longest[index], word[index] = 1, 1
    end
    local function measure(rows)
      for _, row in ipairs(rows) do
        for index, cell in ipairs(row.cells) do
          if cell.col_span == 1 and longest[index] then
            local text = pandoc.utils.stringify(cell.contents:walk({Math = function(item) return pandoc.Str(('x'):rep(math.min(#item.text // 2 + 1, 20))) end}))
            longest[index] = math.max(longest[index], pandoc.text.len(text))
            for part in text:gmatch('%S+') do word[index] = math.max(word[index], pandoc.text.len(part)) end
          end
          blocks = blocks or #cell.contents > 1 or #cell.contents == 1 and cell.contents[1].t ~= 'Plain' and cell.contents[1].t ~= 'Para'
        end
      end
    end
    measure(tbl.head.rows)
    for _, body in ipairs(tbl.bodies) do measure(body.head); measure(body.body) end
    for _, length in ipairs(longest) do total = total + length end
    if total <= 75 and not blocks then return end
    -- Every column gets room for its longest word (a line to write on is one), and the rest by the length of the text.
    local least = 0
    for index = 1, #word do word[index] = (word[index] + 3) / 80; least = least + word[index] end
    local scale, rest = least > 1 and 1 / least or 1, math.max(0, 1 - least)
    for index = 1, #word do tbl.colspecs[index] = {tbl.colspecs[index][1], word[index] * scale + rest * longest[index] / total} end
  end
  function read(html)
    html = whole(visible(html)):gsub('<summary[^>]*>', '<p><strong>'):gsub('</summary>', '</strong></p>')
    return pandoc.read(html, 'html+tex_math_single_backslash').blocks:walk({Para = split, Plain = split, Header = split}):walk({
      Span = function(span)
        local found = place(span)
        return found and (found.inlines or pandoc.utils.blocks_to_inlines(found.blocks)) or span.content
      end,
      Math = formula,
      Image = function(image)
        -- The sources that the web page takes. The files of the question are in the project's build folder.
        -- Quarto gives a picture named *.tex to LaTeX as its source.
        local name = image.src:match('^ctm%-stack%-file:(.*)$')
        local path = name and options.file(name)
        if not path and (image.src:lower():match('%.tex$') or not image.src:match('^https?://') and not DATA[image.src:match('^data:image/(%a+)[;,]') or '']) then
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
        tbl.attr = pandoc.Attr()
        if latex then columnWidths(tbl) end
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
  -- Quarto replaces {{< env NAME >}} in code by the value. The text of a question is not the author's page: it stays as it is.
  local function keep(code)
    if code.text:find('{{<', 1, true) then code.attributes.shortcodes = 'false' end
    return code
  end
  out = out:walk({Code = keep, CodeBlock = keep})
  if options.notice then out:insert(1, pandoc.Para({pandoc.Strong({pandoc.Str(options.notice)})})) end
  if quarto.doc.is_format('pptx') then return out, boards end   -- Pandoc loses a table in a Div on a slide.
  -- In LaTeX the inner Div keeps the paragraphs apart in a layout cell.
  -- Ragged right: a line to write on that does not fit in its row moves to the next one, instead of into the margin.
  if latex then
    out = pandoc.Blocks({pandoc.RawBlock('latex', '{\\raggedright\\setcounter{MaxMatrixCols}{99}'), pandoc.Div(out), pandoc.RawBlock('latex', '\\par}')})
  end
  return pandoc.Div(out), boards
end
