/*!
    The resolver and type checker of Chapters 4 and 6, for the constructs that the parser
    implements so far. It binds every name, checks every call, and produces the checked
    tree of Section 7.3. Constructs that it does not implement yet, including every prelude
    name other than `print`, are refused with exit status 4 (decision 0010).
*/

use crate::ast::{Expression, Identifier, Item, Module, Statement};
use crate::cycles::on_cycles;
use crate::prelude;
use crate::token::{
    LARGEST_WIDTH, SMALLEST_SIGNED_WIDTH, SMALLEST_UNSIGNED_WIDTH, has_invalid_sized_type_form,
    reserved_word_differing_in_case,
};
use base::diagnostic::{Diagnostic, Failure, Label, Limitation};
use base::source::Span;
use std::collections::HashMap;

const PHASE: &str = "checker";
/// The name of the functions that construct the types of their module, and that only type calls call (Section 6.6).
const CREATE: &str = "create";

/// The checked tree of one module (Section 7.3).
#[derive(Clone, Debug, PartialEq)]
pub struct Program {
    /// The module path, which default symbol names encode (errata E11 and E13).
    pub module_path: String,
    pub functions: Vec<Function>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Function {
    pub name: String,
    pub exported: bool,
    /// Every function that the checker implements so far has the result type `nothing`.
    pub body: Vec<CheckedStatement>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum CheckedStatement {
    /// A call of the function of the module with this index, at this span.
    Call { function: usize, span: Span },
    /// `print` of a value of type `string`: the text and a line feed (Section 9.2).
    Print { text: String },
}

impl Program {
    /// The index of the function named `main`, if the module declares one.
    pub fn main(&self) -> Option<usize> {
        self.functions.iter().position(|function| function.name == "main")
    }
}

/// The checked tree, and the warnings found while checking it.
#[derive(Debug)]
pub struct Checked {
    pub program: Program,
    pub warnings: Vec<Diagnostic>,
}

/**
    Checks a module. When it is rejected, the diagnostics hold the warnings found before the
    error as well, in the order of their positions, so that only `--quiet` leaves them out
    (Section 8.1).
*/
pub fn check(module: &Module, module_path: &str) -> Result<Checked, Failure> {
    let mut warnings = Vec::new();
    match check_module(module, module_path, &mut warnings) {
        Ok(program) => Ok(Checked { program, warnings }),
        Err(Failure::Rejected(errors)) => {
            let mut diagnostics = warnings;
            diagnostics.extend(errors);
            diagnostics.sort_by_key(|diagnostic| diagnostic.span.start);
            Err(Failure::Rejected(diagnostics))
        }
        Err(failure) => Err(failure),
    }
}

fn check_module(module: &Module, module_path: &str, warnings: &mut Vec<Diagnostic>) -> Result<Program, Failure> {
    let mut functions: HashMap<&str, usize> = HashMap::new();
    for (index, Item::Function(function)) in module.items.iter().enumerate() {
        let name = function.name.name.as_str();
        if let Some(&first) = functions.get(name) {
            let Item::Function(earlier) = &module.items[first];
            return Err(second_declaration(&earlier.name, &function.name).into());
        }
        functions.insert(name, index);
        warnings.extend(identifier_warning(&function.name));
        warnings.extend(module_level_warning(&function.name));
    }
    let mut checked = Vec::new();
    for Item::Function(function) in &module.items {
        let Some(body) = &function.body else {
            return Err(Diagnostic::error(
                "H0325",
                function.name.span,
                format!("{} has no body; only interface members and foreign functions may omit it", function.name.name),
            )
            .into());
        };
        let mut statements = Vec::new();
        for statement in &body.statements {
            match statement {
                Statement::Pass => {}
                Statement::Expression(expression) => statements.push(check_statement(expression, &functions)?),
            }
        }
        checked.push(Function { name: function.name.name.clone(), exported: function.exported, body: statements });
    }
    check_cycles(module, &checked)?;
    Ok(Program { module_path: module_path.to_string(), functions: checked })
}

/**
    The error of a second function of one name in a module. Two functions without parameters
    have no first parameter types that could tell them apart (Section 6.6, H0205). Functions
    named create are told apart by their result types instead, and the two return nothing, as
    every function that stage 0 parses does (erratum E41, H0326).
*/
fn second_declaration(earlier: &Identifier, later: &Identifier) -> Diagnostic {
    let name = &later.name;
    let error = if name == CREATE {
        Diagnostic::error("H0326", later.span, "this module has two functions named create for one result type")
    } else {
        Diagnostic::error("H0205", later.span, format!("{name} is declared twice in this module"))
    };
    error
        .with_label(Label::new(earlier.span, "first declared here"))
        .with_label(Label::new(later.span, "declared again here"))
}

/**
    A function that is part of a cycle of calls within its module must state its result
    type (Section 4.18, rule 6, H0303). Stage 0 parses no result types, so every function in
    a cycle omits it; an exported function's omitted result type means nothing and counts
    as stated (erratum E27). H0303 is reported at the first such function of the module.
*/
fn check_cycles(module: &Module, functions: &[Function]) -> Result<(), Failure> {
    let callees: Vec<Vec<usize>> = functions
        .iter()
        .map(|function| {
            function
                .body
                .iter()
                .filter_map(|statement| match statement {
                    CheckedStatement::Call { function, .. } => Some(*function),
                    CheckedStatement::Print { .. } => None,
                })
                .collect()
        })
        .collect();
    let on_cycle = on_cycles(&callees);
    for (index, Item::Function(function)) in module.items.iter().enumerate() {
        if on_cycle[index] && !function.exported {
            let name = &function.name.name;
            return Err(Diagnostic::error(
                "H0303",
                function.name.span,
                format!("{name} is part of a cycle of calls, so its result type must be stated"),
            )
            .with_why(format!("an omitted result type is inferred from the function's returns, so that of {name} would depend on itself"))
            .with_help(format!("state the result type, as in function nothing {name}()"))
            .into());
        }
    }
    Ok(())
}

/**
    The warning of Section 2.5 or 2.7 for an identifier, reported where a declaration
    introduces it (erratum E19). An identifier has at most one: W0101 needs a capital
    letter, and W0102 a lowercase prefix.
*/
fn identifier_warning(name: &Identifier) -> Option<Diagnostic> {
    if let Some(reserved) = reserved_word_differing_in_case(&name.name) {
        return Some(Diagnostic::warning(
            "W0101",
            name.span,
            format!("{} differs from the reserved word {reserved} only in letter case", name.name),
        ));
    }
    has_invalid_sized_type_form(&name.name).then(|| {
        Diagnostic::warning(
            "W0102",
            name.span,
            format!(
                "{} has the form of a sized type name with an invalid width; a width is {SMALLEST_SIGNED_WIDTH} to \
                 {LARGEST_WIDTH} after integer and int, {SMALLEST_UNSIGNED_WIDTH} to {LARGEST_WIDTH} after \
                 unsignedinteger and uint, and has no leading zero",
                name.name
            ),
        )
    })
}

/// Warning W0205 for a module-level declaration that hides a prelude name (Section 2.5, erratum E23).
fn module_level_warning(name: &Identifier) -> Option<Diagnostic> {
    prelude::is_hidden_by_declaration(&name.name).then(|| {
        Diagnostic::warning(
            "W0205",
            name.span,
            format!("this declaration hides the prelude's {} in this module", name.name),
        )
    })
}

/**
    What a name means where it is used (Section 6.9): a declaration of the module, then a
    name of the prelude or the target module.
*/
enum Meaning {
    Function(usize),
    Print,
    OtherPrelude,
}

fn resolve(identifier: &Identifier, functions: &HashMap<&str, usize>) -> Result<Meaning, Failure> {
    if let Some(&index) = functions.get(identifier.name.as_str()) {
        return Ok(Meaning::Function(index));
    }
    if identifier.name == "print" {
        return Ok(Meaning::Print);
    }
    if prelude::is_in_scope(&identifier.name) {
        return Ok(Meaning::OtherPrelude);
    }
    Err(Diagnostic::error("H0201", identifier.span, format!("unknown name {}", identifier.name)).into())
}

/// An expression statement that is not a call (Section 3.3.1, erratum E20).
fn unused_value(span: Span) -> Failure {
    Diagnostic::error("H0307", span, "the value of this expression is not used")
        .with_help("an expression used as a statement must be a call")
        .into()
}

/// A call of a function named create by its name instead of through a type call (Section 6.6, erratum E41).
fn create_called_by_name(name: &Identifier) -> Failure {
    Diagnostic::error("H0326", name.span, "a function named create is called only through type calls")
        .with_why("a type call, such as Point(...), selects the create function that returns the type")
        .with_help("write the type call, or give the function another name")
        .into()
}

/// An expression used as a statement must be a call (Section 3.3.1).
fn check_statement(expression: &Expression, functions: &HashMap<&str, usize>) -> Result<CheckedStatement, Failure> {
    let Expression::Call { callee, arguments, span } = expression else {
        if let Expression::Name(identifier) = expression
            && let Meaning::OtherPrelude | Meaning::Print = resolve(identifier, functions)?
        {
            return Err(Limitation::new(PHASE, "a prelude name used as a value", Some(identifier.span)).into());
        }
        return Err(unused_value(expression.span()));
    };
    let Expression::Name(identifier) = callee.as_ref() else {
        return Err(Limitation::new(PHASE, "a call of an expression other than a name", Some(callee.span())).into());
    };
    match resolve(identifier, functions)? {
        Meaning::Function(_) if identifier.name == CREATE => Err(create_called_by_name(identifier)),
        Meaning::Function(function) => {
            if let Some(first) = arguments.first() {
                return Err(Diagnostic::error(
                    "H0301",
                    first.span(),
                    format!("{} takes no arguments, but this call gives {}", identifier.name, arguments.len()),
                )
                .into());
            }
            Ok(CheckedStatement::Call { function, span: *span })
        }
        Meaning::Print => check_print(arguments, *span, functions),
        Meaning::OtherPrelude => {
            Err(Limitation::new(PHASE, format!("the prelude's {}", identifier.name), Some(identifier.span)).into())
        }
    }
}

/**
    `print(T value) where T is printable` (Section 9.2). A string literal argument needs an
    expected type, so it is skipped while T is inferred, and T then takes the type that
    rule 5 of Section 4.18 gives the literal, `string`, which satisfies `printable`
    (rule 7 of Section 4.18).
*/
fn check_print(
    arguments: &[Expression],
    span: Span,
    functions: &HashMap<&str, usize>,
) -> Result<CheckedStatement, Failure> {
    match arguments {
        [Expression::String { text, .. }] => Ok(CheckedStatement::Print { text: text.clone() }),
        [Expression::Name(identifier)] => match resolve(identifier, functions)? {
            Meaning::Function(_) | Meaning::Print | Meaning::OtherPrelude => {
                Err(Limitation::new(PHASE, "a function value", Some(identifier.span)).into())
            }
        },
        [other] => Err(Limitation::new(PHASE, "this argument of print", Some(other.span())).into()),
        _ => Err(Diagnostic::error(
            "H0301",
            arguments.get(1).map_or(span, Expression::span),
            format!("print takes one argument, but this call gives {}", arguments.len()),
        )
        .into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::lexer::tokenize;
    use crate::parser::parse;
    use base::source::SourceFile;

    fn check_text(text: &str) -> Result<Checked, Failure> {
        let file = SourceFile::new("test.huros", text);
        let module = parse(tokenize(&file).expect("valid tokens")).expect("the subset parses");
        check(&module, "test")
    }

    fn warning_codes(text: &str) -> Vec<&'static str> {
        check_text(text).expect("accepted").warnings.iter().map(|warning| warning.code).collect()
    }

    fn refused_construct(text: &str) -> String {
        match check_text(text) {
            Err(Failure::NotImplemented(limitation)) => limitation.construct,
            other => panic!("{text:?} gave {other:?}"),
        }
    }

    #[test]
    fn checks_the_walking_skeleton() {
        let checked = check_text("function main()\n    print(\"hello\")\n").expect("accepted");
        assert_eq!(checked.program.main(), Some(0));
        assert_eq!(checked.program.functions[0].body, [CheckedStatement::Print { text: "hello".into() }]);
        assert_eq!(checked.warnings, []);
    }

    #[test]
    fn resolves_calls_of_module_functions_in_any_order() {
        let checked =
            check_text("function main()\n    greet()\n\nfunction greet()\n    print(\"hi\")\n").expect("accepted");
        assert_eq!(
            checked.program.functions[0].body,
            [CheckedStatement::Call { function: 1, span: Span::new(20, 27) }]
        );
    }

    /// A function named create that returns nothing is no error, although no call reaches it (erratum E41).
    #[test]
    fn accepts_a_function_named_create_that_nothing_calls() {
        let checked = check_text("function create()\n    pass\n").expect("accepted");
        assert_eq!((checked.program.functions[0].name.as_str(), checked.warnings.len()), ("create", 0));
    }

    /// Both declarations have a label, so the message shows which two functions collide (erratum E30).
    #[test]
    fn a_second_declaration_labels_both() {
        for (name, code) in [("greet", "H0205"), ("create", "H0326")] {
            let text = format!("function {name}()\n    pass\nfunction {name}()\n    pass\n");
            let file = SourceFile::new("test.huros", &text);
            match check_text(&text) {
                Err(Failure::Rejected(diagnostics)) => {
                    let labels: Vec<(usize, &str)> = diagnostics[0]
                        .labels
                        .iter()
                        .map(|label| (file.position(label.span.start).line, label.text.as_str()))
                        .collect();
                    assert_eq!(diagnostics[0].code, code);
                    assert_eq!(labels, [(1, "first declared here"), (3, "declared again here")], "{name}");
                }
                other => panic!("{name} gave {other:?}"),
            }
        }
    }

    #[test]
    fn recursion_without_a_stated_result_type_is_h0303() {
        let cases = [
            ("function main()\n    main()\n", (1, 10)),
            ("function main()\n    ping()\n\nfunction ping()\n    pong()\n\nfunction pong()\n    ping()\n", (4, 10)),
            ("function main()\n    pass\n\nfunction spin()\n    spin()\n", (4, 10)),
            ("export function ping()\n    pong()\n\nfunction pong()\n    ping()\n", (4, 10)),
        ];
        for (text, (line, column)) in cases {
            let file = SourceFile::new("test.huros", text);
            match check_text(text) {
                Err(Failure::Rejected(diagnostics)) => {
                    assert_eq!(diagnostics[0].code, "H0303", "{text:?}");
                    let position = file.position(diagnostics[0].span.start);
                    assert_eq!((position.line, position.column), (line, column), "{text:?}");
                }
                other => panic!("{text:?} gave {other:?}"),
            }
        }
    }

    #[test]
    fn exported_functions_may_recurse() {
        let checked = check_text("export function ping()\n    ping()\n").expect("accepted by erratum E27");
        assert_eq!(
            checked.program.functions[0].body,
            [CheckedStatement::Call { function: 0, span: Span::new(27, 33) }]
        );
    }

    /// Each code at the position that erratum E30 states, or E20 for H0307 and E41 for H0326.
    #[test]
    fn reports_rule_violations_where_the_errata_state() {
        let cases = [
            ("function main()\n    greet()\n", "H0201", (2, 5)),
            ("function main()\n    input(\"x\")\n", "H0201", (2, 5)),
            ("function f()\n    pass\nfunction f()\n    pass\n", "H0205", (3, 10)),
            ("function f()\n    pass\nfunction main()\n    f(\"x\")\n", "H0301", (4, 7)),
            ("function main()\n    print()\n", "H0301", (2, 5)),
            ("function main()\n    print(\"a\", \"b\")\n", "H0301", (2, 16)),
            ("function f()\n    pass\nfunction main()\n    f\n", "H0307", (4, 5)),
            ("function main()\n    \"text\"\n", "H0307", (2, 5)),
            ("function f()\n", "H0325", (1, 10)),
            ("function create()\n    pass\nfunction create()\n    pass\n", "H0326", (3, 10)),
            ("function create()\n    pass\nfunction main()\n    create()\n", "H0326", (4, 5)),
            ("function create()\n    pass\nfunction main()\n    create(\"x\")\n", "H0326", (4, 5)),
            ("function create()\n    create()\n", "H0326", (2, 5)),
        ];
        for (text, code, (line, column)) in cases {
            let file = SourceFile::new("test.huros", text);
            match check_text(text) {
                Err(Failure::Rejected(diagnostics)) => {
                    let position = file.position(diagnostics[0].span.start);
                    assert_eq!((diagnostics[0].code, position.line, position.column), (code, line, column), "{text:?}");
                }
                other => panic!("{text:?} gave {other:?}"),
            }
        }
    }

    /// Warnings at the name of the declaration (errata E19 and E30).
    #[test]
    fn warns_at_the_name_of_the_declaration() {
        for (name, code) in [("trap", "W0205"), ("Match", "W0101"), ("int1", "W0102")] {
            let text = format!("function main()\n    pass\n\nfunction {name}()\n    pass\n");
            let file = SourceFile::new("test.huros", &text);
            let warnings = check_text(&text).expect("accepted").warnings;
            let position = file.position(warnings[0].span.start);
            assert_eq!((warnings[0].code, position.line, position.column), (code, 4, 10), "{name}");
        }
    }

    #[test]
    fn warns_where_a_declaration_hides_a_prelude_name() {
        for name in ["trap", "checked", "view", "printable", "less"] {
            assert_eq!(warning_codes(&format!("function {name}()\n    pass\n")), ["W0205"], "{name}");
        }
        for name in ["format", "add", "remainder", "start", "store", "write", "target", "present", "greet"] {
            assert_eq!(warning_codes(&format!("function {name}()\n    pass\n")), Vec::<&str>::new(), "{name}");
        }
    }

    #[test]
    fn warns_about_names_that_resemble_reserved_words() {
        for name in ["Match", "Int", "READ"] {
            assert_eq!(warning_codes(&format!("function {name}()\n    pass\n")), ["W0101"], "{name}");
        }
        for name in ["int1", "integer200", "uint256"] {
            assert_eq!(warning_codes(&format!("function {name}()\n    pass\n")), ["W0102"], "{name}");
        }
    }

    #[test]
    fn a_rejection_keeps_the_warnings_found_before_it_in_order() {
        match check_text("function main()\n    greet()\nfunction trap()\n    pass\n") {
            Err(Failure::Rejected(diagnostics)) => {
                let codes: Vec<&str> = diagnostics.iter().map(|diagnostic| diagnostic.code).collect();
                assert_eq!(codes, ["H0201", "W0205"]);
            }
            other => panic!("{other:?}"),
        }
    }

    #[test]
    fn refuses_names_and_arguments_beyond_the_skeleton() {
        let cases = [
            ("function main()\n    printerror(\"x\")\n", "the prelude's printerror"),
            ("function main()\n    compare(\"a\", \"b\")\n", "the prelude's compare"),
            ("function main()\n    equals(\"a\", \"b\")\n", "the prelude's equals"),
            ("function main()\n    format(\"a\", \"b\")\n", "the prelude's format"),
            ("function main()\n    writevalue(\"a\")\n", "the prelude's writevalue"),
            ("function main()\n    first(\"a\")\n", "the prelude's first"),
            ("function main()\n    target\n", "a prelude name used as a value"),
            ("function main()\n    print(main)\n", "a function value"),
            ("function main()\n    print(main())\n", "this argument of print"),
        ];
        for (text, construct) in cases {
            assert_eq!(refused_construct(text), construct, "{text:?}");
        }
    }
}
