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
    let output = '', cursor = 0, eof = 0, poisoned = false, retired = false, started = false, isolationReady = false, watching = false, evaluating = false;
    const opened = [];
    // The channel of the results. A program's result never travels on the output of Maxima, which a program (the learner's text included) can
    // print to: the host writes it to a file that only Lisp code of this module opens, and reads the file after the program. The name of the file is
    // drawn when the session opens and is held by a Lisp variable (*ctm-result-path*, no Maxima name reaches it) and by this variable. What a program prints
    // is output and is dropped while it runs.
    const resultPath = '/ctm/tmp/' + Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16)), x => x.toString(16).padStart(2, '0')).join('');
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
    // the features list. When the session opens (prepareIsolation), before any program, the layer finds what each such function changes by running it once (ISOLATION_PREWARM) and comparing the
    // symbols of the Maxima package before and after; the baseline of those properties and values is restored after every program, from outside
    // the program. What a program changes in any other symbol (the caches of the simplifier, the definitions that a package adds when it
    // loads) is not touched. The properties and values are compared in bulk with C-level calls, so a program that changes nothing costs
    // a few milliseconds.
    const LAZY_LIBRARY = ['integration', 'limits', 'matrix-algebra', 'number-theory', 'poisson-series', 'quadpack', 'slatec', 'solve'];
    const LAZY_CALLS = ['trigsimp(sin(x)^2+cos(x)^2)', 'collectterms(a*x+b*x,x)'];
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
    // The general layer, which does not depend on what a program is known to call. After the library, the prewarm and the restore above, the
    // state of every symbol of the Maxima package is taken as the baseline: its property list (a copy of the list), whether it has a value, the
    // value (a deep copy of a list value, so that an element changed in place is seen), and the set of the symbols themselves. After every
    // program (ctm-g-end), outside the program: (1) a baseline symbol whose property list or value differs from its baseline (compared with equal, not
    // eql) is put back, a list value in place, so that a library list that a program changed through a variable (zt:stack_unit_si_unit_tex; zt[1]:...) or a
    // symbol that a program gave a property (declare(zf,oddfun), whose features are properties of the symbol and not facts of the context) has its
    // baseline again; (2) a symbol that the program interned (a name of its text: the program is parsed in the Maxima package) has its property
    // list, value and function removed and is uninterned, so that nothing a program attached to a new name is there for the next one. The comparison uses
    // C-level mapping and comparison functions over vectors, so a program that changes nothing costs a few milliseconds; the symbols that a program
    // interned are found by their names (the names of its text), and by a scan of the package only when the number of symbols in it is still not the
    // baseline's. The library files that load on first use (the compiled modules of integration, limits, solve and the like, and the
    // trigonometric simplifier) are loaded before the baseline is taken, so that what they define is the baseline; a library file that opens during a program
    // after that is seen by the file system (see session.evaluate) and the worker is retired instead of trusting the baseline. What the general layer does not see:
    // Containers are handled too: a hash table, an array or a gensym (the hashed arrays of Maxima, such as function_inverse, function_domain, function_zeros,
    // one_to_one_reduce and all_transp, keep their elements in one) that a baseline symbol holds as value, as a property or in its mprops, or that sits in a list
    // spine of those, is snapshotted at the baseline and put back by replacing its elements (ctm-g-find, ctm-g-snap, ctm-g-crestore); *gensym-counter* is put back
    // as well. What the general layer does not see: Lisp specials named *...* and the tables and caches that the Lisp functions of the library keep, containers
    // that are not reachable from a baseline symbol at the places above, elements past the copy budget (100000 cells for each container), and structures.
    const ISOLATION_GENERAL = String.raw`(progn
(defvar maxima::*ctm-g-set* nil) (defvar maxima::*ctm-g-n* 0)
(defvar maxima::*ctm-g-sym* (vector)) (defvar maxima::*ctm-g-pl* (vector)) (defvar maxima::*ctm-g-t1* (vector)) (defvar maxima::*ctm-g-t4* (vector))
(defvar maxima::*ctm-g-ns* (vector)) (defvar maxima::*ctm-g-bd* (vector)) (defvar maxima::*ctm-g-t2* (vector)) (defvar maxima::*ctm-g-t5* (vector))
(defvar maxima::*ctm-g-vs* (vector)) (defvar maxima::*ctm-g-vv* (vector)) (defvar maxima::*ctm-g-vc* (vector)) (defvar maxima::*ctm-g-t3* (vector))
(defvar maxima::*ctm-g-vi* nil)
(defvar maxima::*ctm-g-stats* (vector 0 0 0 0)) (defvar maxima::*ctm-g-seen* nil)
(defun maxima::ctm-g-note (s)
  (when (< (length maxima::*ctm-g-seen*) 12) (push (symbol-name s) maxima::*ctm-g-seen*)))
(defvar maxima::*ctm-g-budget* 0)
(defun maxima::ctm-g-bcopy (x depth)
  ;; a copy of a list structure that stops (by a throw) when it is deeper or larger than a bound, which a circular structure always is
  (cond ((atom x) x)
        ((or (> depth 100) (< (decf maxima::*ctm-g-budget*) 0)) (throw (quote maxima::ctm-g-big) nil))
        (t (let* ((head (cons (maxima::ctm-g-bcopy (car x) (1+ depth)) nil)) (tail head) (rest (cdr x)))
             (loop while (consp rest)
                   do (when (< (decf maxima::*ctm-g-budget*) 0) (throw (quote maxima::ctm-g-big) nil))
                      (let ((cell (cons (maxima::ctm-g-bcopy (car rest) (1+ depth)) nil))) (setf (cdr tail) cell tail cell))
                      (setq rest (cdr rest)))
             (setf (cdr tail) rest)
             head))))
(defun maxima::ctm-g-copy (v &optional (budget 20000))
  (if (consp v)
      (let ((maxima::*ctm-g-budget* budget)) (let ((c (catch (quote maxima::ctm-g-big) (maxima::ctm-g-bcopy v 0)))) (or c v)))
      v))
(defun maxima::ctm-g-copy-mprops (v)
  ;; the property store of a symbol is (nil key value key value ...); put and declare change the list of user properties ($props) in place, while the
  ;; other values (the definition of a function is a large one) are replaced and are compared as they are
  (if (and (consp v) (null (cdr (last v))))
      (let* ((c (copy-list v)) (cell (member (quote maxima::$props) (cdr c) :test (function eq))))
        (when (consp (cdr cell)) (setf (cadr cell) (maxima::ctm-g-copy (cadr cell) 2000)))
        c)
      v))
(defun maxima::ctm-g-copy-plist (plist)
  ;; the list, and a copy of the property store of Maxima (mprops), a list that put and declare change in place
  (let ((r nil))
    (loop for (k v) on plist by (function cddr) do (push k r) (push (if (eq k (quote maxima::mprops)) (maxima::ctm-g-copy-mprops v) v) r))
    (nreverse r)))
(defvar maxima::*ctm-g-cs* (vector)) (defvar maxima::*ctm-g-cc* (vector)) (defvar maxima::*ctm-g-seenc* nil) (defvar maxima::*ctm-g-found* nil)
(defvar maxima::*ctm-g-gc* 0) (defvar maxima::*ctm-g-ncont* 0)
(defun maxima::ctm-g-container-p (x)
  ;; the objects that hold state and that a program changes in place: a Lisp array that is not a string (a hashed or declared array of Maxima, make_array), a hash table,
  ;; and an uninterned symbol (Maxima keeps a hashed array in the property list of one: function_inverse[asin] is in the array property of the symbol that the property
  ;; hashar of function_inverse names)
  (or (hash-table-p x) (and (arrayp x) (not (stringp x))) (and (symbolp x) x (not (symbol-package x)))))
(defun maxima::ctm-g-find (x depth)
  ;; the containers that a value reaches, at the places a program reads: the value itself, the elements of a list, the contents of a container found
  (cond ((maxima::ctm-g-container-p x)
         (unless (or (gethash x maxima::*ctm-g-seenc*) (> depth 60))
           (setf (gethash x maxima::*ctm-g-seenc*) t)
           (push x maxima::*ctm-g-found*)
           (cond ((hash-table-p x) (maphash (lambda (k v) (maxima::ctm-g-find k (+ depth 10)) (maxima::ctm-g-find v (+ depth 10))) x))
                 ((arrayp x) (when (eq (array-element-type x) t) (dotimes (i (array-total-size x)) (maxima::ctm-g-find (row-major-aref x i) (+ depth 10)))))
                 (t (loop for (k v) on (symbol-plist x) by (function cddr) do (maxima::ctm-g-find v (+ depth 10)))
                    (when (boundp x) (maxima::ctm-g-find (symbol-value x) (+ depth 10)))))))
        ((and (consp x) (< depth 4))
         (let ((rest x) (n 0))
           (loop while (and (consp rest) (< (incf n) 60))
                 do (maxima::ctm-g-find (car rest) (+ depth 2)) (setq rest (cdr rest)))
           (unless (consp rest) (maxima::ctm-g-find rest (+ depth 2)))))))
(defun maxima::ctm-g-pcopy (plist)
  (let ((r nil)) (loop for (k v) on plist by (function cddr) do (push k r) (push (maxima::ctm-g-copy v 100000) r)) (nreverse r)))
(defun maxima::ctm-g-flat (c) (if (simple-vector-p c) c (make-array (array-total-size c) :element-type (array-element-type c) :displaced-to c)))
(defun maxima::ctm-g-snap (c)
  ;; what a container holds, copied: the elements of an array, the keys and values of a hash table, the property list and value of an uninterned symbol
  (cond ((hash-table-p c)
         (let ((h (make-hash-table :test (hash-table-test c) :size (max 8 (hash-table-count c)))))
           (maphash (lambda (k v) (setf (gethash k h) (maxima::ctm-g-copy v 100000))) c) h))
        ((arrayp c)
         (let* ((flat (maxima::ctm-g-flat c)) (copy (make-array (length flat) :element-type (array-element-type c))))
           (dotimes (i (length flat)) (setf (aref copy i) (maxima::ctm-g-copy (aref flat i) 100000)))
           (cons (array-dimensions c) copy)))
        (t (vector (maxima::ctm-g-pcopy (symbol-plist c)) (and (boundp c) t) (and (boundp c) (maxima::ctm-g-copy (symbol-value c) 100000))))))
(defun maxima::ctm-g-csame (c s)
  (cond ((hash-table-p c)
         (and (= (hash-table-count c) (hash-table-count s))
              (block done (maphash (lambda (k v) (multiple-value-bind (sv p) (gethash k s) (unless (and p (equal v sv)) (return-from done nil)))) c) t)))
        ((arrayp c)
         (and (equal (array-dimensions c) (car s)) (every (function equal) (maxima::ctm-g-flat c) (cdr s))))
        (t (and (equal (symbol-plist c) (svref s 0))
                (eq (and (boundp c) t) (svref s 1))
                (or (not (svref s 1)) (equal (symbol-value c) (svref s 2)))))))
(defun maxima::ctm-g-cfix (c s)
  (cond ((hash-table-p c)
         (let ((pairs nil))
           (maphash (lambda (k sv) (push (cons k (maxima::ctm-g-copy sv 100000)) pairs)) s)
           (clrhash c)
           (dolist (p pairs) (setf (gethash (car p) c) (cdr p)))))
        ((arrayp c)
         (let ((flat (maxima::ctm-g-flat c)) (copy (cdr s)))
           (dotimes (i (min (length flat) (length copy)))
             (unless (equal (aref flat i) (aref copy i)) (setf (aref flat i) (maxima::ctm-g-copy (aref copy i) 100000))))))
        (t (setf (symbol-plist c) (maxima::ctm-g-pcopy (svref s 0)))
           (if (svref s 1) (setf (symbol-value c) (maxima::ctm-g-copy (svref s 2) 100000)) (when (boundp c) (makunbound c))))))
(defun maxima::ctm-g-track (syms)
  ;; the containers that the baseline symbols hold (as a value, a property, a value of the property store or an element of a list), with a copy of their contents
  (let ((maxima::*ctm-g-seenc* (make-hash-table :test (quote eq))) (maxima::*ctm-g-found* nil))
    (loop for s across syms
          do (when (boundp s) (maxima::ctm-g-find (symbol-value s) 0))
             (loop for (k v) on (symbol-plist s) by (function cddr)
                   do (if (and (eq k (quote maxima::mprops)) (consp v))
                          (loop for c = (cdr v) then (cddr c) while (consp c) do (maxima::ctm-g-find (cadr c) 4))
                          (maxima::ctm-g-find v 4))))
    (let ((found (coerce (nreverse maxima::*ctm-g-found*) (quote simple-vector))))
      (setq maxima::*ctm-g-cs* found maxima::*ctm-g-cc* (map (quote simple-vector) (function maxima::ctm-g-snap) found)))
    (length maxima::*ctm-g-cs*)))
(defun maxima::ctm-g-crestore ()
  (let ((cs maxima::*ctm-g-cs*) (cc maxima::*ctm-g-cc*))
    (dotimes (i (length cs))
      (unless (maxima::ctm-g-csame (svref cs i) (svref cc i))
        (maxima::ctm-g-note (let ((c (svref cs i))) (if (symbolp c) c (quote maxima::container))))
        (maxima::ctm-g-cfix (svref cs i) (svref cc i))))))
(defun maxima::ctm-g-own (s)
  (let ((n (symbol-name s)))
    (or (and (> (length n) 0) (char= (char n 0) (code-char 42)))
        (and (>= (length n) 5) (string-equal n "$ctm_" :end1 5))
        (string= n "+LABS"))))
(defun maxima::ctm-g-count ()
  (multiple-value-bind (i e) (si:package-hash-tables (find-package :maxima))
    (+ (hash-table-count i) (hash-table-count e))))
(defun maxima::ctm-g-begin ()
  (let* ((pk (find-package :maxima)) (set (make-hash-table :test (quote eq) :size 40000)) (all nil))
    (do-symbols (s :maxima) (when (eq (symbol-package s) pk) (setf (gethash s set) t) (push s all)))
    (setq all (coerce all (quote simple-vector)))
    (let* ((ns (remove-if (function maxima::ctm-g-own) all)) (n (length all)) (m (length ns)) (vlist nil) (bd (make-array m)))
      (dotimes (i m)
        (let ((s (svref ns i)))
          (cond ((boundp s) (setf (svref bd i) t) (let ((v (symbol-value s))) (push (list s v (maxima::ctm-g-copy v)) vlist)))
                (t (setf (svref bd i) nil)))))
      (setq vlist (coerce (nreverse vlist) (quote simple-vector)))
      (setq maxima::*ctm-g-set* set
            maxima::*ctm-g-sym* all
            maxima::*ctm-g-pl* (map (quote simple-vector) (lambda (s) (maxima::ctm-g-copy-plist (symbol-plist s))) all)
            maxima::*ctm-g-t1* (make-array n) maxima::*ctm-g-t4* (make-array n)
            maxima::*ctm-g-ns* ns maxima::*ctm-g-t2* (make-array m) maxima::*ctm-g-t5* (make-array m)
            maxima::*ctm-g-bd* bd
            maxima::*ctm-g-vs* (map (quote simple-vector) (function first) vlist)
            maxima::*ctm-g-vv* (map (quote simple-vector) (function second) vlist)
            maxima::*ctm-g-vc* (map (quote simple-vector) (function third) vlist)
            maxima::*ctm-g-t3* (make-array (length vlist)))
      (let ((vi (make-hash-table :test (quote eq) :size (max 100 (length vlist)))))
        (dotimes (i (length vlist)) (setf (gethash (svref maxima::*ctm-g-vs* i) vi) i))
        (setq maxima::*ctm-g-vi* vi)))
    (setq maxima::*ctm-g-n* (maxima::ctm-g-count))
    (setq maxima::*ctm-g-ncont* (maxima::ctm-g-track maxima::*ctm-g-ns*))
    (setq maxima::*ctm-g-gc* *gensym-counter*)
    t))
(defun maxima::ctm-g-same ()
  (and (progn (map-into maxima::*ctm-g-t1* (function symbol-plist) maxima::*ctm-g-sym*)
              (every (function equal) maxima::*ctm-g-t1* maxima::*ctm-g-pl*))
       (progn (map-into maxima::*ctm-g-t2* (function boundp) maxima::*ctm-g-ns*)
              (every (function eq) maxima::*ctm-g-t2* maxima::*ctm-g-bd*))
       (progn (map-into maxima::*ctm-g-t3* (function symbol-value) maxima::*ctm-g-vs*)
              (and (every (function eq) maxima::*ctm-g-t3* maxima::*ctm-g-vv*)
                   (every (function equal) maxima::*ctm-g-t3* maxima::*ctm-g-vc*)))))
(defun maxima::ctm-g-strip (plist)
  (let ((r nil))
    (loop for (k v) on plist by (function cddr) do (unless (eq k (quote maxima::+labs)) (push k r) (push v r)))
    (nreverse r)))
(defun maxima::ctm-g-restore ()
  (let ((syms maxima::*ctm-g-sym*) (pl maxima::*ctm-g-pl*) (t1 maxima::*ctm-g-t1*) (t4 maxima::*ctm-g-t4*) (k 0))
    (map-into t1 (function symbol-plist) syms)
    (map-into t4 (function equal) t1 pl)
    (loop (let ((i (position nil t4 :start k)))
            (unless i (return))
            ;; the bookkeeping property +labs, which Maxima puts on the symbols that a program evaluated, is no change of the symbol
            (if (equal (maxima::ctm-g-strip (svref t1 i)) (maxima::ctm-g-strip (svref pl i)))
                (setf (svref pl i) (maxima::ctm-g-copy-plist (svref t1 i)))
                (progn (maxima::ctm-g-note (svref syms i))
                       (setf (symbol-plist (svref syms i)) (maxima::ctm-g-copy-plist (svref pl i)))))
            (setq k (1+ i)))))
  ;; a baseline value that is unbound now is bound again, a symbol that had no value is unbound again
  (let ((ns maxima::*ctm-g-ns*) (bd maxima::*ctm-g-bd*) (t2 maxima::*ctm-g-t2*) (t5 maxima::*ctm-g-t5*) (k 0))
    (map-into t2 (function boundp) ns)
    (map-into t5 (function eq) t2 bd)
    (loop (let ((i (position nil t5 :start k)))
            (unless i (return))
            (let ((s (svref ns i)))
              (maxima::ctm-g-note s)
              (if (svref bd i)
                  (let ((j (gethash s maxima::*ctm-g-vi*))) (setf (symbol-value s) (svref maxima::*ctm-g-vv* j)))
                  (makunbound s)))
            (setq k (1+ i)))))
  (let ((vs maxima::*ctm-g-vs*) (vv maxima::*ctm-g-vv*) (vc maxima::*ctm-g-vc*) (t3 maxima::*ctm-g-t3*))
    (map-into t3 (function symbol-value) vs)
    (dotimes (i (length vs))
      (let ((v (svref vv i)) (c (svref vc i)) (cur (svref t3 i)) (s (svref vs i)))
        (unless (and (eq cur v) (equal cur c))
          (maxima::ctm-g-note s)
          (setf (symbol-value s) v)
          (when (and (consp v) (not (eq v c)))
            (setf (car v) (car c) (cdr v) (cdr c))
            (setf (svref vc i) (copy-tree v)))))))
  (maxima::ctm-g-crestore)
  t)
(defun maxima::ctm-g-fresh-p (s)
  (and s (eq (symbol-package s) (find-package :maxima)) (not (gethash s maxima::*ctm-g-set*))))
(defun maxima::ctm-g-clean (s)
  (setf (symbol-plist s) nil)
  (when (boundp s) (makunbound s))
  (when (fboundp s) (fmakunbound s))
  (unintern s :maxima)
  (incf (svref maxima::*ctm-g-stats* 2)))
(defun maxima::ctm-g-name (name)
  (let ((s (find-symbol (concatenate (quote string) "$" (maxima::maybe-invert-string-case name)) :maxima)))
    (when (maxima::ctm-g-fresh-p s) (maxima::ctm-g-clean s))))
(defun maxima::ctm-g-sweep ()
  (let ((fresh nil) (pk (find-package :maxima)))
    (do-symbols (s :maxima)
      (when (and (eq (symbol-package s) pk) (not (gethash s maxima::*ctm-g-set*))) (push s fresh)))
    (dolist (s fresh) (maxima::ctm-g-clean s))
    (incf (svref maxima::*ctm-g-stats* 3))))
(defun maxima::ctm-g-end (names)
  (incf (svref maxima::*ctm-g-stats* 0))
  (setq maxima::*ctm-g-seen* nil)
  (maxima::ctm-g-restore)
  (setq *gensym-counter* maxima::*ctm-g-gc*)
  (when maxima::*ctm-g-seen* (incf (svref maxima::*ctm-g-stats* 1)))
  (unless (= (maxima::ctm-g-count) maxima::*ctm-g-n*)
    (dolist (name names) (maxima::ctm-g-name name))
    (unless (= (maxima::ctm-g-count) maxima::*ctm-g-n*) (maxima::ctm-g-sweep)))
  t)
t)`;
    // The channel of the results and the classification of the conditions of the runtime. maxima::ctm-run evaluates a program and writes its result, a
    // string, to the file whose name only Lisp code and the host hold (*ctm-result-path*): the first character says whether a condition of the runtime
    // was caught on the way, the rest is the JSON of the result. No Maxima name maps to these Lisp symbols (a Maxima identifier is the symbol with the
    // prefix $, and the text of a program cannot name a Lisp symbol: `?`, `:lisp` and the names that reach Lisp are refused at build time and by %_C), the
    // file is written after the program has ended, and the output of Maxima is not a result: nothing that a program prints is read.
    // $ctm_classified_errcatch of the startup is defined again here, with the same classification, and records that it returned "internal" (*ctm-dirty*): a
    // condition other than a Maxima error or an arithmetic error unwound the program, possibly half way through a change of the runtime's own state
    // (a condition that a library function catches itself, as STACK's answer tests do with their own errcatch, is the library's and is not recorded).
    const ISOLATION_RESULT = String.raw`(progn
(defvar maxima::*ctm-result-path* nil)
(defvar maxima::*ctm-dirty* nil)
(maxima::defmspec maxima::$ctm_classified_errcatch (form)
  (let ((kind "learner"))
    (let ((result (maxima::errcatch
                    (handler-bind ((error (lambda (condition)
                                            (setq kind (if (typep condition '(or maxima::maxima-$error arithmetic-error)) "learner" "internal")))))
                      (maxima::mevaln (cdr form))))))
      (cond (result (list '(maxima::mlist) "ok" (car result)))
            (t (when (equal kind "internal") (setq maxima::*ctm-dirty* t))
               (list '(maxima::mlist) kind))))))
(defun maxima::ctm-write (text)
  (with-open-file (out maxima::*ctm-result-path* :direction :output :if-exists :overwrite :if-does-not-exist :create :external-format :utf-8)
    (write-string text out))
  t)
(defun maxima::ctm-run (command)
  (setq maxima::*ctm-dirty* nil)
  (let ((result (maxima::$eval_string command)))
    (when (stringp result)
      (maxima::ctm-write (concatenate 'string (if maxima::*ctm-dirty* "1" "0") result)))
    t))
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
      onOutput(text);
      // While a program runs its output is not read: it is neither kept nor bounded, and a large output does not stop the session.
      if (evaluating) return;
      output += text;
      if (output.length > 2 * 1024 * 1024) throw new RuntimeFault('Maxima output exceeded its bound');
    };
    // `poisoned`: the session failed and cannot be used. `retired`: it answered, and a condition of the runtime that a learner's text caused was caught
    // on the way (see ISOLATION_RESULT). What such a condition left behind in Lisp structures that the isolation layers do not compare is not known:
    // the layers are run at their full strength after that program (the baseline of every symbol is put back and the package is scanned for symbols the
    // program interned), and the transports replace the worker (the Node session before its next program, the page before its next request).
    // The flag stays set; it is never cleared.
    const session = {manifest, get poisoned() { return poisoned; }, get retired() { return retired; }};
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
          // The library files that open while a program runs (see ISOLATION_GENERAL): the opens that succeed are recorded.
          const open = FS.open;
          FS.open = function (path, ...rest) {
            const stream = open.call(this, path, ...rest);
            if (watching && /\.(mac|lisp|fas|fasl|o)$/i.test(String(path)) && opened.length < 8) opened.push(String(path));
            return stream;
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
          session.maximaVersion = marker[2];
          try { prepareIsolation(); } catch (error) { fail(error); return; }
          output = ''; started = true; resolve(session);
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
      function prepareIsolation() {
        const maxima = text => lisp('(maxima::$eval_string "' + text.replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '")');
        for (const text of ISOLATION) maxima(text);
        lisp(ISOLATION_RESULT); lisp('(setq maxima::*ctm-result-path* "' + resultPath + '")');
        lisp(ISOLATION_LISP); lisp('(maxima::ctm-begin)');
        // Forward and in reverse: the state after the last option of a function is compared with the baseline, and the baseline may be that option.
        for (const order of [ISOLATION_PREWARM, [...ISOLATION_PREWARM].reverse()]) {
          for (const text of order) maxima('errcatch(' + text + ')');
          lisp('(maxima::ctm-collect)'); lisp('(maxima::ctm-seal)');
        }
        // The library files that load on first use are loaded now, so that what they define is part of the baseline of the general layer, which
        // takes the state that is left as the baseline of every symbol.
        for (const name of LAZY_LIBRARY) lisp('(si:load-binary "/maxima-' + name + '.fas" nil nil :default)');
        for (const text of LAZY_CALLS) maxima('errcatch(' + text + ')');
        lisp(ISOLATION_GENERAL); lisp('(maxima::ctm-g-begin)');
        isolationReady = true;
      }
      session.isolationStats = () => {
        // The counters of the general layer: programs checked, programs that needed a restore, the symbols that were removed, scans of the
        // package, and the names of the first baseline symbols that the last restore put back. They are written to the channel of the results.
        if (!isolationReady) return null;
        scope.FS.writeFile(resultPath, new Uint8Array(0));
        lisp('(maxima::ctm-write (format nil "~{~D~^,~}|~{~A~^,~}" (coerce maxima::*ctm-g-stats* (quote list)) maxima::*ctm-g-seen*))');
        const record = /^([^|]*)\|([^\r\n]*)$/.exec(scope.FS.readFile(resultPath, {encoding: 'utf8'}));
        return record ? {counters: record[1].split(',').map(Number), restored: record[2] ? record[2].split(',') : []} : null;
      };
      session.evaluate = expression => {
        if (!started || poisoned) throw new RuntimeFault('Maxima session is unavailable');
        if (typeof expression !== 'string' || !expression.trim() || expression.length > 300000 || expression.includes('\0')) {
          throw new TypeError('Invalid trusted Maxima program');
        }
        output = '';
        // The question program may order symbols or add facts to the Maxima context (ordergreat, orderless, assume,
        // declare); both outlive the program. ctm_isolation_end ends them after every program, whatever the program did.
        // The facts that the library itself holds at start are the baseline and stay. The baseline of everything else is taken when the
        // session starts (prepareIsolation). The value of the block is the JSON of the result; ctm-run (ISOLATION_RESULT) writes it to the channel.
        const command = 'block([%ERR:["stack_map"],%NOTES:["stack_map"],%FEEDBACK:["stack_map"],%stmt:"ctm-native",_ctm_result],'
          + '_ctm_result:ctm_classified_errcatch(' + expression + '),'
          + 'ctm_isolation_end(),'
          + 'if length(%ERR)>1 then _ctm_result:["learner"],'
          + 'stackjson_stringify(_ctm_result))';
        opened.length = 0; watching = true;
        try {
          scope.FS.writeFile(resultPath, new Uint8Array(0));
          evaluating = true;
          try { lisp('(maxima::ctm-run "' + command.replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '")'); } finally { evaluating = false; }
          const record = scope.FS.readFile(resultPath, {encoding: 'utf8'});
          if (record.length < 2) throw new RuntimeFault('Maxima returned an incomplete result');
          if (record[0] === '1') retired = true;
          const value = JSON.parse(record.slice(1));
          if (!Array.isArray(value) || !['ok', 'learner', 'internal'].includes(value[0])) throw new RuntimeFault('Invalid Maxima result');
          if (value[0] === 'learner') throw new CASError('Maxima could not evaluate the question program');
          if (value[0] !== 'ok' || value.length !== 2) throw new RuntimeFault('Internal Maxima condition');
          return value[1];
        } catch (error) {
          if (!(error instanceof CASError)) poisoned = true;
          throw error;
        } finally {
          // What the program's library calls changed (see ISOLATION_LISP) is put back, outside the program and whatever its result.
          watching = false;
          if (!poisoned) {
            try {
              // A library file that opened in the program is a load that the baseline does not hold: the worker is not reused.
              if (opened.length) throw new RuntimeFault('a library file loaded during the program: ' + opened.join(', '));
              // A caught condition of the runtime: the full restore (the baseline is put back whether or not the comparison sees a difference).
              lisp(retired ? '(maxima::ctm-restore t)' : '(maxima::ctm-restore)');
              // The names of the program's text: the symbols that it interned are looked up by them (see ISOLATION_GENERAL).
              const names = [...new Set(command.match(/[\p{L}_%][\p{L}\p{N}_%]*/gu) || [])].filter(name => name.length < 200);
              lisp('(maxima::ctm-g-end (quote (' + names.map(name => '"' + name + '"').join(' ') + ')))');
              if (retired) lisp('(maxima::ctm-g-sweep)');
            } catch (error) { poisoned = true; throw new RuntimeFault('Maxima state could not be restored: ' + error); }
          }
        }
      };
    });
  }
  root.CTMMaximaDirect = {open, RuntimeFault, CASError};
})(globalThis);
