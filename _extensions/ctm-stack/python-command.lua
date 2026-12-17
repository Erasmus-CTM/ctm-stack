-- Which Python the build runs. One rule, used wherever ctm-stack starts Python at build time, so that the
-- installation command (`python -m pip install ...`) and the build use the same interpreter:
--   1. CTM_STACK_PYTHON, then STACK_SYMPY_PYTHON (an older name): the full path of the Python to use;
--   2. otherwise `python` on Windows and `python3` elsewhere, as math-exercise does (it adds MATH_EXERCISE_PYTHON).
-- An empty variable counts as not set.
local M = {}

-- getenv: a function name -> text or nil (os.getenv; a test passes its own). osName: pandoc.system.os ('mingw32' is Windows).
function M.choose(getenv, osName)
  for _, name in ipairs({'CTM_STACK_PYTHON', 'STACK_SYMPY_PYTHON'}) do
    local value = getenv(name)
    if value ~= nil and value ~= '' then return value, name end
  end
  return osName == 'mingw32' and 'python' or 'python3', nil
end

-- The command that tells a teacher whether this Python has what the build needs.
function M.checkCommand(python)
  return python .. ' -c "import sympy, yaml; print(sympy.__version__)"'
end

-- Plain words for a Python that did not start or lacks a package. `source` is the variable that chose it (or nil).
function M.advice(python, source)
  return 'STACK cards are prepared with Python and SymPy when the page is built. The build used `' .. python .. '`'
    .. (source and (' (set by ' .. source .. ')') or '') .. '. To check it, run this in a terminal:\n  '
    .. M.checkCommand(python)
    .. '\nIt should print 1.13.3. If it fails, install the packages with `' .. python .. ' -m pip install pyyaml sympy==1.13.3`.'
    .. ' If your Python is somewhere else, set CTM_STACK_PYTHON to its full path.'
end

-- Whether a failed run looks like a Python that is missing or incomplete, and not a problem with the question.
-- `failure` is what pcall returned: a table with .output when the program ran and stopped, anything else when it did not start.
function M.looksLikeSetup(failure)
  if type(failure) ~= 'table' then return true end
  local output = failure.output or ''
  return output == '' or output:find('No module named', 1, true) ~= nil or output:find('ModuleNotFoundError', 1, true) ~= nil
end

return M
