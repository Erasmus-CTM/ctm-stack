# SPDX-License-Identifier: AGPL-3.0-or-later AND GPL-3.0-or-later
# Derived from STACK (https://github.com/maths/moodle-qtype_stack, commit 33383047af39; copyright the University
# of Edinburgh, Aalto University and STACK's other contributors; STACK states GPL version 3 or later). See NOTICE.
"""Compile a checked PRT intermediate representation into scoped Maxima.

This is a compiler, not a Python response-tree interpreter. Native tests run
in runtime-v4. The IR distinguishes Python checker calls so a later explicit
continuation implementation can reuse the existing H1 checker contract.

Semantics are tested independently and compared with pinned STACK; upstream
PHP is a reference, not the specification of mathematical correctness.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
import json


def quote(value):
    return '"'+str(value).replace('\\','\\\\').replace('"','\\"')+'"'


def identifier(value):
    if not isinstance(value,str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]*|%[A-Za-z][A-Za-z0-9]*',value) or value.startswith('ctm_'):
        raise ValueError('Invalid PRT identifier')
    return value


def numeric(value):
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('PRT scores and penalties must be finite numbers')
    return str(value)


@dataclass(frozen=True)
class NativeTest:
    name: str
    student: str
    teacher: str
    options: str
    raw_name: str
    required_options: object
    simplify: bool
    requires_raw: bool


@dataclass(frozen=True)
class PythonCheck:
    """An explicit continuation boundary; never masquerades as a native AT."""
    descriptor: object


@dataclass(frozen=True)
class Branch:
    mode: str
    score: object
    next_node: str | None
    note: str
    feedback: str | None
    # The branch's own penalty (prt.class.php:705-730, 803-830): None takes the question's penalty, a number is
    # used as written, a string is a Maxima expression evaluated when the branch is taken.
    penalty: object = None


@dataclass(frozen=True)
class Decision:
    id: str
    predicate: NativeTest | PythonCheck
    on_true: Branch
    on_false: Branch
    quiet: bool


@dataclass(frozen=True)
class ResponseTree:
    name: str
    nodes: tuple
    arguments: tuple
    feedback_names: tuple
    feedback_program: str | None
    simplify: bool
    penalty: object
    start: str = '0'
    # Feedback variables of the name of a question variable or an input: copies that start with that value.
    feedback_inherited: tuple = ()
    # Functions that the feedback variables define: local to the response tree function.
    feedback_functions: tuple = ()
    # The statements of the feedback variables, each as [text, label]; the tree evaluates them one at a time.
    feedback_steps: tuple = ()


def tree_from_model(model,parsed,traits):
    nodes=[]
    for node in model['nodes']:
        source=parsed['nodes'][node['name']]
        if node['test']=='PythonChecker':
            predicate=PythonCheck({'sans':node['student'],'teacher':source['teacher'],
                                   'options':json.loads(node['options'])})
        else:
            flags=traits[node['test']]
            predicate=NativeTest(node['test'],source['student'],source['teacher'],source['options'],node['student'].strip(),
                flags['options'],flags['simplify'],flags['raw'])
        branches=[]
        for side in ['true','false']:
            branch=node[side]
            branches.append(Branch(branch['mode'],branch['score'],None if branch['next']==-1 else str(branch['next']),
                branch['note'],source[side+'Feedback'],
                source.get(side+'Penalty',branch.get('penalty'))))
        nodes.append(Decision(node['name'],predicate,*branches,node['quiet']))
    # questiontype.php:380-402: the first node is the only node that no branch leads to (the names need not start at 0).
    targets={str(node[side]['next']) for node in model['nodes'] for side in ['true','false'] if node[side]['next']!=-1}
    roots=[node['name'] for node in model['nodes'] if node['name'] not in targets]
    if len(roots)!=1:raise ValueError('PRT needs exactly one root node')
    return ResponseTree(model['name'],tuple(nodes),tuple(parsed['required']),tuple(parsed['feedbackNames']),
        parsed['feedbackStatement'],model['autosimplify'],parsed['defaultPenalty'],start=roots[0],
        feedback_inherited=tuple(parsed.get('feedbackInherited',())),
        feedback_functions=tuple(parsed.get('feedbackFunctions',())),
        feedback_steps=tuple((text,label) for text,label in parsed.get('feedbackSteps',())))


def topological(tree):
    """Validate the graph and produce a deterministic Kahn order.

    Execution uses one active-node label. This differs deliberately from
    upstream's reverse-postorder and accumulated-exit-set implementation.
    """
    nodes={node.id:node for node in tree.nodes}
    if len(nodes)!=len(tree.nodes) or tree.start not in nodes or not nodes:
        raise ValueError('PRT needs unique nodes and an explicit start')
    edges={key:set() for key in nodes};incoming={key:0 for key in nodes}
    for node in tree.nodes:
        for branch in [node.on_true,node.on_false]:
            if branch.mode not in ('=','+','-','*'):
                raise ValueError('Unknown PRT score mode: '+branch.mode)
            numeric(branch.score)
            if branch.penalty is not None and not isinstance(branch.penalty,str):
                numeric(branch.penalty)
            if branch.next_node is not None:
                if branch.next_node not in nodes:
                    raise ValueError('PRT has a dangling next node')
                edges[node.id].add(branch.next_node)
        for target in edges[node.id]:
            incoming[target]+=1
    reached=set();pending=[tree.start]
    while pending:
        key=pending.pop()
        if key in reached:
            continue
        reached.add(key);pending.extend(edges[key])
    if reached!=set(nodes):
        raise ValueError('PRT contains unreachable nodes')
    ready=[key for key in nodes if incoming[key]==0];ordered=[]
    while ready:
        key=ready.pop(0);ordered.append(nodes[key])
        for target in edges[key]:
            incoming[target]-=1
            if incoming[target]==0:
                ready.append(target)
        ready.sort(key=lambda key:list(nodes).index(key))
    if len(ordered)!=len(nodes):
        raise ValueError('PRT contains a cycle')
    return ordered


def compile_tree(tree):
    identifier(tree.name);numeric(tree.penalty)
    arguments=[identifier(n) for n in tree.arguments]
    if len(arguments)!=len(set(arguments)) or len(arguments)>32:
        raise ValueError('PRT argument list is invalid')
    ordered=topological(tree)
    native_raw=any(isinstance(n.predicate,NativeTest) and n.predicate.requires_raw for n in ordered)
    if native_raw:
        arguments.append('_INPUT_STRING')
    continuations={node.id:node.predicate.descriptor for node in ordered if isinstance(node.predicate,PythonCheck)}
    if continuations:
        arguments.extend(['ctm_resume','ctm_reply'])
    function='ctm_prt_'+tree.name
    signature=function+'('+','.join(arguments)+')'
    internal=['ctm_score:0','ctm_penalty:0','ctm_feedback:""','ctm_path:[]','ctm_notes:[]',
        'ctm_active:'+quote(tree.start),'ctm_test','ctm_caught','ctm_delta','simp',
        '%ERR:["stack_map"]','%NOTES:["stack_map"]','%FEEDBACK:["stack_map"]']
    if continuations:internal.append('ctm_saved')
    inherited=set(tree.feedback_inherited)
    locals_=internal+[identifier(n)+(':'+n if n in inherited else '') for n in tree.feedback_names if n!='simp']
    # Maxima accepts one local(...) call per block, as a statement of that block: the functions the feedback variables define.
    body=(['local('+','.join(identifier(n) for n in tree.feedback_functions)+')'] if tree.feedback_functions else [])
    body.append('simp:'+('true' if tree.simplify else 'false'))

    def tolerated(expression):
        # The feedback variables are evaluated one statement at a time, as the PHP does (`_EC(errcatch(...))` for each statement). A statement that
        # ends in a Maxima error is passed over: its error is recorded (_EC, as STACK does) and cleared, the names of the statement stay as they were and
        # the tree goes on. A condition that is not a Maxima error (a Lisp error, "internal") stops the tree: `errcatch` of a statement would catch it too,
        # so each statement is classified by its own ctm_classified_errcatch.
        if not tree.feedback_steps:
            return ['ctm_caught:ctm_classified_errcatch('+expression+')',
                'if ctm_caught[1]#"ok" then return(["CTM_PRT_ERROR",ctm_caught[1],"feedback variables"])',
                '%ERR:["stack_map"]']
        steps=[]
        for text,where in tree.feedback_steps:
            steps.extend(['ctm_caught:ctm_classified_errcatch('+text+')',
                'if ctm_caught[1]="internal" then return(["CTM_PRT_ERROR","internal","feedback variables"])',
                'if ctm_caught[1]="learner" then _EC([],'+quote(where)+')'])
        return [*steps,'%ERR:["stack_map"]']

    def checked(expression,where):
        # Preserve internal-fault classification across an authored compiled
        # function. A nested errcatch must not turn a runtime fault into a
        # mathematical false branch or reuse an earlier test's temporary.
        return ['ctm_caught:ctm_classified_errcatch('+expression+')',
            'if ctm_caught[1]#"ok" then return(["CTM_PRT_ERROR",ctm_caught[1],'+quote(where)+'])',
            'if length(%ERR)>1 then return(["CTM_PRT_ERROR","author",'+quote(where)+'])']

    if continuations:
        fields=['ctm_score','ctm_penalty','ctm_feedback','ctm_path','ctm_notes','ctm_active']
        initialize=tolerated(tree.feedback_program) if tree.feedback_program else ['false']
        restore=['simp:false','ctm_saved:eval_string(ctm_resume)',
                 *[key+':ctm_saved['+str(index+1)+']' for index,key in enumerate(fields)]]
        body.extend(initialize)
        body.append('if stringp(ctm_resume) then ('+','.join(restore)+')')
    elif tree.feedback_program:
        body.extend(tolerated(tree.feedback_program))
    for node in ordered:
        if isinstance(node.predicate,PythonCheck):
            descriptor=node.predicate.descriptor
            if not isinstance(descriptor,dict) or set(descriptor)!={'sans','teacher','options'}:
                raise ValueError('Invalid PythonChecker continuation descriptor')
            saved='block([fpprintprec:0],string(['+','.join(fields)+']))'
            steps=['if not listp(ctm_reply) then return(["CTM_PYTHON",'+quote(node.id)+','+saved+',block([ctm_print_value:'+descriptor['teacher']+',fpprintprec:0],string(ctm_print_value))])',
                   'ctm_test:[true,ctm_reply[1],"",ctm_reply[2]]','ctm_reply:false']
        else:
            test=node.predicate;identifier(test.name)
            args=[test.student,test.teacher]
            if test.required_options is True or test.required_options=='optional' and test.options:
                if not test.options:
                    raise ValueError('Answer-test options are required for '+test.name)
                args.append(test.options)     # the author compiler wrote the call ev(<options>,simp), as prt.class.php:622 does
            if test.requires_raw:
                args.append('stackmap_get_ifexists(_INPUT_STRING,'+quote(test.raw_name)+')')
            expression='AT'+test.name+'('+','.join(args)+')'
            steps=['simp:'+('true' if test.simplify else 'false'),*checked(expression,'node '+node.id),
                   'ctm_test:ctm_caught[2]']
        steps.extend([
            'if not listp(ctm_test) or length(ctm_test)<2 then return(["CTM_PRT_ERROR","author","Malformed answer-test result"])',
            'simp:true','ctm_path:endcons(ctm_test,ctm_path)'])
        if not node.quiet and not isinstance(node.predicate,PythonCheck):
            steps.append('if length(ctm_test)>3 and stringp(ctm_test[4]) and slength(ctm_test[4])>0 then ctm_feedback:castext_concat(ctm_feedback,["%strans",ctm_test[4]])')
        branches=[]
        for branch in [node.on_true,node.on_false]:
            score='ctm_delta' if branch.mode=='=' else 'ctm_score'+branch.mode+'ctm_delta'
            # Every branch assigns the PRT's penalty (never combines it): the branch's own penalty, else the question's.
            penalty=tree.penalty if branch.penalty is None else branch.penalty
            actions=['ctm_notes:endcons('+quote(branch.note)+',ctm_notes)','ctm_delta:'+numeric(branch.score),
                'ctm_score:'+score]
            if isinstance(penalty,str):
                actions.extend(checked('ctm_penalty:'+penalty,'node '+node.id+' penalty'))
            else:
                actions.append('ctm_penalty:'+numeric(penalty))
            actions.append('ctm_active:'+('false' if branch.next_node is None else quote(branch.next_node)))
            if branch.feedback:
                actions.append('simp:'+('true' if tree.simplify else 'false'))
                actions.extend(checked('ctm_feedback:castext_concat(ctm_feedback,'+branch.feedback+')','node '+node.id+' feedback'))
            branches.append('('+','.join(actions)+')')
        steps.append('if ctm_test[2] then '+branches[0]+' else '+branches[1])
        if isinstance(node.predicate,PythonCheck) and not node.quiet:
            steps.append('if slength(ctm_test[4])>0 then ctm_feedback:castext_concat(ctm_feedback,["ctm_python_feedback",ctm_test[4]])')
        body.append('if is(ctm_active='+quote(node.id)+') then ('+','.join(steps)+')')
    body.extend(['simp:true',
        "ctm_score:ev('float('round('max('min(ctm_score,1.0),0.0)*1000)/1000),nouns,simp)",
        "ctm_penalty:ev('float('round('max('min(ctm_penalty,1.0),0.0)*1000)/1000),nouns,simp)",
        '[ctm_path,ctm_score,ctm_penalty,ctm_feedback,ctm_notes]'])
    call=function+'('+','.join([*arguments[:-2],'false','false'])+')' if continuations else signature
    return {'function':function,'sig':call,'def':signature+':=block(['+','.join(locals_)+'],'+','.join(body)+')',
        'required':dict.fromkeys(tree.arguments,True),
        **({'continuations':continuations,'callArguments':arguments[:-2]} if continuations else {})}


def compile_ir(question,parsed):
    if parsed.get('schema')!=1:
        raise ValueError('Unknown compiler IR schema')
    parsed=dict(parsed)
    parsed['prts']={model['name']:{**compile_tree(tree_from_model(model,parsed['prts'][model['name']],parsed['answerTests'])),
                                   'feedbackStyle':parsed['prts'][model['name']].get('feedbackStyle',1)}
                    for model in question['prts']}
    parsed.pop('answerTests')
    return parsed
