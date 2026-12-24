-- A formula of a question for PDF, Word and other files. Returns its TeX, and the command (or character) for which LaTeX must not get the formula, or nil.
--
-- MathJax reads more than LaTeX and Word do: plain TeX fractions and fonts, which Maxima writes ({{3}\over{8}}, {\it foo}), align inside a formula, \lt.
-- These are written in the usual way. And LaTeX runs commands that read and write files, while a question can come from someone else: LaTeX gets a formula
-- only if every command in it is on this list, which holds the commands of MathJax 3.2.2 (base and ams) that LaTeX has with the packages of Quarto.
local ALLOWED = {}
for word in ([[
  And Arrowvert Bbb Bbbk Big Bigg Biggl Biggm Biggr Bigl Bigm Bigr Box Bumpeq Cap Cup Delta Diamond Doteq Downarrow Finv Game Gamma Huge Im Join LARGE
  LaTeX Lambda Large Leftarrow Leftrightarrow Lleftarrow Longleftarrow Longleftrightarrow Longrightarrow Lsh Omega Phi Pi Pr Psi Re Rightarrow
  Rrightarrow Rsh S Sigma Subset Supset TeX Theta Uparrow Updownarrow Upsilon Vdash Vert Vvdash Xi above abovewithdelims acute aleph alpha amalg angle
  approx approxeq arccos arcsin arctan arg array arrowvert ast asymp atop atopwithdelims backepsilon backprime backsim backsimeq backslash bar barwedge
  because beta beth between big bigcap bigcirc bigcup bigg biggl biggm biggr bigl bigm bigodot bigoplus bigotimes bigr bigsqcup bigstar bigtriangledown
  bigtriangleup biguplus bigvee bigwedge binom blacklozenge blacksquare blacktriangle blacktriangledown blacktriangleleft blacktriangleright bmod
  boldsymbol bot bowtie boxdot boxed boxminus boxplus boxtimes brace bracevert brack breve buildrel bullet bumpeq cap cdot cdotp cdots centerdot cfrac
  check checkmark chi circ circeq circlearrowleft circlearrowright circledR circledS circledast circledcirc circleddash clubsuit colon color complement
  cong coprod cos cosh cot coth csc cup curlyeqprec curlyeqsucc curlyvee curlywedge curvearrowleft curvearrowright dagger daleth dashleftarrow
  dashrightarrow dashv dbinom ddagger ddddot dddot ddot ddots deg delta det dfrac diagdown diagup diamond diamondsuit digamma dim displaylines
  displaystyle div divideontimes dot doteq doteqdot dotplus dots dotsb dotsc dotsi dotsm dotso doublebarwedge doublecap doublecup downarrow
  downdownarrows downharpoonleft downharpoonright ell emptyset enspace epsilon eqcirc eqsim eqslantgtr eqslantless equiv eta eth exists exp
  fallingdotseq fbox flat forall frac frak framebox frown gamma gcd ge genfrac geq geqq geqslant gets gg ggg gggtr gimel gnapprox gneq gneqq gnsim grave
  gtrapprox gtrdot gtreqless gtreqqless gtrless gtrsim gvertneqq hat hbar hbox heartsuit hfil hfill hline hom hookleftarrow hookrightarrow hphantom
  hskip hslash hspace huge idotsint iff iiiint iiint iint imath impliedby implies in inf infty injlim int intercal intop iota jmath kappa ker kern lVert
  lambda land langle large lbrace lbrack lceil ldotp ldots le leadsto left leftarrow leftarrowtail leftharpoondown leftharpoonup leftleftarrows
  leftrightarrow leftrightarrows leftrightharpoons leftrightsquigarrow leftroot leftthreetimes leq leqq leqslant lessapprox lessdot lesseqgtr lesseqqgtr
  lessgtr lesssim lfloor lg lgroup lhd lim liminf limits limsup ll llap llcorner lll llless lmoustache ln lnapprox lneq lneqq lnot lnsim log
  longleftarrow longleftrightarrow longmapsto longrightarrow looparrowleft looparrowright lor lower lozenge lrcorner ltimes lvert lvertneqq maltese
  mapsto mathbb mathbf mathbin mathcal mathchoice mathclose mathfrak mathinner mathit mathnormal mathop mathopen mathord mathpunct mathrel mathring
  mathrm mathsf mathstrut mathtt max mbox measuredangle mho mid middle min mit mkern mod models moveleft moveright mp mskip mspace mu multimap
  nLeftarrow nLeftrightarrow nRightarrow nVDash nVdash nabla natural ncong ne nearrow neg negmedspace negthickspace negthinspace neq nexists ngeq ngeqq
  ngeqslant ngtr ni nleftarrow nleftrightarrow nleq nleqq nleqslant nless nmid nobreakspace nolimits nonscript normalsize not notin nparallel nprec
  npreceq nrightarrow nshortmid nshortparallel nsim nsubseteq nsubseteqq nsucc nsucceq nsupseteq nsupseteqq ntriangleleft ntrianglelefteq ntriangleright
  ntrianglerighteq nu nvDash nvdash nwarrow odot of oint omega ominus operatorname oplus oslash otimes overbrace overleftarrow overleftrightarrow
  overline overrightarrow overset overunderset overwithdelims owns parallel partial perp phantom phi pi pitchfork pm pmb pmod pod prec precapprox
  preccurlyeq preceq precnapprox precneqq precnsim precsim prime prod projlim propto psi qquad quad rVert raise rangle rbrace rbrack rceil restriction
  rfloor rgroup rhd rho right rightarrow rightarrowtail rightharpoondown rightharpoonup rightleftarrows rightleftharpoons rightrightarrows
  rightsquigarrow rightthreetimes risingdotseq rlap rmoustache root rtimes rule rvert scriptscriptstyle scriptsize scriptstyle searrow sec setminus
  sharp shortmid shortparallel shoveleft shoveright sideset sigma sim simeq sin sinh skew small smallfrown smallint smallsetminus smallsmile smash smile
  space spadesuit sphericalangle sqcap sqcup sqrt sqsubset sqsubseteq sqsupset sqsupseteq square stackrel star strut subset subseteq subseteqq subsetneq
  subsetneqq substack succ succapprox succcurlyeq succeq succnapprox succneqq succnsim succsim sum sup supset supseteq supseteqq supsetneq supsetneqq
  surd swarrow tan tanh tau tbinom text textbf textit textnormal textrm textsf textstyle texttt textup tfrac therefore theta thickapprox thicksim
  thinspace tilde times tiny to top triangle triangledown triangleleft trianglelefteq triangleq triangleright trianglerighteq twoheadleftarrow
  twoheadrightarrow ulcorner underbrace underleftarrow underleftrightarrow underline underrightarrow underset unlhd unrhd uparrow updownarrow
  upharpoonleft upharpoonright uplus uproot upsilon upuparrows urcorner vDash varDelta varGamma varLambda varOmega varPhi varPi varPsi varSigma varTheta
  varUpsilon varXi varepsilon varinjlim varkappa varliminf varlimsup varnothing varphi varpi varprojlim varpropto varrho varsigma varsubsetneq
  varsubsetneqq varsupsetneq varsupsetneqq vartheta vartriangle vartriangleleft vartriangleright vcenter vdash vdots vec vee veebar vert vphantom wedge
  widehat widetilde wp wr xi xleftarrow xrightarrow yen zeta
]]):gmatch('%a+') do ALLOWED[word] = true end
-- These need a package. The caller loads it.
local CANCEL = {cancel = true, bcancel = true, xcancel = true}
local SYMBOLS = '[{}%%&#$_|,:;! >/\\-]'
local FRACTIONS = {over = '\\frac', choose = '\\binom'}
local FONTS = {rm = 'rm', it = 'it', bf = 'bf', sf = 'sf', tt = 'tt', cal = 'cal', scr = 'cal'}
local RENAMED = {lt = '<', gt = '>', Tiny = '\\tiny ', cr = '\\\\', newline = '\\\\', notag = ' ', nonumber = ' '}
local PLAIN = {matrix = 'matrix', pmatrix = 'pmatrix', cases = 'cases'}
local TEXT = {text = true, textrm = true, textit = true, textbf = true, textsf = true, texttt = true, textnormal = true, textup = true, mbox = true, hbox = true, fbox = true}
local COLORS = {red = true, green = true, blue = true, cyan = true, magenta = true, yellow = true, black = true, gray = true, white = true, darkgray = true,
  lightgray = true, brown = true, lime = true, olive = true, orange = true, pink = true, purple = true, teal = true, violet = true}
-- An environment of its own becomes the one that stands inside a formula: that works in a table cell too, and numbers no line.
local OUTER = {align = 'aligned', alignat = 'alignedat', xalignat = 'alignedat', flalign = 'aligned', gather = 'gathered', multline = 'gathered', split = 'aligned',
  eqnarray = 'array', equation = ''}
local INNER = {aligned = true, alignedat = true, gathered = true, array = true, subarray = true, smallmatrix = true, matrix = true, pmatrix = true, bmatrix = true,
  Bmatrix = true, vmatrix = true, Vmatrix = true, cases = true}

-- What LaTeX must not get of a finished formula, or nil. This check reads the formula as LaTeX does and trusts nothing that wrote it.
local function unsafe(tex)
  if tex:find('%^%s*%^') then return '^^' end
  local at, depth = 1, 0
  while at <= #tex do
    local char = tex:sub(at, at)
    local word, last = tex:match('^\\(%a+)()', at)
    if word == 'begin' or word == 'end' then
      local name, after = tex:match('^{(%a+)}()', last)
      if not INNER[name or ''] then return '\\' .. word end
      at = after
    elseif word then
      -- XeLaTeX reads a letter such as é as a part of the command.
      if not (ALLOWED[word] or CANCEL[word] or FRACTIONS[word] or word == 'textasciicircum') or tex:find('^[\128-\255]', last) then return '\\' .. word end
      at = last
    elseif char == '\\' then
      if not tex:match('^\\' .. SYMBOLS, at) then return tex:sub(at, at + 1) end
      at = at + 2
    else
      if char == '%' or char == '#' then return char end
      depth = depth + (char == '{' and 1 or char == '}' and -1 or 0)
      if depth < 0 then return '}' end
      at = at + 1
    end
  end
  return depth > 0 and '{' or nil
end

return function(source, latex)
  local refused, cancel
  local function refuse(what) refused = refused or what; return '' end
  -- The end of the group that starts at `at`.
  local function groupEnd(tex, at)
    local depth = 0
    while at <= #tex do
      local char = tex:sub(at, at)
      if char == '\\' then at = at + 1
      elseif char == '{' then depth = depth + 1
      elseif char == '}' then depth = depth - 1; if depth == 0 then return at end end
      at = at + 1
    end
  end

  local convert
  -- The content of \text{...}: characters that stand for themselves on the web page, and formulas between dollar signs.
  local function text(tex)
    local out, at, font = '', 1, nil
    while at <= #tex do
      local word, last = tex:match('^\\(%a+)()', at)
      local char = tex:sub(at, at)
      if word and FONTS[word] then
        font = font or word ~= 'cal' and word ~= 'scr' and FONTS[word]; at = last + #tex:match('^%s*', last)
        if out:find('\\%a+$') then out = out .. '{}' end   -- what stands before and after must not become one command
      elseif char == '$' then
        local close = tex:find('$', at + 1, true)
        if not close then refuse('$'); return out end
        out = out .. '$' .. convert(tex:sub(at + 1, close - 1), false) .. '$'; at = close + 1
      elseif char == '{' and groupEnd(tex, at) then
        local close = groupEnd(tex, at)
        out = out .. '{' .. text(tex:sub(at + 1, close - 1)) .. '}'; at = close + 1
      elseif char == '\\' then
        local piece = word and '\\' .. word or tex:sub(at, at + 1)
        if word and not ALLOWED[word] or not word and not piece:match('^\\' .. SYMBOLS .. '$') then refuse(piece) end
        at = at + #piece
        out = out .. piece .. (word and tex:find('^[\128-\255]', at) and ' ' or '')
      else
        if latex and char:match('[_&#%%]') then char = '\\' .. char elseif latex and char == '^' then char = '\\textasciicircum{}' end
        out = out .. char; at = at + 1
      end
    end
    -- Word knows no font inside \text.
    return latex and font and '\\text' .. font .. '{' .. out .. '}' or out
  end

  -- `aligned`: the text is inside an environment, where & and \\ separate cells.
  function convert(tex, aligned)
    local at, before = 1, ''
    local done, rest, font, nested = '', '', nil, 0
    local cells, above, command, environments = false, nil, nil, {}
    local function closeFont()
      if font and rest:match('%S') then rest = '\\math' .. font .. '{' .. rest:gsub('^%s+', '') .. '}' end
      done, rest, font, nested = done .. rest, '', nil, 0
    end
    while at <= #tex do
      local word, last = tex:match('^\\(%a+)()', at)
      local char = tex:sub(at, at)
      local close = char == '{' and groupEnd(tex, at)
      local group = word and tex:match('^%s*(){', last)
      group = group and groupEnd(tex, group) and group
      if word == 'begin' or word == 'end' then
        local star, name, after = tex:match('^%s*{(%a+)(%*?)}()', last)
        star, name = name, star
        local inside = name and (OUTER[name] or INNER[name] and name)
        closeFont(); cells = true
        if not inside then return refuse('\\' .. word .. '{' .. (name or '') .. '}') end
        at = after
        if word == 'begin' then environments[#environments + 1] = name .. star
        elseif table.remove(environments) ~= name .. star then return refuse('\\end{' .. name .. star .. '}') end
        rest = rest .. (inside == '' and ' ' or '\\' .. word .. '{' .. inside .. '}' .. (name == 'eqnarray' and word == 'begin' and '{rcl}' or ''))
        local columns = name == 'array' and word == 'begin' and tex:match('^%s*(){', at)
        if columns and groupEnd(tex, columns) then   -- LaTeX has no dashed line between columns
          local stop = groupEnd(tex, columns)
          rest = rest .. '{' .. convert(tex:sub(columns + 1, stop - 1), false):gsub(':', '|') .. '}'; at = stop + 1
        end
      elseif word and FONTS[word] then
        closeFont()
        if group then   -- \rm{mod}(x, 3), as Maxima writes it: the font of the group only
          local stop = groupEnd(tex, group)
          rest = '\\math' .. FONTS[word] .. '{' .. convert(tex:sub(group + 1, stop - 1), false) .. '}'; at = stop + 1
        else font = FONTS[word]; at = last end
      elseif word and FRACTIONS[word] and not cells and not above then
        closeFont(); above, command, done, at = done, word, '', last
      elseif word and PLAIN[word] and group then
        local stop = groupEnd(tex, group)
        rest = rest .. '\\begin{' .. word .. '}' .. convert(tex:sub(group + 1, stop - 1), true) .. '\\end{' .. word .. '}'; at = stop + 1
      elseif word == 'label' and group then rest = rest .. ' '; at = groupEnd(tex, group) + 1
      elseif word == 'tag' and tex:match('^%*?%s*%b{}', last) then
        local star, content, after = tex:match('^(%*?)%s*(%b{})()', last)
        content = text(content:sub(2, -2))
        rest = rest .. '\\qquad\\text{' .. (star == '*' and content or '(' .. content .. ')') .. '}'; at = after
      elseif (word == 'color' or word == 'textcolor') and group then
        local stop = groupEnd(tex, group)
        local color = tex:sub(group + 1, stop - 1)
        local set = COLORS[color] and '\\color{' .. color .. '}' or ' '
        local from = word == 'textcolor' and tex:match('^%s*(){', stop + 1)
        at = stop + 1
        if from and groupEnd(tex, from) then
          rest = rest .. '{' .. set .. convert(tex:sub(from + 1, groupEnd(tex, from) - 1), false) .. '}'; at = groupEnd(tex, from) + 1
        else rest = rest .. set end
      elseif word and TEXT[word] and group then
        local stop = groupEnd(tex, group)
        rest = rest .. '\\' .. word .. '{' .. text(tex:sub(group + 1, stop - 1)) .. '}'; at = stop + 1
      elseif close then
        rest = rest .. '{' .. convert(tex:sub(at + 1, close - 1), aligned and before == 'substack') .. '}'; at = close + 1
      elseif char == '%' then at = tex:match('^[^\n]*()', at)   -- a comment
      else
        local piece = word and (RENAMED[word] or '\\' .. word) or char == '\\' and tex:sub(at, at + 1) or char
        at = word and last or at + (char == '\\' and 2 or 1)
        if word and tex:find('^[\128-\255]', at) then piece = piece .. ' ' end
        if word == 'left' then nested = nested + 1
        elseif word == 'right' then if font and nested == 0 then closeFont() end; nested = nested - 1
        elseif piece == '&' or piece == '\\\\' then
          closeFont(); cells = true
          if piece == '&' and not aligned and #environments == 0 then refuse('&') end
        elseif word and not RENAMED[word] then
          if CANCEL[word] then cancel = true elseif not ALLOWED[word] then refuse('\\' .. word) end
        elseif char == '\\' and not word and not piece:match('^\\' .. SYMBOLS .. '$') then refuse(piece)
        elseif char == '$' or char == '#' or char == '{' or char == '}' then refuse(char)
        elseif char == '^' and tex:sub(at, at) == '^' then refuse('^^') end
        rest = rest .. piece
      end
      if not (char == ' ' or char == '\n') then before = word or '' end
    end
    closeFont()
    if #environments > 0 then refuse('\\begin{' .. environments[#environments] .. '}') end
    if not above then return done end
    -- \left( a \over b \right) is right as it stands.
    local function whole(part) return select(2, part:gsub('\\left%A', '')) == select(2, part:gsub('\\right%A', '')) end
    if cells or not whole(above) or not whole(done) then return above .. '\\' .. command .. ' ' .. done end
    return FRACTIONS[command] .. '{' .. above .. '}{' .. done .. '}'
  end

  local out = convert(source:gsub('\u{A0}', ' '):gsub('−', '-'), false)
  -- MathJax breaks the line of a formula at \\, LaTeX and Word only inside an environment.
  local flat = out:gsub('\\begin%b{}.*\\end%b{}', ''):gsub('%b{}', '')
  if flat:find('\\\\', 1, true) then out = '\\begin{gathered}' .. out .. '\\end{gathered}' end
  if latex then refused = refused or unsafe(out) end
  return refused and source or out, refused, cancel
end
