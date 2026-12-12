<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
// Test-only oracle for the inputs of the pinned STACK that need no CAS: the options of a multiple choice input
// (stack_dropdown_input::adapt_to_model_answer in the display mode `casstring`), the extra options of an input
// (inputbase::internal_construct and validate_extra_options) and the parse of a student's text with an input's filters
// (inputbase::validate_contents_filters, stack_ast_container::make_from_student_source), including the digits of a number
// (get_decimal_digits). No CAS subprocess, database or Moodle runs. Input: {kind: "choice"|"options"|"student", cases: [...]}.
declare(strict_types=1);
ini_set('display_errors', 'stderr');
set_error_handler(function ($severity, $message, $file, $line) {
    throw new ErrorException($message, 0, $severity, $file, $line);
});
$stack = $argv[1];
require_once('../config.php');
require_once($stack . '/api/emulation/MoodleEmulation.php');
require_once($stack . '/stack/input/factory.class.php');
require_once($stack . '/stack/cas/cassecurity.class.php');
require_once($stack . '/stack/cas/ast.container.class.php');
require_once($stack . '/stack/cas/ast.container.silent.class.php');
require_once($stack . '/stack/input/algebraic/algebraic.class.php');
require_once($stack . '/stack/input/numerical/numerical.class.php');
require_once($stack . '/stack/input/units/units.class.php');
require_once($stack . '/stack/input/equiv/equiv.class.php');
$request = json_decode(file_get_contents('php://stdin'), true, 512, JSON_THROW_ON_ERROR);
$report = ['schema' => 1, 'php' => PHP_VERSION, 'cases' => []];

function plain_errors($errors) {
    return trim(html_entity_decode(strip_tags(is_array($errors) ? implode(' ', $errors) : (string)$errors)));
}
// The first call of the security machinery returns nothing; the run starts with one throw-away call.
$warm = stack_ast_container::make_from_student_source('x', '', new stack_cas_security(), []);
$warm->get_valid();

foreach ($request['cases'] as $case) {
    $row = [];
    if ($request['kind'] === 'choice') {
        $type = $case['type'];
        $input = stack_input_factory::make($type, 'ans1', $case['teacher'], null, ['options' => $case['options'] ?? ''], true);
        $property = new ReflectionProperty('stack_dropdown_input', 'ddlvalues');
        $property->setAccessible(true);
        $teacher = new ReflectionProperty('stack_dropdown_input', 'teacheranswervalue');
        $teacher->setAccessible(true);
        $errors = new ReflectionProperty('stack_input', 'errors');
        $errors->setAccessible(true);
        $input->adapt_to_model_answer($case['teacher']);
        $values = [];
        foreach ($property->getValue($input) as $key => $value) {
            $values[] = ['key' => (string)$key, 'value' => $value['value'], 'display' => $value['display'], 'correct' => $value['correct']];
        }
        $row = ['options' => $values, 'teacher' => $teacher->getValue($input), 'errors' => array_map('plain_errors', $errors->getValue($input))];
    } else if ($request['kind'] === 'options') {
        try {
            $input = stack_input_factory::make($case['type'], 'ans1', '1', null, ['options' => $case['options']], true);
            $errors = new ReflectionProperty('stack_input', 'errors');
            $errors->setAccessible(true);
            $row = ['errors' => array_map('plain_errors', $errors->getValue($input)), 'extra' => $input->get_extra_options()];
        } catch (Throwable $error) {
            $row = ['exception' => $error->getMessage()];
        }
    } else if ($request['kind'] === 'blank') {
        // inputbase::validate_student_response: the answer is BLANK when the contents of the response are empty or, without the option
        // allowempty, when is_blank_response holds (an empty text or the text EMPTYANSWER).
        $class = ['numerical' => 'stack_numerical_input', 'algebraic' => 'stack_algebraic_input', 'units' => 'stack_units_input'][$case['type']];
        $input = (new ReflectionClass($class))->newInstanceWithoutConstructor();
        $name = new ReflectionProperty('stack_input', 'name');
        $name->setAccessible(true);
        $name->setValue($input, 'ans1');
        $toContents = new ReflectionMethod($input, 'response_to_contents');
        $toContents->setAccessible(true);
        $contents = $toContents->invoke($input, ['ans1' => $case['text']]);
        $blank = new ReflectionMethod('stack_input', 'is_blank_response');
        $blank->setAccessible(true);
        $row = ['contents' => $contents, 'blank' => [] == $contents || (empty($case['allowempty']) && $blank->invoke($input, $contents))];
    } else if ($request['kind'] === 'numeric') {
        // inputbase::validation_display for a numerical input, with the answer as parsed and the three Maxima flags given.
        $input = (new ReflectionClass('stack_numerical_input'))->newInstanceWithoutConstructor();
        $extra = new ReflectionProperty('stack_input', 'extraoptions');
        $extra->setAccessible(true);
        $extra->setValue($input, $case['extra']);
        $parameters = new ReflectionProperty('stack_input', 'parameters');
        $parameters->setAccessible(true);
        $parameters->setValue($input, ['showValidation' => 1]);
        $answer = stack_ast_container::make_from_student_source($case['text'], '', new stack_cas_security(), [], [], 'Root', '.');
        $answer->get_valid();
        $stub = new class($case['flags']) {
            public function __construct(private array $flags) {}
            public function get_value() { return $this->flags['value']; }
            public function is_correctly_evaluated() { return true; }
            public function get_display() { return ''; }
            public function get_errors() { return ''; }
        };
        $additional = [];
        foreach (['floatnum', 'rationalnum', 'realnum'] as $name) {
            if (array_key_exists($name, $case['extra'])) {
                $additional[$name] = new $stub(['value' => $case['flags'][$name]]);
            }
        }
        $display = new ReflectionMethod('stack_input', 'validation_display');
        $display->setAccessible(true);
        $answerstub = new class($answer) {
            public function __construct(private $inner) {}
            public function is_correctly_evaluated() { return true; }
            public function get_decimal_digits() { return $this->inner->get_decimal_digits(); }
            public function is_int() { return $this->inner->is_int(); }
        };
        $lvars = new class { public function is_correctly_evaluated() { return true; } public function get_value() { return '[]'; } };
        $inert = new class { public function get_display() { return ''; } };
        $result = $display->invoke($input, $answerstub, $lvars, [], $additional, true, [], null, $inert, [], []);
        $row = ['valid' => $result[0], 'errors' => array_map('plain_errors', $result[1])];
    } else if ($request['kind'] === 'equiv') {
        // stack_equiv_input: the lines of a response (response_to_contents), each parsed with the rule Equivline and the input's filters
        // (validate_contents), and the list that caslines_to_answer writes from them. No CAS runs, so only the first part of validation.
        $input = (new ReflectionClass('stack_equiv_input'))->newInstanceWithoutConstructor();
        $set = function (string $name, $value) use ($input) {
            $property = new ReflectionProperty('stack_input', $name);
            $property->setAccessible(true);
            $property->setValue($input, $value);
        };
        $extra = ['allowempty' => !empty($case['allowempty']), 'comments' => !empty($case['comments'])];
        $set('extraoptions', $extra);
        $set('name', 'ans1');
        $set('parameters', ['grammarAutofixes' => stack_input_factory::convert_legacy_insert_stars((int)($case['mode'] ?? 0)),
            'forbidWords' => '', 'allowWords' => '', 'forbidFloats' => false]);
        $lines = new ReflectionMethod('stack_equiv_input', 'response_to_contents');
        $lines->setAccessible(true);
        $contents = $lines->invoke($input, ['ans1' => $case['text']]);
        $method = new ReflectionMethod('stack_input', 'validate_contents_filters');
        $method->setAccessible(true);
        [$secrules, $filters] = $method->invoke($input, new stack_cas_security());
        $out = [];
        $params = ['checkinggroup' => true, 'qmchar' => false, 'pmchar' => 1, 'nosemicolon' => true, 'keyless' => true,
            'dealias' => false, 'nounify' => 1, 'nontuples' => false];
        $strings = [];
        foreach ($contents as $line) {
            if ($line === 'EMPTYANSWER') {
                $out[] = ['empty' => true];
                continue;
            }
            $tooLong = strlen($line) > 32768;
            $answer = stack_ast_container::make_from_student_source($tooLong ? '' : $line, '', $secrules,
                array_merge($filters, ['910_inert_float_for_display', '912_inert_string_for_display']), [], 'Equivline', '.');
            $valid = $answer->get_valid();
            // STACK's own code raises for a `let` line that holds no assignment (MP_Let::toString reads a left side that is not there).
            try {
                $string = $answer->ast_to_string(null, $params);
            } catch (Throwable $error) {
                $out[] = ['crash' => $error->getMessage(), 'valid' => false, 'errors' => '', 'string' => 'EMPTYCHAR', 'comment' => false, 'text' => $line];
                continue;
            }
            $comment = $answer->is_string();
            $errors = plain_errors($answer->get_errors(true));
            if (!$extra['comments'] && $comment) {
                $valid = false;
                $errors = trim($errors . ' ' . plain_errors(stack_string('equivnocomments')));
            }
            $out[] = ['valid' => $valid, 'errors' => $errors, 'string' => $valid ? $string : 'EMPTYCHAR', 'comment' => $comment, 'text' => $line];
        }
        $row = ['lines' => $out];
    } else {
        // The filters depend on the input's parameters only; the constructor reads site settings that the oracle does not have.
        $class = ['numerical' => 'stack_numerical_input', 'algebraic' => 'stack_algebraic_input', 'units' => 'stack_units_input'][$case['type'] ?? 'algebraic'];
        $input = (new ReflectionClass($class))->newInstanceWithoutConstructor();
        $parameters = new ReflectionProperty('stack_input', 'parameters');
        $parameters->setAccessible(true);
        $parameters->setValue($input, ['grammarAutofixes' => stack_input_factory::convert_legacy_insert_stars((int)$case['mode']),
            'forbidWords' => $case['forbid'] ?? '', 'allowWords' => $case['allow'] ?? '', 'forbidFloats' => !empty($case['forbidfloat'])]);
        $method = new ReflectionMethod('stack_input', 'validate_contents_filters');
        $method->setAccessible(true);
        // A units input is validated in a security context with units, and so is every input of a question that has one (question.php: the
        // question has a units input or a Units* node), unless the input says `nounits` (inputbase::validate_student_response).
        $security = new stack_cas_security(($case['type'] ?? '') === 'units' || !empty($case['units']));
        if (!empty($case['nounits'])) {
            $security->set_units(false);
        }
        $security->set_forbiddenkeys($case['keys'] ?? []);
        [$secrules, $filters] = $method->invoke($input, $security);
        $answer = stack_ast_container::make_from_student_source($case['text'], '', $secrules, $filters, [], 'Root', '.');
        $row = ['valid' => $answer->get_valid(), 'errors' => plain_errors($answer->get_errors(true)), 'notes' => $answer->get_answernote(true)];
        if ($row['valid']) {
            $params = ['inputform' => true, 'qmchar' => false, 'pmchar' => 1, 'nosemicolon' => true, 'keyless' => true,
                'dealias' => true, 'nounify' => 1, 'nontuples' => false];
            $row['string'] = $answer->ast_to_string(null, $params);
            // STACK's own code raises on a list root (name->value of an MP_List): not a verdict of the input.
            try {
                $row['digits'] = $answer->get_decimal_digits();
                $row['isint'] = $answer->is_int();
            } catch (Throwable $error) {
                $row['digits'] = null;
                $row['isint'] = null;
            }
        }
    }
    $report['cases'][] = $row;
}
echo json_encode($report, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
