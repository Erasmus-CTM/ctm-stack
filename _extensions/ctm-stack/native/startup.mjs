// SPDX-License-Identifier: AGPL-3.0-or-later
import {readFileSync} from 'node:fs';

// The units of STACK. The stacklocallinux.mac that the STACK repository holds is a generated file that lags the PHP table of the units
// (STACK writes maximalocal.mac from stack_cas_casstring_units::maximalocal_units() when it is installed); the settings that the pinned PHP
// generates follow the load of that file (native/units-maximalocal.mac, one statement per line).
// Each line of the file is one assignment of one of the nine lists below and nothing else (a list in square brackets, ended by `$`): anything else in the
// file stops the startup, so that the file cannot carry a statement of its own into the runtime.
const UNIT_LINE = /^stack_unit_(?:si_prefix_(?:code|multiplier|tex)|si_unit_(?:code|conversions|tex)|other_unit_(?:code|conversions|tex)):\[[^$;\n]*\]\$$/;
export function unitStatements(text) {
  const lines = text.replace(/^\/\*[\s\S]*?\*\/\n/, '').split('\n').filter(line => line !== '');
  const names = lines.map(line => line.split(':')[0]);
  if (lines.length !== 9 || new Set(names).size !== 9 || !lines.every(line => UNIT_LINE.test(line))) throw new Error('units-maximalocal.mac: expected the nine list assignments of the units, one per line, and nothing else');
  return lines;
}
export const UNITS = unitStatements(readFileSync(new URL('units-maximalocal.mac', import.meta.url), 'utf8'));

export function startup(adapter, classified) {
  return adapter + [
    'ctm_emit(s):=printf(true,"~%~a~%",s)$', 'display2d:false$',
    'maxima_userdir:"/ctm"$',
    'load("/ctm/moodle-qtype_stack-master/stack/maxima/stacklocallinux.mac")$', ...UNITS,
    'display2d:false$', 'linel:1000000$', ':lisp ' + classified.trim(),
    'ctm_emit(sconcat("CTMSTACK-READY|",stackmaximaversion,"|",MAXIMA_VERSION_STR))$', '',
  ].join('\n');
}
