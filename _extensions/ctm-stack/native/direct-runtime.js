// SPDX-License-Identifier: AGPL-3.0-or-later
// Trusted Maxima programs only. Learner text must pass the STACK admission.
// The platform supplies verified bytes; neither this module nor ECL fetches code.
(function (root) {
  'use strict';
  class RuntimeFault extends Error {
    constructor(message) { super(message); this.kind = 'runtime'; this.code = 'maxima-runtime'; }
  }
  class CASError extends Error {
    constructor(message) { super(message); this.kind = 'cas'; this.code = 'maxima-cas'; }
  }
  function open({scope, execute, bytes, manifest, stackFiles, startup, onOutput = () => {}, locateFile = path => path, gcFreeSpaceDivisor}) {
  // BEGIN GENERATED UNSAFE NAMES (scripts/native-unsafe-symbols.mjs)
  const UNSAFE_CALL = [
    "%_ce_expedite", "%_ce_rem", "%th", "ATValidator", "AntiDifference", "FORBIDDEN_SYMBOLS_SET", "Gosper", "GosperSum", "Lindstedt", "STACK_SETUP",
    "Zeilberger", "_APPEND_ERR", "_APPEND_FEEDBACK", "_APPEND_NOTE", "_CS2dv", "_CS2dvv", "_CS2l", "_CS2v", "_EC", "_RESET_FEEDBACK", "_RESET_NOTES",
    "_UNDO_ERR", "abasep", "absolute_real_time", "activate", "adapth_depth", "af", "alg_type", "alias", "aliases", "aload_mac", "alphabetic", "antid",
    "antidiff", "appendfile", "apply1", "apply2", "applyb1", "applyb2", "apropos", "array", "arrayapply", "arrayinfo", "arraymake", "arraysetapply",
    "assoc_legendre_p", "assoc_legendre_q", "assume_external_byte_order", "atensimp", "atvalue", "augmented_lagrangian_method", "av", "backtrace",
    "bars", "barsplot", "bashindices", "batch", "batchload", "bdvac", "bfpsi", "bfpsi0", "bimetric", "bode_gain", "bode_phase", "boxchar", "boxplot",
    "break", "bug_report", "build_info", "buildq", "canform", "canten", "catch", "cbffac", "cdisplay", "cgeodesic", "changename", "chaosgame",
    "chdir", "chebyshev_t", "chebyshev_u", "check_overlaps", "checkdiv", "christof", "clear_rules", "close", "closefile", "cmetric", "cograd",
    "collapse", "compfile", "compile", "compile_file", "components", "concan", "concat", "conmetderiv", "constvalue", "contortion", "contract_edge",
    "contragrad", "contrib_ode", "controlw", "convert", "coord", "copy_graph", "covdiff", "csetup", "ct_coordsys", "ctaylor", "ctransform", "cunlisp",
    "current_let_rule_package", "data_file_name", "deactivate", "debugmode", "declare", "declare_constvalue", "declare_dimensions",
    "declare_fundamental_dimensions", "declare_fundamental_units", "declare_index_properties", "declare_linear_operator", "declare_qty",
    "declare_translated", "declare_unit_conversion", "declare_units", "declare_weights", "decsym", "default_let_rule_package", "defcon", "define",
    "define_opproperty", "define_variable", "defmatch", "defrule", "defstruct", "deftaylor", "del_cmd", "deleten", "demo", "dependencies", "depends",
    "describe", "diagmatrixp", "dimacs_export", "dimacs_import", "dimension", "dimensionless", "dimensions", "dimensions_as_list", "direct",
    "directory", "dispcon", "dispfun", "display", "disprule", "dispterms", "dotsimp", "draw", "draw2d", "draw3d", "draw_file", "draw_graph",
    "dscalar", "ed", "ef_set_again", "ef_set_data", "ef_unset", "einstein", "elapsed_real_time", "elapsed_run_time", "ellipse", "entermatrix",
    "entertensor", "error", "error_size", "error_syms", "errormsg", "eval", "eval_string", "evolution", "evolution2d", "evundiff", "example",
    "explicit", "explose", "expt", "extdiff", "extract_linear_equations", "f90", "facts", "fast_central_elements", "fast_linsolve", "feature",
    "featurep", "features", "file_name", "file_output_append", "file_search", "file_search1", "file_search_demo", "file_search_lisp",
    "file_search_maxima", "file_search_tests", "file_search_usage", "file_type", "filename_merge", "fillarray", "findde", "flength", "flush",
    "flush1deriv", "flushd", "flushnd", "forget", "fortindent", "fortran", "fortspaces", "fposition", "frame_bracket", "freshline", "functions",
    "fundamental_units", "fundef", "funmake", "gcfac", "gen_laguerre", "gensym", "geomap", "get", "get_output_stream_string", "get_pixel",
    "get_plot_option", "get_tex_environment", "get_tex_environment_default", "gf_make_arrays", "gf_make_logs", "gf_set", "gf_set_again",
    "gf_set_data", "gf_unset", "ggf", "gnuplot_close", "gnuplot_cmd", "gnuplot_file_name", "gnuplot_out_file", "gnuplot_preamble",
    "gnuplot_ps_term_command", "gnuplot_replot", "gnuplot_reset", "gnuplot_restart", "gnuplot_send", "gnuplot_start", "gnuplot_term", "gr2d", "gr3d",
    "gradef", "graph6_decode", "graph6_encode", "graph6_export", "graph6_import", "grind", "grobner_basis", "help", "herald_package", "hermite",
    "histogram", "hodge", "ic_convert", "ichr1", "ichr2", "icurvature", "idiff", "idim", "idummy", "ieqn", "iframes", "igeodesic_coords", "image",
    "imetric", "implicit", "implicit_derivative", "implicit_plot", "inchar", "indexed_tensor", "indices", "infeval", "infix", "infolists",
    "init_atensor", "init_ctensor", "inprod", "intopois", "invariant1", "invariant2", "invert_by_lu", "ishow", "isolate", "jacobi_p", "julia",
    "kdels", "kdelta", "kill", "killcontext", "kostka", "labels", "laguerre", "lbfgs", "lc2kdt", "lc_l", "lc_u", "lcharp", "ldisp", "ldisplay",
    "leftjust", "legendre_p", "legendre_q", "leinstein", "let", "let_rule_packages", "letsimp", "levi_civita", "lgtreillis", "li", "liediff",
    "linear", "linechar", "linel", "linenum", "linsolvewarn", "lisp", "list_nc_monomials", "list_remove", "listarray", "listoftens", "load",
    "load_package", "load_pathname", "loadfile", "loadprint", "logand", "logor", "logxor", "lorentz_gauge", "lpart", "lriemann", "lsquares_estimates",
    "lsquares_estimates_approximate", "lsquares_estimates_exact", "lsquares_mse", "lsquares_residual_mse", "lsquares_residuals", "ltreillis",
    "macroexpand", "macroexpand1", "macroexpansion", "macros", "make_array", "make_level_picture", "make_poly_continent", "make_poly_country",
    "make_polygon", "make_random_state", "make_rgb_picture", "make_string_input_stream", "make_string_output_stream", "makebox", "mandelbrot",
    "manual_demo", "matchdeclare", "matchfix", "maxima_tempdir", "maxima_userdir", "maybe", "mesh", "metricexpandall", "mkdir", "mminusbp134",
    "mnewton", "mode_declare", "mode_identity", "modedeclare", "mono", "monomial_dimensions", "multi_elem", "multi_orbit", "multi_pui", "multinomial",
    "multiplot_mode", "multsym", "myoptions", "nary", "natural_unit", "nc_degree", "negative_picture", "newcontext", "newline", "newton",
    "niceindices", "nofix", "nolabels", "nonmetricity", "nounify", "nptetrad", "ntermst", "numbered_boundaries", "numerval", "ode_check", "odelin",
    "opena", "opena_binary", "openr", "openr_binary", "openw", "openw_binary", "opsubst", "optimize", "orbit", "orbits", "ordergreat", "orderless",
    "orthopoly_recur", "orthopoly_weight", "outchar", "outofpois", "packagefile", "parGosper", "parametric_surface", "parse_string", "partial",
    "partialdiff", "partpol", "pathname_directory", "pathname_name", "pathname_type", "permut", "petrov", "pickapart", "picture_equalp", "picturep",
    "piece", "piechart", "playback", "plot2d", "plot3d", "plotdf", "ploteq", "plsquares", "pochhammer", "polar", "polar_to_xy", "polygon", "postfix",
    "prederror", "prefix", "print", "print_graph", "printf", "printfile", "printprops", "prodrac", "prompt", "propvars", "psfile", "psubst", "put",
    "qput", "qty", "quad_control", "quit", "random", "ratvars", "ratweight", "read", "read_array", "read_binary_array", "read_binary_list",
    "read_binary_matrix", "read_hashed_array", "read_list", "read_matrix", "read_nested_list", "read_xpm", "readbyte", "readchar", "readline",
    "readonly", "rearray", "rectangle", "rediff", "reduce_consts", "reduce_order", "refcheck", "region_boundaries", "region_boundaries_plus",
    "remarray", "rembox", "remcomps", "remcon", "remcoord", "remfunction", "remlet", "remove", "remove_dimensions", "remove_fundamental_dimensions",
    "remove_fundamental_units", "remove_index_properties", "remove_plot_option", "remrule", "remsym", "remvalue", "rename", "request_rational_matrix",
    "reset", "reset_verbosely", "revert", "revert2", "rgb2level", "ricci", "riemann", "rinvariant", "rk", "rmxchar", "room", "run_testsuite",
    "run_viewer", "safer_subst", "save", "savedef", "scatterplot", "scurvature", "sequal_lisp", "set_draw_defaults", "set_plot_option",
    "set_random_state", "set_tex_environment", "set_tex_environment_default", "set_up_dot_simplifications", "setcheck", "setcheckbreak", "sethash",
    "setunits", "setup_autoload", "setup_autoload_macro", "setval", "sf", "showcomps", "showtime", "similaritytransform", "simpfuncall",
    "simpfunmake", "simplify_sum", "simpmetderiv", "simtran", "solve_rec", "solve_rec_rat", "somrac", "sparse6_decode", "sparse6_encode",
    "sparse6_export", "sparse6_import", "splice", "sprint", "sqrtdenest", "sstatus", "stack_chemistry_declare", "stack_include",
    "stack_include_contrib", "stack_linear_algebra_declare", "stack_matrix_col", "stack_randseed", "stack_reset", "stack_reset_vars",
    "stack_unit_si_declare", "staircase", "starplot", "status", "stemplot", "stirling", "stringout", "sublis", "subst_parallel", "substpart",
    "summand_to_rec", "supcontext", "system", "take_channel", "tcl_output", "tcontract", "tellrat", "tellsimp", "tellsimpafter", "tentex", "terminal",
    "testsuite_files", "tex", "texinit", "texput", "texput_decimal", "texput_scientificnotation", "throw", "time", "timedate", "timer",
    "timer_devalue", "timer_info", "timer_reset", "to_lisp", "totaldisrep", "tpartpol", "tr_warnings_get", "trace", "trace_it", "trace_options",
    "transcompile", "translate", "translate_file", "transrun", "treillis", "treinat", "ttyoff", "tube", "tutte_graph", "ueivects", "uforget",
    "ultraspherical", "undiff", "uniteigenvectors", "unitvector", "unorder", "untellrat", "untimer", "untrace", "untrace_it", "uppercasep", "uricci",
    "uriemann", "use_fast_arrays", "user_preamble", "uvect", "values", "vconcat", "vector", "verbify", "weyl", "with_stdout", "write_binary_data",
    "write_data", "writebyte", "writefile", "zlange",
  ];
  const UNSAFE_CALLEE = [
    "addmatrices", "all_listp", "any_listp", "apply", "at", "bf_find_root", "block", "compose_functions", "create_list", "errcatch", "ev",
    "eval_when", "every", "extract_matching_parts", "find_root", "fullmap", "fullmapl", "fullratsubst", "funcall", "genmatrix", "if", "lambda",
    "local", "lratsubst", "lreduce", "lsum", "makelist", "makeset", "map", "maplist", "mat_function", "matrixfun", "matrixmap", "outermap", "poismap",
    "product", "prog1", "quad_qag", "quad_qagi", "quad_qags", "quad_qawc", "quad_qawf", "quad_qawo", "quad_qaws", "ratsubst", "romberg", "rreduce",
    "scanmap", "select", "select_apply", "some", "sort", "sublist", "sublist_indices", "subst", "substinpart", "sum", "table_zip_with", "tr_ev",
    "tree_reduce", "xreduce", "zip_with", "zip_with_matrix",
  ];
  const UNSAFE_BIND = [
    "errorfun", "ibase", "linear_solver", "logconcoeffp", "matrix_element_add", "matrix_element_mult", "matrix_element_transpose",
    "modular_linear_solver", "obase", "sortfun",
  ];
  const UNSAFE_VALUE_OK = [
    "adapth_depth", "eval", "lambda", "ratvars",
  ];
  // END GENERATED UNSAFE NAMES
    let output = '', cursor = 0, eof = 0, poisoned = false, started = false, isolationReady = false;
    // Two Maxima definitions in one text: the baseline of the context facts and of the arrays, and the function that ends the
    // effects of a program that the next program must not see. unorder() ends ordergreat and orderless and returns the symbols
    // they renamed; kill removes what is left of the renaming. remarray removes the hashed arrays that the program created (b[i]:x) and
    // nothing else of the symbol: a function or a value of the library under the same name stays. Other
    // persistent definers (operators, let rules, structures, array declarations) are refused in teacher code, see teacher-code.mjs.
    // ctm_v0 is the baseline of the values that the runtime and STACK's library start with: kill, which ends an ordering, would remove one that
    // an ordering named, so it is bound again from this list (the compiler and ctm_order_guard also refuse to order a symbol that has a property).
    // The names that no program may call or bind (generated from teacher-code.mjs, where the compiler refuses them at build time). The
    // run time refuses them too: a symbol that reaches a call as a value (a variable, an element of a list, a name that the learner typed) is
    // checked by %_C, which STACK's library defines against FORBIDDEN_SYMBOLS_SET only; the set is widened here, and %_C also stops the
    // functions that apply or evaluate (ctm_CALLEE_SET) and the names that reach Lisp. A string is no function name (apply, map and the like
    // refuse one) and %_C accepts a string that names a readable variable (a variable may be called lambda or vector), so a
    // string is checked against STACK's own set (ctm_FORBIDDEN0), the names that reach Lisp, and every other name of the lists unless a program may
    // read it as a plain name (UNSAFE_VALUE_OK). ctm_bindcheck checks the equations that ev and at bind.
    const set = list => '{' + list.map(name => '"' + name + '"').join(',') + '}';
    const SAFETY = [
      'if not setp(ctm_FORBIDDEN0) then ctm_FORBIDDEN0:FORBIDDEN_SYMBOLS_SET',
      'FORBIDDEN_SYMBOLS_SET:union(ctm_FORBIDDEN0,' + set(UNSAFE_CALL) + ')',
      'ctm_CALLEE_SET:' + set(UNSAFE_CALLEE), 'ctm_BIND_SET:' + set(UNSAFE_BIND), 'ctm_VALUE_OK:' + set(UNSAFE_VALUE_OK),
      'ctm_lisp_like(%_s):=block([%_t],%_t:sdowncase(%_s),is(ssearch("lisp",%_t)#false) or is(charat(%_t,1)="?") or is(ssearch("eval_string",%_t)=1) or is(ssearch("parse_string",%_t)=1) or is(ssearch("ev_string",%_t)=1) or is(ssearch("to_lisp",%_t)=1) or is(ssearch("ctm_",%_t)=1) or is(ssearch("%_",%_t)=1))',
      '%_C(%_id):=block([simp:true,%_s],%_s:sconcat(%_id),if (if stringp(%_id) then elementp(%_s,ctm_FORBIDDEN0) or ((elementp(%_s,FORBIDDEN_SYMBOLS_SET) or elementp(%_s,ctm_CALLEE_SET)) and not elementp(%_s,ctm_VALUE_OK)) else elementp(%_s,FORBIDDEN_SYMBOLS_SET) or elementp(%_s,ctm_CALLEE_SET)) or ((symbolp(%_id) or stringp(%_id)) and ctm_lisp_like(%_s)) then error(sconcat("Attempt to call forbidden function detected: ",%_id)))',
      'ctm_bindcheck(%_v):=block([simp:true],if listp(%_v) then (for %_e in %_v do ctm_bindcheck(%_e)) else if not atom(%_v) and string(op(%_v))="=" then (%_C(rhs(%_v)),if symbolp(lhs(%_v)) and (elementp(string(lhs(%_v)),FORBIDDEN_SYMBOLS_SET) or elementp(string(lhs(%_v)),ctm_BIND_SET)) then error(sconcat("Attempt to bind a forbidden name: ",lhs(%_v)))),%_v)'];
    const ISOLATION = [...SAFETY, 'ctm_facts0:facts()', 'ctm_arrays0:append(arrays,[])',
      'ctm_v0:map(lambda([ctm_s],[string(ctm_s),ev(ctm_s)]),values)',
      'ctm_isolation_end():=block([ctm_o,ctm_d,ctm_r,ctm_cur],'
      + 'ctm_o:errcatch(unorder()),'
      + 'if listp(ctm_o) and length(ctm_o)=1 and listp(ctm_o[1]) and length(ctm_o[1])>0 then errcatch(apply(kill,ctm_o[1])),'
      // kill removes the bindings that the runtime starts with when an ordering named them (ordergreat(i,j,k), orderless(e,pi)):
      // the baseline is bound again (e, i, pi, Pi and PI are the constants), so later programs of the worker read them as before.
      + 'e:%e,i:%i,pi:%pi,Pi:%pi,PI:%pi,'
      + 'errcatch(block([ctm_p],ctm_cur:map(lambda([ctm_s],string(ctm_s)),values),for ctm_p in ctm_v0 do if not member(ctm_p[1],ctm_cur) then parse_string(ctm_p[1])::ctm_p[2])),'
      + 'ctm_d:errcatch(setdifference(setify(facts()),setify(ctm_facts0))),'
      + 'if listp(ctm_d) and length(ctm_d)=1 and not emptyp(ctm_d[1]) then errcatch(forget(listify(ctm_d[1]))),'
      + 'ctm_r:errcatch(setdifference(setify(arrays),setify(ctm_arrays0))),'
      + 'if listp(ctm_r) and length(ctm_r)=1 and not emptyp(ctm_r[1]) then errcatch(apply(remarray,listify(ctm_r[1]))),'
      + 'true)'];
    // The state that the library's own functions change and that outlives a Maxima program (facts and orderings are undone by
    // ctm_isolation_end above): the TeX and declaration properties of symbols, the values that library functions assign (j, %j, stackfltsep),
    // the features list. The first program finds what each such function changes by running it once (ISOLATION_PREWARM) and comparing the
    // symbols of the Maxima package before and after; the baseline of those properties and values is restored after every program, from outside
    // the program. What a program changes in any other symbol (the caches of the simplifier, the definitions that a package adds when it
    // loads) is not touched. The properties and values are compared in bulk with C-level calls, so a program that changes nothing costs
    // a few milliseconds.
    const ISOLATION_LISP = String.raw`(progn
(defvar maxima::*ctm-none* (list 'none))
(defvar maxima::*ctm-s0* nil)
(defvar maxima::*ctm-info* nil)
(defvar maxima::*ctm-ws* (vector)) (defvar maxima::*ctm-wi* (vector)) (defvar maxima::*ctm-wb* (vector))
(defvar maxima::*ctm-wn* (vector)) (defvar maxima::*ctm-wt* (vector))
(defvar maxima::*ctm-vs* (vector)) (defvar maxima::*ctm-vb* (vector)) (defvar maxima::*ctm-vv* (vector))
(defun maxima::ctm-own-name-p (s)
  (let ((n (symbol-name s)))
    (or (and (> (length n) 0) (char= (char n 0) (code-char 42)))
        (and (>= (length n) 5) (string-equal n "$ctm_" :end1 5))
        (string= n "+LABS"))))
(defun maxima::ctm-begin ()
  (let ((h (make-hash-table :test 'eq :size 20000)))
    (do-symbols (s :maxima)
      (when (eq (symbol-package s) (find-package :maxima))
        (setf (gethash s h) (cons (copy-list (symbol-plist s)) (if (boundp s) (list (symbol-value s)) nil)))))
    (setq maxima::*ctm-s0* h)
    (setq maxima::*ctm-info* nil)
    (dolist (s '(maxima::$features maxima::$aliases maxima::$gradefs maxima::$dependencies maxima::$rules maxima::$props maxima::$weightlevels maxima::$values))
      (when (and (boundp s) (consp (symbol-value s))) (push (cons s (copy-list (symbol-value s))) maxima::*ctm-info*)))
    t))
(defvar maxima::*ctm-pairs* nil) (defvar maxima::*ctm-vals* nil)
(defun maxima::ctm-collect ()
  (let ((none maxima::*ctm-none*))
    (do-symbols (s :maxima)
      (when (eq (symbol-package s) (find-package :maxima))
        (let* ((e (gethash s maxima::*ctm-s0*)) (old (car e)) (cur (symbol-plist s)))
          (unless (equal cur old)
            (let ((keys nil))
              (loop for (k nil) on cur by (function cddr) do (pushnew k keys))
              (loop for (k nil) on old by (function cddr) do (pushnew k keys))
              (dolist (k keys)
                (unless (or (eq k (quote maxima::+labs)) (eq (getf old k none) (getf cur k none)))
                  (pushnew (list s k (getf old k none)) maxima::*ctm-pairs* :test (function equal))))))
          (unless (maxima::ctm-own-name-p s)
            (when (or (eq s (quote maxima::$batch))
                      (not (eq (and (boundp s) t) (and (cdr e) t)))
                      (and (boundp s) (cdr e) (not (eql (symbol-value s) (cadr e)))))
              (pushnew (cons s (cdr e)) maxima::*ctm-vals* :key (function car)))))))
    t))
(defun maxima::ctm-seal ()
  (let ((pairs maxima::*ctm-pairs*) (vals maxima::*ctm-vals*) (none maxima::*ctm-none*))
    (setq maxima::*ctm-ws* (map (quote simple-vector) (function first) pairs)
          maxima::*ctm-wi* (map (quote simple-vector) (function second) pairs)
          maxima::*ctm-wb* (map (quote simple-vector) (function third) pairs)
          maxima::*ctm-wn* (make-array (length pairs) :initial-element none)
          maxima::*ctm-wt* (make-array (length pairs))
          maxima::*ctm-vs* (map (quote simple-vector) (function car) vals)
          maxima::*ctm-vb* (map (quote simple-vector) (lambda (v) (and (cdr v) t)) vals)
          maxima::*ctm-vv* (map (quote simple-vector) (lambda (v) (cadr v)) vals))
    (maxima::ctm-restore t)
    (length pairs)))
(defun maxima::ctm-same ()
  (and (progn (map-into maxima::*ctm-wt* (function get) maxima::*ctm-ws* maxima::*ctm-wi* maxima::*ctm-wn*)
              (every (function eq) maxima::*ctm-wt* maxima::*ctm-wb*))
       (dotimes (i (length maxima::*ctm-vs*) t)
         (let ((s (svref maxima::*ctm-vs* i)))
           (unless (if (boundp s)
                       (and (svref maxima::*ctm-vb* i) (eql (symbol-value s) (svref maxima::*ctm-vv* i)))
                       (not (svref maxima::*ctm-vb* i)))
             (return nil))))
       (every (lambda (i) (and (boundp (car i)) (equal (symbol-value (car i)) (cdr i)))) maxima::*ctm-info*)))
(defun maxima::ctm-restore (&optional force)
  (when (or force (not (maxima::ctm-same)))
    (dotimes (i (length maxima::*ctm-ws*))
      (let ((s (svref maxima::*ctm-ws* i)) (k (svref maxima::*ctm-wi* i)) (b (svref maxima::*ctm-wb* i)))
        (if (eq b maxima::*ctm-none*) (remprop s k) (setf (get s k) b))))
    (dotimes (i (length maxima::*ctm-vs*))
      (let ((s (svref maxima::*ctm-vs* i)))
        (if (svref maxima::*ctm-vb* i) (setf (symbol-value s) (svref maxima::*ctm-vv* i)) (makunbound s))))
    (dolist (i maxima::*ctm-info*)
      (if (and (boundp (car i)) (consp (symbol-value (car i))))
          (setf (cdr (symbol-value (car i))) (copy-list (cddr i)))
          (setf (symbol-value (car i)) (copy-list (cdr i))))
      nil))
  t)
t)`;
    // The library functions that change that state, run once with every value that a question option can give them. The library
    // runs the unit and linear algebra declarations when a program first needs them.
    const ISOLATION_PREWARM = ['stack_unit_si_declare(true)', 'stack_linear_algebra_declare(true)', 'stack_reset_vars(true)', 'stack_disp_fractions("i")', 'stack_disp_fractions("d")',
      ...['"i"', '"j"', '"symi"', '"symj"'].map(v => 'make_complexJ(' + v + ')'),
      ...['"dot"', '"cross"', '"onum"', '"none"', '"space"'].map(v => 'make_multsgn(' + v + ')'),
      ...['"lang"', '"symbol"'].map(v => 'make_logic(' + v + ')'),
      ...['"cos-1"', '"acos"', '"arccos"', '"arsinh"'].map(v => 'make_arccos(' + v + ')'),
      'texput_decimal(",")', 'texput_scientificnotation("E")'];
    if (gcFreeSpaceDivisor !== undefined) {
      if (!Number.isInteger(gcFreeSpaceDivisor) || gcFreeSpaceDivisor < 1 || gcFreeSpaceDivisor > 10000) throw new TypeError('Invalid GC diagnostic divisor');
      startup += '\n:lisp (defun maxima::$ctm_gc_stats () (cons (quote (maxima::mlist)) (multiple-value-list (si::gc-stats t))))\n';
    }
    const input = Array.from(startup, c => c.codePointAt(0));
    const consume = text => {
      output += text;
      onOutput(text);
      if (output.length > 2 * 1024 * 1024) throw new RuntimeFault('Maxima output exceeded its bound');
    };
    const session = {manifest, get poisoned() { return poisoned; }};
    return new Promise((resolve, reject) => {
      function fail(error) { poisoned = true; reject(error instanceof Error ? error : new RuntimeFault(String(error))); }
      try {
        execute('maxima_thread.js');
        const upstreamStart = scope.onmessage, Module = scope.Module, preInit = Module.preInit;
        Module.noExitRuntime = true;
        Module.locateFile = locateFile;
        // Passing the exact verified main module avoids platform-specific fetch.
        Module.wasmBinary = bytes.get('maxima.wasm');
        Module.print = consume; Module.printErr = consume;
        Module.onAbort = reason => { poisoned = true; fail(new RuntimeFault(String(reason))); };
        Module.preInit = function () {
          scope.FS.createLazyFile = function (parent, name, url, canRead, canWrite) {
            const path = String(url).replace(/^.*?:\/\/[^/]+\//, '').replace(/^\//, '');
            if (!bytes.has(path)) return; // Unserved share entries and omitted plotting.
            // Emscripten may mount these before typed heap views exist.
            scope.FS.createDataFile(parent, name, null, canRead, canWrite);
            const file = scope.FS.lookupPath(parent.replace(/\/$/, '') + '/' + name).node;
            file.contents = bytes.get(path); file.usedBytes = file.contents.length;
            return file;
          };
          preInit();
        };
        Module.preRun.push(function () {
          const {FS, MEMFS} = scope;
          if (gcFreeSpaceDivisor !== undefined) scope.ENV.GC_FREE_SPACE_DIVISOR = String(gcFreeSpaceDivisor);
          const missing = new FS.ErrnoError(44);
          MEMFS.ops_table.dir.node.lookup = () => { throw missing; };
          const ioctl = FS.ioctl;
          FS.ioctl = function (stream, operation, argument) {
            if (operation === 21531 && FS.isFile(stream.node.mode)) {
              scope.HEAP32[argument >> 2] = Math.max(0, stream.node.node_ops.getattr(stream.node).size - stream.position);
              return 0;
            }
            return ioctl.call(this, stream, operation, argument);
          };
          for (const path of ['/ctm/tmp', '/ctm/plots', '/ctm/obj', '/ctm/moodle-qtype_stack-master/tmp']) FS.mkdirTree(path);
          for (const file of stackFiles) {
            const path = '/ctm/moodle-qtype_stack-master/' + file.path;
            FS.mkdirTree(path.slice(0, path.lastIndexOf('/'))); FS.writeFile(path, file.bytes);
          }
        });
        Module.postRun.push(() => {
          const marker = /CTMSTACK-READY\|([^|]+)\|([^\r\n]+)/.exec(output);
          if (scope.ABORT || !marker || marker[1] !== String(manifest.stackLibraryVersion)) {
            fail(new RuntimeFault('Maxima did not reach the pinned STACK version: ' + output.slice(-4000))); return;
          }
          session.maximaVersion = marker[2]; output = ''; started = true; resolve(session);
        });
        scope.importScripts = (...urls) => {
          for (const url of urls) {
            const name = String(url).split('/').pop();
            if (name === 'maxima.js') {
              scope.readChar = () => cursor < input.length ? input[cursor++] : (++eof <= 4 ? -1 : (() => { throw new RuntimeFault('Repeated EOF'); })());
              scope.checkForInterrupt = () => scope.ctmInterrupt ? scope.ctmInterrupt() : 0;
              scope.writeChar = c => consume(String.fromCodePoint(c));
              scope.writeBaseString = (p, n) => {
                let value = ''; for (let i = 0; i < n; i++) value += String.fromCharCode(scope.HEAPU8[p + i]); consume(value);
              };
              scope.convertString = (p, n) => {
                let value = ''; for (let i = 0; i < n; i++) value += String.fromCodePoint(scope.HEAP32[(p >> 2) + i]); return value;
              };
              scope.writeString = (p, n) => consume(scope.convertString(p, n));
              scope.displayOutput = (...args) => consume(args.join(' '));
            }
            execute(name);
          }
        };
        scope.postMessage = () => {};
        upstreamStart({data: [new ArrayBuffer(8), new ArrayBuffer(4), new ArrayBuffer(4)]});
      } catch (error) { fail(error); }
      function lisp(text) {
        // ECL's base-string API is eight-bit. Reconstruct Unicode within Lisp.
        const literal = value => '"' + value.replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"';
        if (/[^\x00-\x7f]/u.test(text)) {
          const pieces = text.split(/([^\x00-\x7f])/u).filter(Boolean).map(part =>
            /[^\x00-\x7f]/u.test(part) ? '(string (code-char ' + part.codePointAt(0) + '))' : literal(part));
          text = "(eval (read-from-string (concatenate 'string " + pieces.join(' ') + ')))';
        }
        const saved = scope.stackSave();
        try {
          const pointer = scope.stringToUTF8OnStack(text);
          const string = scope.resolveGlobalSymbol('ecl_make_constant_base_string').sym(pointer, -1);
          const form = scope.resolveGlobalSymbol('si_string_to_object').sym(1, string, 0);
          const optional = scope.stackAlloc(4);
          scope.HEAPU32[optional >> 2] = 1; // ECL NIL; C varargs use a pointer.
          return scope.resolveGlobalSymbol('si_safe_eval').sym(3, form, 1, optional);
        } finally { scope.stackRestore(saved); }
      }
      session.evaluate = expression => {
        if (!started || poisoned) throw new RuntimeFault('Maxima session is unavailable');
        if (typeof expression !== 'string' || !expression.trim() || expression.length > 300000 || expression.includes('\0')) {
          throw new TypeError('Invalid trusted Maxima program');
        }
        output = '';
        // The question program may order symbols or add facts to the Maxima context (ordergreat, orderless, assume,
        // declare); both outlive the program. ctm_isolation_end ends them after every program, whatever the program did.
        // The facts that the library itself holds at start are the baseline and stay.
        if (!isolationReady) {
          const maxima = text => lisp('(maxima::$eval_string "' + text.replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '")');
          for (const text of ISOLATION) maxima(text);
          lisp(ISOLATION_LISP); lisp('(maxima::ctm-begin)');
          // Forward and in reverse: the state after the last option of a function is compared with the baseline, and the baseline may be that option.
          for (const order of [ISOLATION_PREWARM, [...ISOLATION_PREWARM].reverse()]) {
            for (const text of order) maxima('errcatch(' + text + ')');
            lisp('(maxima::ctm-collect)'); lisp('(maxima::ctm-seal)');
          }
          output = ''; isolationReady = true;
        }
        const command = 'block([%ERR:["stack_map"],%NOTES:["stack_map"],%FEEDBACK:["stack_map"],%stmt:"ctm-native",_ctm_result],'
          + '_ctm_result:ctm_classified_errcatch(' + expression + '),'
          + 'ctm_isolation_end(),'
          + 'if length(%ERR)>1 then _ctm_result:["learner"],'
          + 'ctm_emit(sconcat("CTMSTACK-RESULT|",stackjson_stringify(_ctm_result))))';
        try {
          lisp('(maxima::$eval_string "' + command.replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '")');
          const records = output.split(/\r?\n/).filter(line => line.startsWith('CTMSTACK-RESULT|'));
          if (records.length !== 1) throw new RuntimeFault('Maxima returned an incomplete result');
          const value = JSON.parse(records[0].slice('CTMSTACK-RESULT|'.length));
          if (!Array.isArray(value) || !['ok', 'learner', 'internal'].includes(value[0])) throw new RuntimeFault('Invalid Maxima result');
          if (value[0] === 'learner') throw new CASError('Maxima could not evaluate the question program');
          if (value[0] !== 'ok' || value.length !== 2) throw new RuntimeFault('Internal Maxima condition');
          return value[1];
        } catch (error) {
          if (!(error instanceof CASError)) poisoned = true;
          throw error;
        } finally {
          // What the program's library calls changed (see ISOLATION_LISP) is put back, outside the program and whatever its result.
          if (!poisoned) {
            try { lisp('(maxima::ctm-restore)'); } catch (error) { poisoned = true; throw new RuntimeFault('Maxima state could not be restored: ' + error); }
          }
        }
      };
    });
  }
  root.CTMMaximaDirect = {open, RuntimeFault, CASError};
})(globalThis);
