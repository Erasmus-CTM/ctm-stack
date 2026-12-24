-- CTM STACK owns the card shell; backend preparation returns data only.
-- The interface level of ctm-libs that this filter needs (the table "Interface levels" in ctm-libs' docs/api.md): 5, for ctm.settings.declare;
-- level 4 brought the `stack` settings section, the ctm-stack catalogue, ctm.assets, ctm.variants and ctm.matrix. An older ctm-libs stops the
-- render with the update command.
local ctm = dofile(quarto.utils.resolve_path('ctm-bootstrap.lua'))('ctm-stack', {api = 5})
local pythonCommand = dofile(quarto.utils.resolve_path('python-command.lua'))
local optionNames = dofile(quarto.utils.resolve_path('option-names.lua'))
local installed, sequence, feedbackRequested, documentLanguage, pageLanguage = false, 0, false, 'en', 'en'
local feedback, seenBackends, seenLabels, warnedDefault = nil, {}, {}, false
local feedbackDefault = 'auto'
local nativePackageHash = nil
local function fail(message) assert(false, 'ctm-stack: ' .. message) end
local function escape(s) return tostring(s or ''):gsub('&','&amp;'):gsub('<','&lt;'):gsub('>','&gt;'):gsub('"','&quot;') end
local function json(value) return pandoc.json.encode(value):gsub('<','\\u003c'):gsub('>','\\u003e'):gsub('&','\\u0026') end
local function text(key, ...) return ctm.locale.text('ctm-stack', key, documentLanguage, ...) end
-- The notice of a card whose script does not run. The catalogue of the component (ctm-libs) has no text for it, so the component holds its own, for the
-- same languages and chosen by the same document language as `text`; an unknown language falls back to English.
local NEEDS_JAVASCRIPT = {en = 'This question needs JavaScript.', nb = 'Dette spørsmålet krever JavaScript.', nn = 'Dette spørsmålet krev JavaScript.',
  de = 'Diese Aufgabe benötigt JavaScript.', sv = 'Den här frågan kräver JavaScript.', da = 'Dette spørgsmål kræver JavaScript.'}
-- What a printed question says in the place of a JSXGraph board.
local BOARD_NOTE = {en = 'The interactive graph is on the web page.', nb = 'Den interaktive grafen er på nettsiden.', nn = 'Den interaktive grafen er på nettsida.',
  de = 'Die interaktive Grafik ist auf der Webseite.', sv = 'Den interaktiva grafen finns på webbsidan.', da = 'Den interaktive graf er på websiden.'}
-- A web page or slides, where the scripts run. Every other format prints the question (print-question.lua).
local function onPage() return quarto.doc.is_format('html:js') end
-- options.yml, the one list of the `#|` options of a card and of the keys of the `stack:` section (read by option-names.lua); nil when it cannot be read.
local optionsText
local function optionList()
  if optionsText == nil then
    local f = io.open(quarto.utils.resolve_path('options.yml'), 'r')
    optionsText = f and f:read('*a') or false
    if f then f:close() end
  end
  return optionsText or nil
end
-- ctm.settings reads the settings for web pages only. For the other formats its reader is run here: in the metadata, a page that sets one key of a
-- section has lost the project's other keys.
local pageMeta, printSettings
local SHARED_KEYS = {'stop-after', 'lang', 'save'}
local function printSetting(section, key)
  if not printSettings then
    printSettings = {}
    local sections = {'stack', 'ctm-assessment'}
    local function plain(value)
      local kind = pandoc.utils.type(value)
      if kind ~= 'table' and kind ~= 'List' then return kind == 'boolean' and value or pandoc.utils.stringify(value) end
      local out = {}
      for name, item in pairs(value) do out[name] = plain(item) end
      return out
    end
    local meta = {}
    for _, name in ipairs(sections) do if pageMeta[name] ~= nil then meta[name] = plain(pageMeta[name]) end end
    if next(meta) then
      local cli = quarto.config and quarto.config.cli_path and quarto.config.cli_path() or 'quarto'
      -- On stdin, as ctm-libs does it: other users can see a command line.
      local read, output = pcall(pandoc.pipe, cli, {'run', ctm.path('read-settings.ts')}, quarto.json.encode({projectDirectory=quarto.project.directory,
        inputFile=quarto.doc.input_file, profiles=quarto.project.profile, sections=sections, documentMeta=meta, assetsMeta={}}))
      if not read then fail('the settings reader failed: ' .. tostring(output)) end
      local result = quarto.json.decode((output:gsub('%s+$', '')))
      printSettings = result.settings or {}
      local strict = printSettings['ctm-assessment'] and printSettings['ctm-assessment'].strict
      if strict and tostring(strict.value) == 'true' then ctm.settings.enableStrict() end
      for _, warning in ipairs(result.warnings or {}) do quarto.log.warning(warning) end
      if result.errors and #result.errors > 0 then fail(table.concat(result.errors, '\n')) end
      -- A misspelt key under `stack:`, as ctm.settings.declare names it for a web page.
      local list = optionList()
      local known, isKnown, unknown = pandoc.List(SHARED_KEYS) .. (list and optionNames.settingsKeys(list, 'stack') or {}), {}, {}
      for _, name in ipairs(known) do isKnown[name] = true end
      for name, origin in pairs(#known > #SHARED_KEYS and result.keys and result.keys.stack or {}) do
        if not isKnown[name] then unknown[#unknown + 1] = 'stack: unknown option ' .. name .. ' (' .. tostring(origin) .. ') is ignored. Known options: ' .. table.concat(known, ', ') .. '.' end
      end
      table.sort(unknown)
      for _, warning in ipairs(unknown) do quarto.log.warning(warning) end
    end
  end
  local entry = printSettings[section] and printSettings[section][key]
  return entry and entry.value ~= nil and tostring(entry.value) or nil
end
local function needsJavaScript() return NEEDS_JAVASCRIPT[tostring(documentLanguage):match('^[a-z]+')] or NEEDS_JAVASCRIPT.en end
local function version()
  local f = assert(io.open(quarto.utils.resolve_path('_extension.yml'), 'r'))
  local value = f:read('*a'):match('\nversion:%s*([^%s]+)'); f:close(); return value
end
local function readFile(path)
  local f, why = io.open(path, 'rb'); if not f then fail('could not read ' .. path .. ': ' .. tostring(why)) end
  local value = f:read('*a'); f:close(); return value
end
local function requireCheckers() ctm.checkers.require('ctm-stack', '1.1') end
-- A `#|` option that options.yml does not list is a misspelling or an option that does not exist: the card would be built without it
-- (`#| feedbak: false` leaves the Feedback button on). quarto.log.warning is what `ctm-assessment: strict: true` collects and stops on.
local function warnUnknownOptions(opts)
  local list = optionList()
  if not list then return end
  for _, option in ipairs(optionNames.unknown(opts, list)) do
    quarto.log.warning('ctm-stack: ' .. (opts.label or 'a card without a label') .. ': `#| ' .. option.name .. '` is not an option of ctm-stack'
      .. (option.suggestion and (' (did you mean `' .. option.suggestion .. '`?)') or '') .. ' and is ignored.')
  end
end
local function options(source)
  local opts, active = {}, nil
  for line in (source .. '\n'):gmatch('([^\r\n]*)\n') do
    local body = line:match('^#| ?(.*)$')
    if body then
      local key, value = body:match('^([%w_-]+):%s*(.-)%s*$')
      if key then opts[key] = value; active = key
      elseif active and body:match('^%s') then
        if opts[active] == '|' then opts[active] = '' end
        opts[active] = opts[active] .. (opts[active] == '' and '' or '\n') .. body:gsub('^  ', '')
      elseif body:match('%S') then fail('only #| key: value options are allowed') end
    elseif line:match('%S') then fail('only #| key: value options are allowed') end
  end
  return opts
end
local function bool(opts, key, default)
  if opts[key] == nil then return default or false end
  if opts[key] == 'true' then return true end
  if opts[key] == 'false' then return false end
  fail(key .. ' must be true or false')
end
local function integer(opts, key, default, low, high)
  local n = tonumber(opts[key] or default)
  if not n or n ~= math.floor(n) or n < low or n > high then fail(key .. ' must be an integer from ' .. low .. ' to ' .. high) end
  return n
end
-- The page that a card is on. A PDF, Word or EPUB book is one document of all chapters, in which Quarto marks where each chapter starts.
local chapterFile
local function pageFile() return chapterFile or quarto.doc.input_file end
local function chapterStart(block)
  local mark = block.format == 'html' and block.text:match('^<!%-%- quarto%-file%-metadata: (%S+) %-%->')
  if not mark then return end
  local read, info = pcall(function() return pandoc.json.decode(quarto.base64.decode(mark), false) end)
  if read and quarto.project.directory and type(info.bookItemFile) == 'string' then
    chapterFile = pandoc.path.join({quarto.project.directory, info.bookItemFile})
  end
end
local function authoredPath(path)
  return pandoc.path.is_absolute(path) and path or pandoc.path.normalize(pandoc.path.join({pandoc.path.directory(pageFile()), path}))
end
local function setup()
  if installed then return end
  installed = true; requireCheckers()
  ctm.runtime.worker(); ctm.checkers.use('stack'); ctm.locale.use('ctm-stack'); ctm.matrix.use(); ctm.variants.use()
  ctm.deps.html({name = 'ctm-ui', stylesheets = {'ui/ctm-ui.css'}})
  quarto.doc.add_html_dependency({name = 'ctm-stack', version = version(),
    scripts = {{path = 'ctm-stack.js', afterBody = true}}, stylesheets = {'ctm-stack.css'},
    resources = {{name = 'backends/sympy.js', path = 'backends/sympy.js'},
      {name = 'backends/maxima.js', path = 'backends/maxima.js'}}})
end
local PICTURES = {png = true, jpg = true, jpeg = true, gif = true, webp = true, svg = true, bmp = true}
-- The path of a picture of a question in a printed file. A Markdown file beside its source refers to it, and Git ignores the build's own folder: the
-- picture is copied to PAGE_files, where Quarto keeps the figures of such a page.
local function printedFile(path)
  local folder = pandoc.path.directory(quarto.doc.input_file)
  if quarto.doc.is_format('markdown') and pandoc.path.normalize(pandoc.path.directory(quarto.doc.output_file)) == pandoc.path.normalize(folder) then
    local name = pandoc.path.split_extension(pandoc.path.filename(quarto.doc.input_file)) .. '_files/ctm-stack'
    pandoc.system.make_directory(pandoc.path.join({folder,name}), true)
    local from = assert(io.open(path,'rb')); local data = from:read('a'); from:close()
    local to = assert(io.open(pandoc.path.join({folder,name,pandoc.path.filename(path)}),'wb')); to:write(data); to:close()
    return name .. '/' .. pandoc.path.filename(path)
  end
  return pandoc.path.make_relative(path, folder, true)
end
local sharedRuntimeURL
local function nativeResources(runtime)
  if type(runtime) ~= 'table' or type(runtime.root) ~= 'string' or type(runtime.files) ~= 'table'
      or type(runtime.packageHash) ~= 'string' or #runtime.packageHash ~= 64
      or not runtime.packageHash:match('^[a-f0-9]+$') then fail('native producer returned invalid runtime resources') end
  if nativePackageHash then
    if nativePackageHash ~= runtime.packageHash then fail('a page must use one owned Maxima runtime package') end
    return
  end
  local resources = {}
  for _, name in ipairs({'stack-pin.js','card-worker.js','direct-runtime.js','browser-package.js','question-engine.js','equiv-engine.js','feedback.js','parsons-answer.js'}) do
    resources[#resources+1] = {name=name,path=quarto.utils.resolve_path('native/' .. name)}
  end
  local register = dofile(quarto.utils.resolve_path('native/runtime-assets.lua'))
  sharedRuntimeURL = register(ctm, quarto.utils.resolve_path('native'), version(), runtime)
  nativePackageHash = runtime.packageHash
  quarto.doc.add_html_dependency({name='ctm-stack-native',version=version(),
    scripts={{path=quarto.utils.resolve_path('native/runtime-config.js'),afterBody=true}},resources=resources})
end
-- Files embedded in a question (decoded by the build, see ctm_stack_native.file_resources): each is a
-- resource of a dependency whose script registers the served URLs in window.CTMStackFiles.
local function fileResources(files)
  if type(files) ~= 'table' or type(files.root) ~= 'string' or type(files.files) ~= 'table' or type(files.script) ~= 'string'
      or type(files.tag) ~= 'string' or not files.tag:match('^[a-f0-9]+$') or not files.script:match('^files%-[a-f0-9]+%.js$') then
    fail('native producer returned invalid question files')
  end
  local resources = {}
  for _, name in ipairs(files.files) do
    if type(name) ~= 'string' or not name:match('^[0-9a-f]+%-[A-Za-z0-9._-]+$') or name:find('..',1,true) then fail('unsafe question file name') end
    resources[#resources+1] = {name=name,path=pandoc.path.join({files.root,name})}
  end
  quarto.doc.add_html_dependency({name='ctm-stack-files-' .. files.tag,version=version(),
    scripts={{path=pandoc.path.join({files.root,files.script}),afterBody=true}},resources=resources})
end
-- Boards of STACK JSXGraph blocks: one host script and one shared frame
-- document (with the pinned JSXGraph files) per site, not per board.
local boardsInstalled = false
local function boardResources()
  if boardsInstalled then return end
  boardsInstalled = true
  local resources = {}
  for _, name in ipairs({'board.html','frame.js','jsxgraphcore.min.js','jsxgraph.min.css','stackjsxgraph.classic.js'}) do
    resources[#resources+1] = {name=name,path=quarto.utils.resolve_path('stack-board/' .. name)}
  end
  quarto.doc.add_html_dependency({name='ctm-stack-jsxgraph',version=version(),
    scripts={{path=quarto.utils.resolve_path('stack-board/host.js'),afterBody=true}},resources=resources})
end
local function authoredSource(block)
  local longest=0; for ticks in block.text:gmatch('`+') do longest=math.max(longest,#ticks) end
  local fence=string.rep('`',math.max(3,longest+1)); local attrs={'.stack-question'}
  if block.identifier ~= '' then attrs[#attrs+1]='#' .. block.identifier end
  for _,class in ipairs(block.classes) do if class ~= 'stack-question' then attrs[#attrs+1]='.' .. class end end
  for key,value in pairs(block.attributes) do
    if not key:match('^data%-ai%-feedback%-') and not key:match('^__ctm') then
      attrs[#attrs+1]=key .. '="' .. escape(value) .. '"'
    end
  end
  return fence .. '{' .. table.concat(attrs,' ') .. '}\n' .. block.text .. '\n' .. fence
end
local function sourcePanel(label, language, source)
  return '<details class="stack-source"><summary>' .. escape(label) .. '</summary><pre><code class="language-'
    .. language .. '">' .. escape(source) .. '</code></pre></details>'
end
local function render(block)
  if not block.classes:includes('stack-question') then return nil end
  local opts = options(block.text)
  if opts['python-checkers'] then fail('python-checkers: was removed; use checker: with check(response, symbols)') end
  if opts.seed then fail('seed: was removed; generate and review STACK variants instead') end
  warnUnknownOptions(opts)
  if not opts.label or not opts.label:match('^[%w][%w_.-]*$') or opts.label:find('..',1,true) then fail('STACK variants require a unique safe #| label:') end
  if seenLabels[opts.label] then fail('duplicate STACK label: ' .. opts.label) end
  seenLabels[opts.label] = true
  if not opts.file or opts.file == '' then fail('#| file: is required') end
  if not opts.question or opts.question == '' then fail('#| question: is required') end
  local cas = opts.cas or not onPage() and printSetting('stack','cas') or ctm.settings.choice('stack','cas',{'sympy','maxima'},{default='maxima'})
  if cas ~= 'sympy' and cas ~= 'maxima' then fail('cas must be sympy or maxima') end
  -- This is the build registry. The card controller has no backend branch.
  local defaulted = not opts.cas and not ctm.settings.string('stack','cas') and (onPage() or not printSetting('stack','cas'))
  if defaulted and not warnedDefault then
    warnedDefault = true
    -- A warning, because Quarto shows only warnings and errors by default and this is the switch every course sees once.
    -- It is one line per page and a build does not fail on it. In a strict build (ctm-assessment: strict: true) a warning
    -- stops the render, and a page that has nothing wrong must not fail, so there it is an info line.
    local message = 'ctm-stack: STACK cards without `cas:` use Maxima (the default); set `stack: cas: sympy` to keep SymPy.'
    if ctm.settings.strictWarnings and ctm.settings.strictWarnings() then quarto.log.info(message) else quarto.log.warning(message) end
  end
  if not seenBackends[cas] and next(seenBackends) then quarto.log.info('ctm-stack: this page mixes STACK backends') end
  local firstBackend = not seenBackends[cas]; seenBackends[cas] = true
  requireCheckers()
  if onPage() then setup() end
  sequence = sequence + 1
  local identifier = opts.label
  local file = authoredPath(opts.file)
  integer(opts,'variants',25,1,100)
  local mode, approval = ctm.variants.renderMode(), ctm.variants.approval()
  if not onPage() and (os.getenv('CTM_VARIANTS') or '') == '' then approval = printSetting('ctm-assessment','variants.approval') or approval end
  local request = {version=1,action='resolve',source=block.text,question='',options=opts,
    projectRoot=quarto.project.directory or pandoc.path.directory(quarto.doc.input_file),
    file=pageFile(),label=opts.label,manifest='_variants/' .. opts.label .. '.yml',
    approval=approval,renderMode=mode,backend=cas,language=pageLanguage,
    reviewCandidate=os.getenv('CTM_VARIANTS_REVIEW_CANDIDATE'),
    reviewCatalog=os.getenv('CTM_VARIANTS_REVIEW_CATALOG') == '1'}
  local args = {'-I',quarto.utils.resolve_path('question-variants.py'),'--stdin','--errors-to-stdout'}
  local python, pythonSource = pythonCommand.choose(os.getenv, pandoc.system.os)
  local ok, output = pcall(function()
    local environment = ctm.checkers.environment(nil,'stack')
    environment.CTM_VARIANTS_QUARTO = quarto.config.cli_path()
    return pandoc.system.with_environment(environment, function()
      return pandoc.pipe(python, args, json(request))
    end)
  end)
  if not ok then
    local detail = type(output) == 'table' and (output.output or tostring(output.error_code)) or tostring(output)
    -- A Python that is missing or lacks SymPy or PyYAML: say how to check it, in words and not as a traceback.
    if pythonCommand.looksLikeSetup(output) then detail = detail .. '\n' .. pythonCommand.advice(python, pythonSource) end
    if bool(opts,'diagnostics') and not onPage() then
      return {pandoc.Para({pandoc.Strong({pandoc.Str(text('unsupportedQuestion'))})}), pandoc.CodeBlock(detail)}
    elseif bool(opts,'diagnostics') then
      return pandoc.RawBlock('html','<section class="ctm-stack stack-diagnostic tex2jax_ignore mathjax_ignore" role="alert"><strong>'
        .. escape(text('unsupportedQuestion')) .. '</strong><pre>' .. escape(detail) .. '</pre></section>')
    end
    -- The default never falls back to SymPy; say how to choose it.
    fail('could not prepare ' .. opts.file .. ' / ' .. opts.question .. ': ' .. detail
      .. (defaulted and not detail:find('stack: cas: sympy',1,true)
        and '\n(cas: maxima is the default; `#| cas: sympy` on the card or `stack: cas: sympy` in the settings selects SymPy)' or '')
      .. (not onPage() and pageMeta.book and '\nIn a book, set `stack:` and `ctm-assessment: {variants: {approval: ...}}` in _quarto.yml: PDF, Word and EPUB files do not read them from a chapter.' or ''))
  end
  local resolved = pandoc.json.decode(output)
  if cas == 'maxima' and onPage() then nativeResources(resolved.nativeRuntime) end
  if cas == 'maxima' and onPage() and resolved.nativeFiles then fileResources(resolved.nativeFiles) end
  for _,warning in ipairs(resolved.warnings or {}) do quarto.log.warning('ctm-stack: ' .. opts.label .. ': ' .. warning) end
  -- Notes are information only, always shown (at `approval: agent`, that some variants were approved by an agent only: the level was chosen on purpose),
  -- so a strict build does not stop on them. An older ctm-checkers has no notes.
  for _,note in ipairs(resolved.notes or {}) do quarto.log.output('ctm-stack: ' .. opts.label .. ': ' .. note) end
  output = assert(resolved.payloadJSON,'ctm-stack: native variants returned no prepared payload')
  local payload = pandoc.json.decode(output)
  assert(payload.version == 2 and payload.variants and #payload.variants > 0, 'ctm-stack: backend prepare requires payload version 2 with variants')
  if not onPage() then
    local variant = payload.variants[1]
    local printed, boards = dofile(quarto.utils.resolve_path('print-question.lua'))(variant.display, payload.common and payload.common.inputs, {
      notice = variant.proposal and text('unapprovedVariant') or nil,
      warn = function(message) quarto.log.warning('ctm-stack: ' .. opts.label .. ': ' .. message .. '.') end,
      fail = function(message) fail(opts.label .. ': ' .. message) end,
      boardNote = BOARD_NOTE[tostring(documentLanguage):match('^[a-z]+')] or BOARD_NOTE.en,
      -- Only a picture that the question holds. The name comes from the text of the question.
      file = function(name)
        local extension = name:match('^[%w._-]+%.(%w+)$')
        if not PICTURES[(extension or ''):lower()] then return nil end
        for _, file in ipairs(resolved.nativeFiles and resolved.nativeFiles.files or {}) do
          if file == name then return printedFile(pandoc.path.join({resolved.nativeFiles.root,name})) end
        end
      end})
    if boards then quarto.log.output('ctm-stack: ' .. opts.label .. ': the interactive graph is not in this file.') end
    return printed
  end
  -- A board can also be in the feedback of a response tree, which the page shows after grading.
  if payload.common and payload.common.boards then boardResources() end
  for _, variant in ipairs(payload.variants) do
    if variant.display.question_html:find('class="stack-jsxgraph"', 1, true) then boardResources(); break end
  end
  -- A drag-and-drop input (ctm-libs' shared widget, with Sortable.js and its messages) is loaded for the pages that have one.
  for _, input in ipairs(payload.common and payload.common.inputs or {}) do
    if input.type == 'parsons' then
      -- ctm-libs from before the shared widget has no ctm.parsons: say so, and what to do, instead of a Lua error.
      if not ctm.parsons or type(ctm.parsons.use) ~= 'function' then
        fail('a drag-and-drop (parsons) input needs the shared drag-and-drop input of ctm-libs, which this CTM Assessment does not have. Update CTM Assessment: quarto add https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.zip')
      end
      ctm.parsons.use(); break
    end
  end
  -- An equivalence reasoning input (ctm-libs' shared widget and its messages) is loaded for the pages that have one.
  for _, input in ipairs(payload.common and payload.common.inputs or {}) do
    if input.type == 'equiv' then
      if not ctm.equiv or type(ctm.equiv.use) ~= 'function' then
        fail('an equivalence reasoning (equiv) input needs the shared equivalence input of ctm-libs, which this CTM Assessment does not have. Update CTM Assessment: quarto add https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.zip')
      end
      ctm.equiv.use(); break
    end
  end
  -- The class that holds the card's text back from the page's own typesetting until ctm-stack.js has put its filters into MathJax (see releaseCard).
  local attrs = ' class="ctm-stack tex2jax_ignore mathjax_ignore" data-stack-id="' .. escape(identifier) .. '" data-backend="' .. cas
    .. '" data-lang="' .. documentLanguage .. '" data-stop-after="' .. tostring(ctm.runtime.stopAfter('stack')) .. '"'
  local validation = opts.validation or ctm.settings.choice('stack','validation',{'button','instant'},{default='button'})
  if validation ~= 'instant' and validation ~= 'button' then fail('validation must be button or instant') end
  -- The Validate button is the only behaviour. `instant` is accepted so that pages that set it still build, and is reserved:
  -- the bounded, cancellable automatic validation that it would need is not shipped.
  attrs = attrs .. ' data-validation="button"'
  local useFeedback = feedbackRequested and (opts.feedback or feedbackDefault) ~= 'false'
  if opts.feedback and opts.feedback ~= 'true' and opts.feedback ~= 'false' and opts.feedback ~= 'auto' then fail('feedback must be auto, true or false') end
  if useFeedback then
    local selectionOpts = {['feedback-policy']=opts['feedback-policy'], label=opts.label or identifier}
    attrs = attrs .. ' data-stack-feedback="' .. escape(quarto.json.encode({
      context=feedback.context(block,opts,false), policySelection=feedback.selection(block,selectionOpts),
      language=opts['feedback-language'] or documentLanguage, uiLanguage=documentLanguage})) .. '"'
  end
  local save = opts.save or ctm.settings.choice('stack','save',{'answers','none'},{shared=true,default='answers'})
  if ctm.ui and ctm.ui.exercise then
    local record = ctm.ui.exercise{component='ctm-stack',id=opts.label or block.identifier,block=block,
      source=pandoc.utils.sha1(block.text):sub(1,16),save=save}
    for key,value in pairs(record.attributes or {}) do attrs = attrs .. ' ' .. key .. '="' .. escape(value) .. '"' end
  end
  -- The toolbar and the buttons are hidden, and the buttons disabled, until ctm-stack.js has set the card up: where it does not run, there is nothing to press.
  local toolbar = '<div class="stack-toolbar" hidden><span class="stack-variant-number visually-hidden ctm-sr-only" aria-live="polite"></span>'
    .. '<button type="button" class="stack-new-variant" disabled>' .. escape(text('newVariant')) .. '</button>'
    .. '<span class="stack-variant-approval" role="status"></span></div>'
  local buttons = '<button type="button" class="stack-validate" disabled>' .. escape(text('validateButton')) .. '</button>'
    .. '<button type="button" class="stack-check" disabled>' .. escape(text('checkButton')) .. '</button>'
    .. (payload.review and '<button type="button" class="stack-tests" disabled>' .. escape(text('testsButton')) .. '</button>' or '')
  local descriptor = firstBackend and '<script type="application/json" class="ctm-stack-backend" data-backend="' .. cas .. '">'
    .. json({id=cas,version=ctm.checkers.require('ctm-stack','1.1').version,adapter='backends/' .. cas .. '.js',
      runtimeHash=cas == 'maxima' and nativePackageHash or nil,runtimeURL=cas == 'maxima' and sharedRuntimeURL or nil,
      warm=(cas == 'maxima') or nil,requires={isolation=false}}) .. '</script>' or ''
  local sourcePanels = bool(opts,'source-panels',ctm.settings.bool('stack','source-panels',{default=false}))
  local source = sourcePanels and '<div class="stack-source-panels tex2jax_ignore mathjax_ignore">'
    .. sourcePanel(text('showSource'),'markdown',authoredSource(block))
    .. sourcePanel(text('showStackSource'),'xml',readFile(file)) .. '</div>' or ''
  -- The MathJax that ctm-stack.js starts when the page has none: the one of ctm-libs' asset list (assets.json), the version every CTM component uses.
  local mathjax = ctm.assets.url('mathjax3','es5/tex-chtml.js')
  return pandoc.RawBlock('html','<div class="stack-question-group ai-feedback-ignore">' .. descriptor
    .. '<section' .. attrs .. ' data-mathjax="' .. escape(mathjax) .. '">' .. toolbar
    -- The page holds none of the question's text: it is written by the question's author (and by the engine, from values that the build cannot see), so
    -- ctm-stack.js puts it into the card through its clean-up (setAuthorHTML), from the data below. Until then, and where the script does not run, the card says so.
    .. '<div class="stack-prompt stack-question"><p class="stack-pending" lang="' .. escape(documentLanguage) .. '">' .. escape(needsJavaScript()) .. '</p></div><div class="stack-actions" hidden>' .. buttons
    .. '</div><div class="stack-result" aria-live="polite"></div><div class="stack-generalfeedback" hidden></div>'
    -- Keep backend map order: qtest diagnostics follow the authored PRT order.
    .. '<script type="application/json" class="ctm-stack-data">' .. output:gsub('<','\\u003c'):gsub('>','\\u003e'):gsub('&','\\u0026') .. '</script></section>' .. source .. '</div>')
end
local function detect(doc)
  ctm.settings.load(doc.meta); documentLanguage = ctm.locale.resolve('ctm-stack')
  if not onPage() then
    pageMeta = doc.meta
    local found = false
    doc:walk({CodeBlock=function(b) found = found or b.classes:includes('stack-question') end})
    if not found then return doc end
    -- Files that are again the source of another program, which would run commands in the text of a question.
    local source = FORMAT:match('^[%a]+')
    if ({context=true,texinfo=true,asciidoc=true,asciidoctor=true,rst=true,org=true,man=true,ms=true})[source] then
      fail('a STACK question cannot be printed in the format ' .. source .. '. Use PDF, Word, EPUB, Typst or Markdown, or show the card only on web pages (::: {.content-visible when-format="html"})')
    end
    local own = printSetting('stack','lang') or printSetting('ctm-assessment','lang')
    if own then documentLanguage = ctm.locale.language('ctm-stack', own) end
    pageLanguage = (own or tostring((ctm.locale.tag('stack','lang')))):lower():gsub('%-','_')
    return doc
  end
  -- The keys of the `stack:` section are the `where: settings` entries of options.yml (stop-after, lang and save are shared, and ctm-libs knows them).
  -- ctm-libs warns once about every other key written there, so that `ctm-assessment: strict: true` stops on a misspelt setting.
  -- A list that names no key (options.yml unreadable) declares nothing, as for a card's options: saying nothing rather than warning about every key.
  local list = optionList()
  local settingsKeys = list and optionNames.settingsKeys(list, 'stack') or {}
  if #settingsKeys > 0 then ctm.settings.declare('stack', settingsKeys) end
  -- The language that the [[lang]] blocks of a question are chosen by is the page's own tag (stack: lang, ctm-assessment: lang, then Quarto's lang), lower-cased with `_` for `-`
  -- (fi-FI is fi_fi), not the language of this extension's own messages: documentLanguage is the catalogue that has the tag (fi has none, so it is en there).
  pageLanguage = (tostring((ctm.locale.tag('stack','lang'))):lower():gsub('%-','_'))
  if pageLanguage == '' then pageLanguage = 'en' end
  local wanted, explicit = false, false
  local setting, origin = ctm.settings.choice('stack','feedback',{'auto','true','false'},{default='auto'})
  feedbackDefault = setting
  doc:walk({CodeBlock=function(b) if b.classes:includes('stack-question') then
    local opts=options(b.text); if opts.feedback == 'true' then explicit=true end; if opts.feedback ~= 'false' and setting ~= 'false' or opts.feedback == 'true' then wanted = true end
  end end})
  feedbackRequested = wanted and ctm.feedback.enabled()
  if explicit then feedbackRequested = ctm.feedback.request('ctm-stack',wanted,'#| feedback: true')
  elseif setting == 'true' then feedbackRequested = ctm.feedback.request('ctm-stack',wanted,'feedback: true' .. (origin and ' in ' .. origin or '')) end
  feedback = ctm.feedback
  return doc
end
return {{Pandoc=detect},{Callout=function(c) return feedbackRequested and feedback.markCallout(c) or c end},
  {Pandoc=function(doc)
    if feedbackRequested then doc=feedback.prepare(doc) end
    doc.blocks=doc.blocks:walk({RawBlock=not onPage() and chapterStart or nil,CodeBlock=render})
    if onPage() and ctm.ui and ctm.ui.finalize then doc=ctm.ui.finalize(doc) end
    return doc
  end}}
