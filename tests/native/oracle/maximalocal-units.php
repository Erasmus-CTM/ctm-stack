<?php
// The Maxima settings of the units that STACK's PHP generates for maximalocal.mac (stack_cas_casstring_units::maximalocal_units),
// run unmodified on the STACK source given as the first argument. native/units-maximalocal.mac is this output, one statement per line.
define('MOODLE_INTERNAL', 1);
class moodle_exception extends Exception {
}
require_once($argv[1] . '/stack/cas/casstring.units.class.php');
echo stack_cas_casstring_units::maximalocal_units();
