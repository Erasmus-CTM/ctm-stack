-- SPDX-License-Identifier: AGPL-3.0-or-later
-- Both filters register the same dependency. Quarto copies it once, even on
-- a page that has both a STACK card and an equivalence reasoning exercise.
return function(ctm, folder, version, runtime)
  -- Keep offline builds self-contained, even if the online course uses
  -- a site-wide copy of Maxima.
  local shared = ctm.settings.string('stack', 'runtime-url')
  if shared == '' or ctm.assets.mode() == 'local' then shared = nil end
  if shared and (not shared:match('^[%w%._~/%-]+/$') or shared:find('//', 1, true)) then
    ctm.fail('ctm-stack: stack: runtime-url must be a folder on this site, written as a path that ends with / (for example ../../runtime/maxima-0123456789abcdef/); found ' .. shared)
  end
  local resources = {}
  for _, name in ipairs(runtime.files) do
    if type(name) ~= 'string' or name:sub(1,1) == '/' or name:find('\\',1,true)
        or name:find('..',1,true) or name:find('//',1,true) then ctm.fail('ctm-stack: unsafe native resource path') end
    if not shared then
      resources[#resources + 1] = {name = 'runtime-v4/' .. name, path = pandoc.path.join({runtime.root, name})}
    end
  end
  local script = {path = pandoc.path.join({folder, 'runtime-files.js'}), afterBody = true}
  if shared then script.attribs = {['data-runtime-url'] = shared} end
  quarto.doc.add_html_dependency({name = 'ctm-stack-runtime', version = version, scripts = {script}, resources = resources})
  return shared
end
