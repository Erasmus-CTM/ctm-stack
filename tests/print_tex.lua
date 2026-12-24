-- Run by tests/test_print.py with `quarto pandoc lua`. Argument: the extension folder.
local convert = dofile(arg[1] .. '/print-tex.lua')
local function check(source, expected)
  local out, refused = convert(source, true)
  assert(not refused and out == expected, source .. '\n  gives ' .. tostring(refused and 'refused ' .. refused or out) .. '\n  not   ' .. expected)
end
-- What Maxima writes, and what MathJax reads and LaTeX does not.
check('{{{3}\\over{8}}}\\cdot{4}', '{{\\frac{{3}}{{8}}}}\\cdot{4}')
check('{{n}\\choose{k}}', '{\\binom{{n}}{{k}}}')
check('\\left(a \\over b\\right)', '\\left(a \\over  b\\right)')
check('{\\it foo}+{\\bf A}x', '{\\mathit{foo}}+{\\mathbf{A}}x')
check('\\left(\\rm{mod}(x,3)\\right)', '\\left(\\mathrm{mod}(x,3)\\right)')
check('\\begin{array}{cc} 1 & \\it x \\\\ 2 & y\\end{array}', '\\begin{array}{cc} 1 & \\mathit{x }\\\\ 2 & y\\end{array}')
check('A = \\begin{align} a&=b\\nonumber\\label{x}\\end{align}', 'A = \\begin{aligned} a&=b  \\end{aligned}')
check('\\begin{eqnarray*}a&=&b\\end{eqnarray*}', '\\begin{array}{rcl}a&=&b\\end{array}')
check('\\begin{equation}a=b\\tag{1}\\end{equation}', ' a=b\\qquad\\text{(1)} ')
check('\\pmatrix{1&2\\cr3&4}', '\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}')
check('x\\lt y', 'x< y')
check('\\iné', '\\in é')
check('\\text{\\in\\it put}', '\\text{\\textit{\\in{}put}}')
check('\\begin{array}{c:c}1&2\\end{array}', '\\begin{array}{c|c}1&2\\end{array}')
check('−1 \\\\ y = 2 % note', '\\begin{gathered}-1 \\\\ y = 2 \\end{gathered}')
check('\\text{a_b & $x_1$ 5\\%}', '\\text{a\\_b \\& $x_1$ 5\\%}')
check('\\textcolor{blue}{y}+\\color{\\input{a}}z', '{\\color{blue}y}+ z')
check("\\sqrt[3]{x}f'(x)\\{\\operatorname{sn}\\}", "\\sqrt[3]{x}f'(x)\\{\\operatorname{sn}\\}")
-- LaTeX must not get a formula that can read or write a file, build a command, or stop the document.
for _, source in ipairs({'\\input{a}', '^^69nput{a}', '\\InputIfFileExists{a}{}{}', '\\makeatletter\\@input{a}', '\\ExplSyntaxOn\\file_input:n{a}', '\\csname input\\endcsname a',
    '\\begin{gather}\\begin{filecontents}{a}x\\end{filecontents}\\end{gather}', '\\begin {input}{a}\\end{input}', '\\text{\\input{a}}', '\\text{$\\input{a}$}', '\\text{\\it\\input{a}}',
    '\\tag{\\input{a}}', '\\mathchoice{\\input a}{}{}{}', '\\begin{array}{>{\\input{a}}c}1\\end{array}', '{\\bf\\input{a}}', '{{1}\\over{\\input{a}}}', '\\pmatrix{\\input{a}}',
    '\\textcolor{red}{\\input{a}}', '\\immediate\\write18{a}', '\\def\\a{b}', '\\newcommand{\\a}{b}', '\\DeclareMathOperator{\\a}{b}', '\\openin', '\\special{a}', '\\directlua{a}', '\\catcode`\\%=12',
    -- What the converter drops must not join its neighbours.
    '\\in\\label{a}put{a}', '\\in\\color{zz}put{a}', '\\in\\begin{equation}put\\end{equation}{a}', '^\\label{z}^5cinput{a}', '^\\notag^5cinput{a}', '^ ^5cinput{a}',
    '{a', 'a}', '\\', '#1', 'a$b', 'a & b', '\\begin{matrix}1', '\\begin{matrix}1\\end{array}'}) do
  local out, refused = convert(source, true)
  assert(refused and out == source or source:match('^\\in\\') and out:match('^\\in +put') or source:match('^\\in\\color') and out:match('^\\in +put'), source .. ' is not refused: ' .. out)
end
print('ok')
