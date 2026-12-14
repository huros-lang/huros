/*
    The resolver and type checker of Chapters 4 and 6, for the constructs that the parser
    implements so far. It binds every name, checks every call, and produces the checked
    tree of Section 7.3. Constructs that it does not implement yet, including every prelude
    name other than `print`, are refused with exit status 4 (decision 0010).
*/

use crate::ast::{Expression, Item, Module, Statement};
use base::diagnostic::{Diagnostic, Failure, Label, Limitation};
use base::source::Span;
use std::collections::HashMap;

const PHASE: &str = "checker";

/// The builtin functions and forms that the prelude declares (Section 9.2).
const PRELUDE_FUNCTIONS: &[&str] = &[
    "addressof",
    "assembly",
    "assert",
    "checked",
    "compiletime",
    "debugassert",
    "embedfile",
    "ignore",
    "maximum",
    "minimum",
    "print",
    "printerror",
    "regionview",
    "replace",
    "saturating",
    "staticassert",
    "swap",
    "trap",
    "uncheckedelement",
    "unreachable",
    "wrapping",
];

/// The types and interfaces that the prelude declares (Sections 2.7, 9.2 and 9.4).
const PRELUDE_TYPES: &[&str] = &[
    "view",
    "editview",
    "array",
    "tuple",
    "optional",
    "outcome",
    "pointer",
    "vector",
    "dynamic",
    "editdynamic",
    "foreignfunction",
    "range",
    "order",
    "formatter",
    "equatable",
    "ordered",
    "printable",
    "iterable",
    "editable",
    "consumable",
    "addable",
    "subtractable",
    "multipliable",
    "divisible",
    "negatable",
    "integral",
    "byteintegral",
    "floatingpoint",
    "numeric",
    "copyable",
    "sendable",
    "shareable",
    "unanchored",
    "plain",
];

/**
    Names that every module may use without a declaration or an import, besides the
    functions and types above: the variants of `order` and the `target` module (Section 9.1).
*/
const OTHER_PRELUDE_NAMES: &[&str] = &["less", "equal", "greater", "target"];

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
    pub span: Span,
    pub exported: bool,
    /// Every function that the checker implements so far has the result type `nothing`.
    pub body: Vec<CheckedStatement>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum CheckedStatement {
    /// A call of the function of the module with this index.
    Call { function: usize, span: Span },
    /// `print` of a value of type `string`: the text and a line feed (Section 9.2).
    Print { text: String, span: Span },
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

pub fn check(module: &Module, module_path: &str) -> Result<Checked, Failure> {
    let mut functions: HashMap<&str, usize> = HashMap::new();
    let mut warnings = Vec::new();
    for (index, Item::Function(function)) in module.items.iter().enumerate() {
        let name = function.name.name.as_str();
        if let Some(&first) = functions.get(name) {
            let Item::Function(earlier) = &module.items[first];
            return Err(Diagnostic::error(
                "H0205",
                function.name.span,
                format!("{name} is declared twice in this module"),
            )
            .with_label(Label::new(earlier.name.span, "first declared here"))
            .with_label(Label::new(function.name.span, "declared again here"))
            .into());
        }
        functions.insert(name, index);
        if PRELUDE_FUNCTIONS.contains(&name) || PRELUDE_TYPES.contains(&name) {
            warnings.push(Diagnostic::warning(
                "W0205",
                function.name.span,
                format!("this declaration hides the prelude's {name} in this module"),
            ));
        }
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
                Statement::Pass(_) => {}
                Statement::Expression(expression) => statements.push(check_statement(expression, &functions)?),
            }
        }
        checked.push(Function {
            name: function.name.name.clone(),
            span: function.name.span,
            exported: function.exported,
            body: statements,
        });
    }
    Ok(Checked { program: Program { module_path: module_path.to_string(), functions: checked }, warnings })
}

/**
    What a name means where it is used (Section 6.9): a declaration of the module, then a
    name of the prelude.
*/
enum Meaning {
    Function(usize),
    Print,
    OtherPrelude,
}

fn resolve(name: &str, span: Span, functions: &HashMap<&str, usize>) -> Result<Meaning, Failure> {
    if let Some(&index) = functions.get(name) {
        return Ok(Meaning::Function(index));
    }
    if name == "print" {
        return Ok(Meaning::Print);
    }
    if PRELUDE_FUNCTIONS.contains(&name) || PRELUDE_TYPES.contains(&name) || OTHER_PRELUDE_NAMES.contains(&name) {
        return Ok(Meaning::OtherPrelude);
    }
    Err(Diagnostic::error("H0201", span, format!("unknown name {name}")).into())
}

fn unused_value(span: Span) -> Failure {
    Diagnostic::error("H0307", span, "the value of this expression is not used")
        .with_help("an expression used as a statement must be a call (Section 3.3.1)")
        .into()
}

/// An expression used as a statement must be a call (Section 3.3.1).
fn check_statement(expression: &Expression, functions: &HashMap<&str, usize>) -> Result<CheckedStatement, Failure> {
    let Expression::Call { callee, arguments, span } = expression else {
        if let Expression::Name(identifier) = expression
            && let Meaning::OtherPrelude | Meaning::Print = resolve(&identifier.name, identifier.span, functions)?
        {
            return Err(Limitation::new(PHASE, "a prelude name used as a value", Some(identifier.span)).into());
        }
        return Err(unused_value(expression.span()));
    };
    let Expression::Name(identifier) = callee.as_ref() else {
        return Err(Limitation::new(PHASE, "a call of an expression other than a name", Some(callee.span())).into());
    };
    match resolve(&identifier.name, identifier.span, functions)? {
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

/*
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
        [Expression::String { text, .. }] => Ok(CheckedStatement::Print { text: text.clone(), span }),
        [Expression::Name(identifier)] => match resolve(&identifier.name, identifier.span, functions)? {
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

    fn error_code(text: &str) -> &'static str {
        match check_text(text) {
            Err(Failure::Rejected(diagnostics)) => diagnostics[0].code,
            other => panic!("{text:?} gave {other:?}"),
        }
    }

    #[test]
    fn checks_the_walking_skeleton() {
        let checked = check_text("function main()\n    print(\"hello\")\n").expect("accepted");
        assert_eq!(checked.program.main(), Some(0));
        assert_eq!(
            checked.program.functions[0].body,
            [CheckedStatement::Print { text: "hello".into(), span: Span::new(20, 34) }]
        );
        assert!(checked.warnings.is_empty());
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

    #[test]
    fn reports_rule_violations() {
        let cases = [
            ("function main()\n    greet()\n", "H0201"),
            ("function f()\n    pass\nfunction f()\n    pass\n", "H0205"),
            ("function f()\n    pass\nfunction main()\n    f(\"x\")\n", "H0301"),
            ("function main()\n    print()\n", "H0301"),
            ("function main()\n    print(\"a\", \"b\")\n", "H0301"),
            ("function f()\n    pass\nfunction main()\n    f\n", "H0307"),
            ("function main()\n    \"text\"\n", "H0307"),
            ("function f()\n", "H0325"),
        ];
        for (text, code) in cases {
            assert_eq!(error_code(text), code, "{text:?}");
        }
    }

    #[test]
    fn warns_when_a_declaration_hides_a_prelude_function() {
        let checked = check_text("function trap()\n    pass\n").expect("accepted");
        assert_eq!(checked.warnings.len(), 1);
        assert_eq!(checked.warnings[0].code, "W0205");
    }

    #[test]
    fn refuses_prelude_functions_it_does_not_implement() {
        match check_text("function main()\n    printerror(\"x\")\n") {
            Err(Failure::NotImplemented(limitation)) => assert_eq!(limitation.construct, "the prelude's printerror"),
            other => panic!("{other:?}"),
        }
    }
}
