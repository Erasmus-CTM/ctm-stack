<?php
// Reads the expectations of STACK's own tests of the units input (tests/input_units_test.php at the pinned commit) without a CAS or Moodle:
// the test methods are run against recording stand-ins for the input, its state and the security object, and every assertion that compares
// a property of the state with a value is kept. Usage: php units-expectations.php <input_units_test.php> <work-directory>
// Output (JSON): one row per call of validate_student_response, with the input's parameters, the student's answer, the teacher's answer,
// the security (units, forbidden keys) and what STACK's test says the state is (status, note, contentsmodified, contentsdisplayed, errors, lvars).
declare(strict_types=1);

$source = $argv[1];
$work = $argv[2];
define('MOODLE_INTERNAL', true);

class stack_input {
    const BLANK = 'blank';
    const VALID = 'valid';
    const INVALID = 'invalid';
    const SCORE = 'score';
}
class stack_options {
    public $values = [];
    public function set_option($name, $value) {
        $this->values[$name] = $value;
    }
}
class stack_input_state {
    public function __construct(...$arguments) {
    }
}
class stack_cas_security {
    public $units;
    public $keys;
    public function __construct($units = false, $typeless = '', $allowed = '', $keys = []) {
        $this->units = $units;
        $this->keys = $keys;
    }
}
class Prop {
    public function __construct(public string $name, public stdClass $call) {
    }
}
class StateProbe {
    public function __construct(private stdClass $call) {
    }
    public function __get($name) {
        return new Prop($name, $this->call);
    }
}
class InputRecorder {
    public $parameters = [];
    public $calls = [];
    public function __construct(public string $type, public string $name, public string $teacher) {
        $GLOBALS['inputs'][] = $this;
    }
    public function set_parameter($name, $value) {
        $this->parameters[$name] = $value;
    }
    public function validate_student_response($answers, $options, $teacher, $security) {
        $call = new stdClass();
        $call->type = $this->type;
        $call->name = $this->name;
        $call->parameters = $this->parameters;
        $call->options = $options->values;
        $call->answers = $answers;
        $call->teacher = $teacher;
        $call->security = ['units' => $security->units, 'keys' => $security->keys];
        $call->expect = [];
        $GLOBALS['rows'][] = $call;
        return new StateProbe($call);
    }
    public function __call($method, $arguments) {
        // The model answer and its display are not about validation.
        return '';
    }
}
class stack_input_factory {
    public static function make($type, $name, $teacher, ...$more) {
        return new InputRecorder($type, $name, $teacher);
    }
}
function set_config(...$arguments) {
}
abstract class qtype_stack_testcase {
    public static function prepare_actual_maths($text) {
        return $text;
    }
    public function adapt_to_new_maxima($version) {
        return true;
    }
    public function assertEquals($expected, $actual) {
        if ($actual instanceof Prop) {
            $actual->call->expect[$actual->name] = ['value' => $expected, 'loose' => false];
        }
    }
    public function assert_equals_ignore_spaces_and_e($expected, $actual) {
        if ($actual instanceof Prop) {
            $actual->call->expect[$actual->name] = ['value' => $expected, 'loose' => true];
        }
    }
    public function __call($method, $arguments) {
        throw new RuntimeException('not recorded: ' . $method);
    }
}

$text = file_get_contents($source);
// The Moodle plumbing of the test file: not needed here.
$text = preg_replace('/^(global \$CFG;|require_once\(.*\);|defined\(.*\);)$/m', '', $text);
$text = str_replace('namespace qtype_stack;', 'namespace qtype_stack;', $text);
$file = $work . '/input_units_test_stripped.php';
file_put_contents($file, $text);
require($file);

$output = [];
$reflection = new ReflectionClass('qtype_stack\input_units_test');
foreach ($reflection->getMethods(ReflectionMethod::IS_PUBLIC) as $method) {
    if (strpos($method->name, 'test_') !== 0 || strpos($method->name, 'test_render') === 0) {
        continue;
    }
    $GLOBALS['rows'] = [];
    $instance = $reflection->newInstanceWithoutConstructor();
    try {
        $instance->{$method->name}();
    } catch (Throwable $error) {
        $output[] = ['test' => $method->name, 'error' => get_class($error) . ': ' . $error->getMessage()];
        continue;
    }
    foreach ($GLOBALS['rows'] as $row) {
        $output[] = ['test' => $method->name] + (array) $row;
    }
}
echo json_encode($output, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), "\n";
