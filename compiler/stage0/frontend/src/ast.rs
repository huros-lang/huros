//! The syntax tree of Section 7.3, for the constructs that the parser implements so far.

use base::source::Span;

#[derive(Clone, Debug, PartialEq)]
pub struct Identifier {
    pub name: String,
    pub span: Span,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Module {
    pub items: Vec<Item>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Item {
    Function(FunctionDeclaration),
}

/**
    A function declaration (Section 3.2.1). Parameters, result types and clauses are not
    implemented yet (decision 0010), so a function here has none.
*/
#[derive(Clone, Debug, PartialEq)]
pub struct FunctionDeclaration {
    pub documentation: Option<String>,
    pub exported: bool,
    pub name: Identifier,
    /// From the word `function` to the closing parenthesis of the parameter list.
    pub header: Span,
    pub body: Option<Block>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Block {
    pub statements: Vec<Statement>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Statement {
    /// `pass` (Section 3.3.7).
    Pass(Span),
    /// An expression used as a statement (Section 3.3.1).
    Expression(Expression),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Expression {
    Name(Identifier),
    /// A string literal without interpolation, with its escapes decoded.
    String {
        text: String,
        span: Span,
    },
    Call {
        callee: Box<Expression>,
        arguments: Vec<Expression>,
        span: Span,
    },
}

impl Expression {
    pub fn span(&self) -> Span {
        match self {
            Expression::Name(identifier) => identifier.span,
            Expression::String { span, .. } | Expression::Call { span, .. } => *span,
        }
    }
}
