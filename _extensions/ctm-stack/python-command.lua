-- Which Python the build runs. One rule, used wherever ctm-stack starts Python at build time, so that the
-- installation command (`python3 -m pip install ...`) and the build use the same interpreter:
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

-- A program name as it is typed in a terminal: in double quotes when a path holds a space, so that `C:\Program Files\Python\python.exe` can be pasted.
local function typed(python)
  if python:find('[%s"]') then return '"' .. python:gsub('"', '') .. '"' end
  return python
end
M.typed = typed

-- The command that tells a teacher whether this Python has what the build needs.
function M.checkCommand(python)
  return typed(python) .. ' -c "import sympy, yaml; print(sympy.__version__)"'
end

-- Plain words for a Python that did not start or lacks a package. `source` is the variable that chose it (or nil).
function M.advice(python, source)
  return 'STACK cards are prepared with Python and SymPy when the page is built. The build used `' .. typed(python) .. '`'
    .. (source and (' (set by ' .. source .. ')') or '') .. '. To check it, run this in a terminal:\n  '
    .. M.checkCommand(python)
    .. '\nIt should print 1.13.3. If it fails, install the packages with `' .. typed(python) .. ' -m pip install pyyaml sympy==1.13.3`.'
    .. ' If your Python is somewhere else, set CTM_STACK_PYTHON to its full path.'
end

-- Whether a failed run looks like a Python that is missing or incomplete, and not a problem with the question or with something else.
-- `failure` is what pcall returned. A program that ran and stopped: a table with .output, or, inside pandoc.system.with_environment (where
-- ctm-stack.lua runs Python), an error whose text is "Error running <program> (error code <n>): <what it printed>" ("<no output>" when it
-- printed nothing). A program that did not start: the text of the error.
-- Only the packages that the advice installs count (and mpmath, which SymPy needs): a missing ctm_checkers is a fault of the CTM Assessment
-- installation, which `pip install` does not mend. A negative error code is a program that the system stopped, not a missing Python.
local PACKAGES = {sympy = true, yaml = true, mpmath = true}
local function missingPackage(output)
  if output == '' then return true end
  local name = output:match("No module named '([%w_]+)") or output:match('ModuleNotFoundError:%s*([%w_]+)')
  return name ~= nil and PACKAGES[name] == true
end
function M.looksLikeSetup(failure)
  if type(failure) == 'table' then
    if (tonumber(failure.error_code) or 0) < 0 then return false end
    return missingPackage(failure.output or '')
  end
  local message = tostring(failure)
  local code, output = message:match('^Error running .- %(error code (%-?%d+)%): (.*)$')
  if output then
    if tonumber(code) < 0 then return false end
    output = output:gsub('%s+$', '')
    return missingPackage(output == '<no output>' and '' or output)
  end
  message = message:lower()
  for _, sign in ipairs({'does not exist', 'cannot find', 'not found', 'no such file', 'permission denied', 'cannot run', 'could not find'}) do
    if message:find(sign, 1, true) then return true end
  end
  return false
end

return M
