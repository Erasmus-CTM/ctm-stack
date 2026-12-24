-- PDF, Word, EPUB and other formats without the page's scripts: the text of a question with room to write. The grading data, the worked solution,
-- the feedback and the question note are not printed. `display` is what the page gets as well (see questionFragment in ctm-stack.js): the text, and
-- where the build put the inputs, validations, feedback and boards into it.
return function(display, inputs, options)
  local declared = {}
  for _, input in ipairs(inputs or {}) do declared[input.name] = input end

  local function line(length) return pandoc.Str(('_'):rep(length)) end
  -- In two parts, so that it wraps in a narrow column.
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

  -- LaTeX runs a formula, and the question can come from someone else: the commands that read or write files or build other commands are shown as text.
  local UNSAFE = {input = true, include = true, openin = true, openout = true, read = true, readline = true, write = true, immediate = true, special = true,
    directlua = true, latelua = true, catcode = true, csname = true, usepackage = true, verbatiminput = true, lstinputlisting = true, includegraphics = true, scantokens = true}
  -- Environments that MathJax reads inside a formula and LaTeX only outside of one.
  local OWN = {align = true, alignat = true, flalign = true, gather = true, multline = true, equation = true, eqnarray = true}
  local function formula(math)
    if not quarto.doc.is_format('latex') then return nil end
    local tex = math.text:gsub('%^%^+', '^'):gsub('\\(%a+)', function(word)
      if UNSAFE[word] then return '\\backslash\\mathrm{' .. word .. '}' end
    end)
    if OWN[tex:match('^%s*\\begin{(%a+)%*?}') or ''] then return pandoc.RawInline('latex', (tex:gsub('^%s+', ''):gsub('%s+$', ''))) end
    math.text = tex:gsub('{split}', '{aligned}')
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
      local items = {}
      for value, label in markup:gmatch('<input type="%a+" value="([^"]*)"> <span class="stack%-choice%-label">(.-)</span></label></div>') do
        if value ~= '' then items[#items + 1] = {pandoc.Plain(pandoc.Inlines({pandoc.Str('☐'), pandoc.Space()}) .. inlines(label))} end
      end
      return pandoc.Blocks({pandoc.BulletList(items)})
    end
    -- The syntax hint of the author stands in the box on the page as well.
    local hint = attribute(markup, 'value') or attribute(markup, 'placeholder')
    if markup:match('^<textarea') then
      hint = hint or unescape(markup:match('^<[^>]*>(.-)</textarea>') or '')
      local out = writingLines(4)
      if hint ~= '' then out:insert(1, pandoc.CodeBlock(hint)) end
      return out
    end
    local out = pandoc.Inlines({line(math.max(4, math.min(tonumber(attribute(markup, 'size')) or 15, 30)))})
    if hint and hint ~= '' then out = pandoc.Inlines({pandoc.Code(hint), pandoc.Space()}) .. out end
    return out
  end

  local places = {}
  local function place(span) return span.classes:includes('ctm-stack-place') and places[tonumber(pandoc.utils.stringify(span))] or nil end
  -- A paragraph with a list, a table or lines to write on in it becomes several blocks.
  local function split(block)
    local out, rest = pandoc.Blocks({}), pandoc.Inlines({})
    local function flush()
      while rest[1] and (rest[1].t == 'Space' or rest[1].t == 'SoftBreak' or rest[1].t == 'LineBreak') do rest:remove(1) end
      if #rest > 0 then out:insert(block.t == 'Para' and pandoc.Para(rest) or pandoc.Plain(rest)) end
      rest = pandoc.Inlines({})
    end
    for _, inline in ipairs(block.content) do
      local found = inline.t == 'Span' and place(inline)
      if found and pandoc.utils.type(found) == 'Blocks' then flush(); out:extend(found) else rest:insert(inline) end
    end
    if #out == 0 then return nil end
    flush()
    return out
  end
  function read(html)
    html = html:gsub('<summary[^>]*>', '<p><strong>'):gsub('</summary>', '</strong></p>')
    return pandoc.read(html, 'html+tex_math_single_backslash').blocks:walk({Para = split, Plain = split}):walk({
      Span = function(span)
        local found = place(span)
        if found then return pandoc.utils.type(found) == 'Blocks' and pandoc.utils.blocks_to_inlines(found) or found end
        return span.content
      end,
      Math = formula,
      -- Files in the question are in the project's build folder.
      Image = function(image)
        image.attr = pandoc.Attr('', {}, {width = image.attributes.width, height = image.attributes.height})
        local name = image.src:match('^ctm%-stack%-file:(.*)$')
        if name then image.src = options.file(name) end
        return image
      end,
      Link = function(link)
        if link.target:match('^ctm%-stack%-file:') or link.target:match('^#') then return link.content end
        return pandoc.Link(link.content, link.target)
      end,
      -- An id or a class of the author's HTML means something else to Quarto (#thm-x, .callout-note, a code block of an exercise).
      Code = function(code) return pandoc.Code(code.text) end,
      CodeBlock = function(code) return pandoc.CodeBlock(code.text) end,
      Table = function(tbl) tbl.attr = pandoc.Attr(); return tbl end,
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
        places[#places + 1] = pandoc.Blocks({pandoc.Para({pandoc.Emph({pandoc.Str(options.boardNote)})})})
      else
        places[#places + 1] = room(item.name, html:sub(from, to - 1))
      end
      pieces[#pieces + 1] = '<span class="ctm-stack-place">' .. #places .. '</span>'
    end
    at = to
  end
  pieces[#pieces + 1] = html:sub(at)
  local out = read(table.concat(pieces))
  if options.notice then out:insert(1, pandoc.Para({pandoc.Strong({pandoc.Str(options.notice)})})) end
  if quarto.doc.is_format('pptx') then return out, boards end   -- Pandoc loses a table in a Div on a slide.
  -- In LaTeX the inner Div keeps the paragraphs apart in a layout cell.
  if quarto.doc.is_format('latex') then out = pandoc.Blocks({pandoc.Div(out)}) end
  return pandoc.Div(out), boards
end
