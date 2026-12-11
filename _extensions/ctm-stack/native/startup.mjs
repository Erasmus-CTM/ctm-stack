// SPDX-License-Identifier: AGPL-3.0-or-later
import {readFileSync} from 'node:fs';

// The units of STACK. The stacklocallinux.mac that the STACK repository holds is a generated file that lags the PHP table of the units
// (STACK writes maximalocal.mac from stack_cas_casstring_units::maximalocal_units() when it is installed); the settings that the pinned PHP
// generates follow the load of that file (native/units-maximalocal.mac, one statement per line).
export const UNITS = readFileSync(new URL('units-maximalocal.mac', import.meta.url), 'utf8').split('\n').filter(line => line.startsWith('stack_unit_'));

export function startup(adapter, classified) {
  return adapter + [
    'ctm_emit(s):=printf(true,"~%~a~%",s)$', 'display2d:false$',
    'maxima_userdir:"/ctm"$',
    'load("/ctm/moodle-qtype_stack-master/stack/maxima/stacklocallinux.mac")$', ...UNITS,
    'display2d:false$', 'linel:1000000$', ':lisp ' + classified.trim(),
    'ctm_emit(sconcat("CTMSTACK-READY|",stackmaximaversion,"|",MAXIMA_VERSION_STR))$', '',
  ].join('\n');
}
