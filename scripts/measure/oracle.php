<?php
// Stock STACK's own compile of one question of a Moodle XML file, without a CAS: the Maxima source of its variables, of the teacher's answers and of
// its response trees, as STACK's PHP classes write them (scripts/measure/oracle.py runs that source in stock Maxima).
// usage: php oracle.php STACK_CLONE XML_FILE QUESTION_NAME   (the working directory holds config.php, which oracle.py writes)
declare(strict_types=1);
ini_set('display_errors', 'stderr');
[, $root, $file, $name] = $argv;
require_once('../config.php');
require_once($root . '/api/emulation/MoodleEmulation.php');
require_once($root . '/stack/cas/ast.container.class.php');
require_once($root . '/stack/cas/keyval.class.php');
require_once($root . '/stack/prt.class.php');

$document = simplexml_load_file($file);
$question = null;
foreach ($document->question as $candidate) {
    if ((string) $candidate['type'] === 'stack' && trim((string) $candidate->name->text) === $name) {
        $question = $candidate;
        break;
    }
}
if ($question === null) {
    fwrite(STDERR, "the file has no STACK question of this name\n");
    exit(1);
}

$security = new stack_cas_security();
$statics = new castext2_static_replacer([]);
$variables = new stack_cas_keyval((string) $question->questionvariables->text);
$variables->set_security($security);
$variables->get_valid();
$compiled = $variables->compile('question-variables', $statics);

$teacher = [];
foreach ($question->input as $input) {
    $answer = stack_ast_container::make_from_teacher_source((string) $input->tans, 'teacher-answer');
    $answer->get_valid();
    $teacher[(string) $input->name] = $answer->get_evaluationform();
}

$trees = [];
foreach ($question->prt as $tree) {
    $nodes = [];
    foreach ($tree->node as $element) {
        $node = new stdClass();
        foreach (['name' => 'nodename', 'answertest' => 'answertest', 'sans' => 'sans', 'tans' => 'tans', 'testoptions' => 'testoptions'] as $from => $to) {
            $node->$to = (string) $element->$from;
        }
        $node->quiet = (int) $element->quiet;
        foreach (['true', 'false'] as $branch) {
            foreach (['scoremode', 'score', 'penalty', 'nextnode', 'answernote'] as $field) {
                $node->{$branch . $field} = (string) $element->{$branch . $field};
            }
            $node->{$branch . 'feedback'} = (string) $element->{$branch . 'feedback'}->text;
            $node->{$branch . 'feedbackformat'} = FORMAT_HTML;
        }
        $nodes[$node->nodename] = $node;
    }
    // The first node is the only node that no branch leads to.
    $targets = [];
    foreach ($nodes as $node) {
        $targets[$node->truenextnode] = true;
        $targets[$node->falsenextnode] = true;
    }
    $first = '0';
    foreach ($nodes as $key => $node) {
        if (!isset($targets[$key])) {
            $first = (string) $key;
            break;
        }
    }
    $model = (object) ['name' => (string) $tree->name, 'autosimplify' => (int) $tree->autosimplify, 'feedbackstyle' => (int) $tree->feedbackstyle,
        'feedbackvariables' => (string) $tree->feedbackvariables->text, 'nodes' => $nodes, 'firstnodename' => $first];
    $lite = new stack_potentialresponse_tree_lite($model, (float) $tree->value);
    $inputs = [];
    foreach ($teacher as $key => $unused) {
        $inputs[$key] = true;
    }
    $trees[(string) $tree->name] = $lite->compile($inputs, $compiled['references']['write'], (float) $question->penalty, $security, 'prt/' . (string) $tree->name, $statics)
        + ['value' => (float) $tree->value];
}
echo json_encode(['variables' => $compiled['statement'], 'teacher' => $teacher, 'trees' => $trees, 'complexno' => (string) $question->complexno],
    JSON_UNESCAPED_UNICODE), "\n";
