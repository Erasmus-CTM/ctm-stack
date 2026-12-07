<?php
// SPDX-License-Identifier: AGPL-3.0-or-later
// Test-only oracle for the answer-test calls of a response-tree node. It loads the unmodified controller and PRT class of the
// pinned STACK and prints, for every answer test of the controller, its option and simplification rules and the CAS call
// that prt.class.php:603-637 builds for each of the given nodes. No CAS subprocess, database or Moodle runs.
declare(strict_types=1);
ini_set('display_errors', 'stderr');
set_error_handler(function ($severity, $message, $file, $line) {
    throw new ErrorException($message, 0, $severity, $file, $line);
});
$stack = $argv[1];
require_once('../config.php');
require_once($stack . '/api/emulation/MoodleEmulation.php');
require_once($stack . '/stack/prt.class.php');
require_once($stack . '/stack/answertest/controller.class.php');
$request = json_decode(file_get_contents('php://stdin'), true, 512, JSON_THROW_ON_ERROR);
$report = ['schema' => 1, 'php' => PHP_VERSION, 'tests' => [], 'calls' => []];
foreach (array_keys(stack_ans_test_controller::get_available_ans_tests()) as $name) {
    $report['tests'][$name] = [
        'options' => stack_ans_test_controller::required_atoptions($name),
        'process' => stack_ans_test_controller::process_atoptions($name),
        'simplify' => stack_ans_test_controller::simp($name),
        'raw' => stack_ans_test_controller::required_raw($name),
        'staticNotes' => stack_ans_test_controller::static_answernotes($name),
    ];
}
foreach ($request['nodes'] as $row) {
    $node = (object)['answertest' => $row['test'], 'sans' => $row['sans'], 'tans' => $row['tans'], 'testoptions' => $row['options']];
    // prt.class.php:639-648 protects the names of two Maxima variables in the options before the call is built.
    $op = $node->testoptions;
    foreach (['assume_pos' => 'assumepos', 'assume_real' => 'assumereal'] as $key => $val) {
        $op = str_replace($key, $val, $op);
    }
    $node->testoptions = $op;
    $report['calls'][] = $row + ['call' => stack_potentialresponse_tree_lite::compile_node_answertest($node)];
}
echo json_encode($report, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE), "\n";
