/*!
    The recursive-descent parser of Appendix A. It implements the constructs of the
    walking skeleton: modules of function declarations without parameters, result types or
    clauses, whose bodies hold `pass` and calls of names with string literal arguments.
    Every other construct, documentation included, is refused with exit status 4 (decision
    0010); milestone 3 completes the grammar.
*/

use crate::NESTING_LIMIT;
use crate::ast::{Block, Expression, FunctionDeclaration, Identifier, Item, Module, Statement};
use crate::token::{Keyword, StringPart, Symbol, Token, TokenKind};
use base::diagnostic::{Failure, Limitation};

const PHASE: &str = "parser";

pub fn parse(tokens: Vec<Token>) -> Result<Module, Failure> {
    let mut parser = Parser { tokens, position: 0, depth: 0 };
    let mut items = Vec::new();
    while !parser.at(&TokenKind::EndOfFile) {
        items.push(parser.declaration_item()?);
    }
    Ok(Module { items })
}

struct Parser {
    /// The tokens of the file. The last one is `EndOfFile`, which no construct consumes.
    tokens: Vec<Token>,
    position: usize,
    /// How many expressions enclose the position.
    depth: usize,
}

impl Parser {
    fn current(&self) -> &Token {
        &self.tokens[self.position]
    }

    fn at(&self, kind: &TokenKind) -> bool {
        &self.current().kind == kind
    }

    /// Whether the token after the current one is `symbol`.
    fn symbol_follows(&self, symbol: Symbol) -> bool {
        self.tokens.get(self.position + 1).is_some_and(|token| token.is_symbol(symbol))
    }

    fn advance(&mut self) -> Token {
        let token = self.current().clone();
        self.position += 1;
        token
    }

    fn refuse(&self, construct: impl Into<String>) -> Failure {
        Failure::NotImplemented(Limitation::new(PHASE, construct, Some(self.current().span)))
    }

    /// Refuses the token after a complete expression, which no construct of the skeleton accepts.
    fn refuse_after_expression(&self) -> Failure {
        self.refuse(format!("an operator or expression starting at {}", self.current().describe()))
    }

    /**
        Consumes the expected token, or refuses: until milestone 3 the parser cannot tell
        a syntax error from a construct it does not know.
    */
    fn expect(&mut self, kind: &TokenKind) -> Result<Token, Failure> {
        if self.at(kind) {
            Ok(self.advance())
        } else {
            Err(self.refuse(format!("the syntax starting at {}", self.current().describe())))
        }
    }

    fn declaration_item(&mut self) -> Result<Item, Failure> {
        let exported = self.at(&TokenKind::Keyword(Keyword::Export));
        if exported {
            self.advance();
        }
        match &self.current().kind {
            TokenKind::Keyword(Keyword::Function) => Ok(Item::Function(self.function_declaration(exported)?)),
            TokenKind::Documentation => Err(self.refuse("documentation")),
            TokenKind::Keyword(keyword) => Err(self.refuse(match keyword {
                Keyword::Pragma => "a pragma line",
                Keyword::Import | Keyword::From => "an import line",
                Keyword::Unchecked => "an unchecked function",
                Keyword::Structure => "a structure declaration",
                Keyword::Enumeration => "an enumeration declaration",
                Keyword::Interface => "an interface declaration",
                Keyword::Type => "a type declaration",
                Keyword::Constant | Keyword::Variable => "a module-level binding",
                Keyword::Foreign => "a foreign declaration",
                _ => "this declaration",
            })),
            _ => Err(self.refuse(format!("a declaration starting at {}", self.current().describe()))),
        }
    }

    fn function_declaration(&mut self, exported: bool) -> Result<FunctionDeclaration, Failure> {
        self.expect(&TokenKind::Keyword(Keyword::Function))?;
        /*
            A.3 rule 1: the token after function names the function when it is an identifier
            followed by an opening parenthesis; otherwise a result type comes first.
        */
        let TokenKind::Identifier(name) = self.current().kind.clone() else {
            return Err(self.refuse("a declared result type"));
        };
        if !self.symbol_follows(Symbol::OpenParenthesis) {
            return Err(self.refuse("a declared result type"));
        }
        let name = Identifier { name, span: self.advance().span };
        self.expect(&TokenKind::Symbol(Symbol::OpenParenthesis))?;
        if !self.current().is_symbol(Symbol::CloseParenthesis) {
            return Err(self.refuse("a function parameter"));
        }
        self.advance();
        if let TokenKind::Keyword(Keyword::Take | Keyword::From | Keyword::Fails | Keyword::Where) = self.current().kind
        {
            return Err(self.refuse("a take, from, fails or where clause"));
        }
        self.expect(&TokenKind::Newline)?;
        let body = if self.at(&TokenKind::Indent) { Some(self.block()?) } else { None };
        Ok(FunctionDeclaration { exported, name, body })
    }

    fn block(&mut self) -> Result<Block, Failure> {
        self.expect(&TokenKind::Indent)?;
        let mut statements = Vec::new();
        while !self.at(&TokenKind::Dedent) {
            statements.push(self.statement()?);
        }
        self.advance();
        Ok(Block { statements })
    }

    fn statement(&mut self) -> Result<Statement, Failure> {
        let statement = match &self.current().kind {
            TokenKind::Keyword(Keyword::Pass) => {
                self.advance();
                Statement::Pass
            }
            TokenKind::Keyword(keyword) => {
                return Err(self.refuse(match keyword {
                    Keyword::Function => "a nested function",
                    Keyword::Pragma => "a pragma line",
                    Keyword::If => "an if statement",
                    Keyword::While => "a while loop",
                    Keyword::For => "a for loop",
                    Keyword::Repeat => "a repeat loop",
                    Keyword::Match => "a match statement",
                    Keyword::Unchecked => "an unchecked block",
                    Keyword::Defer => "a defer statement",
                    Keyword::Constant | Keyword::Variable => "a binding declaration",
                    Keyword::Return => "a return statement",
                    Keyword::Break | Keyword::Continue => "a loop exit",
                    Keyword::Fail => "a fail statement",
                    _ => "this statement",
                }));
            }
            TokenKind::Documentation => return Err(self.refuse("documentation")),
            _ => {
                let expression = self.expression()?;
                if let TokenKind::Symbol(symbol) = self.current().kind
                    && symbol.is_assignment()
                {
                    return Err(self.refuse("an assignment"));
                }
                Statement::Expression(expression)
            }
        };
        if !self.at(&TokenKind::Newline) {
            return Err(self.refuse_after_expression());
        }
        self.advance();
        Ok(statement)
    }

    /**
        An expression, nested at most `NESTING_LIMIT` deep (decision 0011), so that neither
        building nor dropping the syntax tree can exhaust the stack. It ends at the first token
        that cannot continue it, which the caller checks.
    */
    fn expression(&mut self) -> Result<Expression, Failure> {
        if self.depth == NESTING_LIMIT {
            return Err(self.refuse(format!("an expression nested in more than {NESTING_LIMIT} expressions")));
        }
        self.depth += 1;
        let expression = self.postfix_expression();
        self.depth -= 1;
        expression
    }

    /**
        A primary expression and the call applied to it. A call of the result of a call is
        refused (decision 0010), so a chain of calls never deepens the syntax tree.
    */
    fn postfix_expression(&mut self) -> Result<Expression, Failure> {
        let mut expression = self.primary()?;
        loop {
            match &self.current().kind {
                TokenKind::Symbol(Symbol::OpenParenthesis) if matches!(expression, Expression::Call { .. }) => {
                    return Err(self.refuse("a call of the result of a call"));
                }
                TokenKind::Symbol(Symbol::OpenParenthesis) => {
                    self.advance();
                    let arguments = self.arguments()?;
                    let close = self.expect(&TokenKind::Symbol(Symbol::CloseParenthesis))?;
                    let span = expression.span().to(close.span);
                    expression = Expression::Call { callee: Box::new(expression), arguments, span };
                }
                TokenKind::Symbol(Symbol::Dot) => return Err(self.refuse("member access")),
                TokenKind::Symbol(Symbol::OpenBracket) => return Err(self.refuse("indexing")),
                TokenKind::Keyword(Keyword::Of) => return Err(self.refuse("type arguments")),
                _ => return Ok(expression),
            }
        }
    }

    /// The arguments of a call, up to its closing parenthesis, which is left to the caller.
    fn arguments(&mut self) -> Result<Vec<Expression>, Failure> {
        let mut arguments = Vec::new();
        if self.current().is_symbol(Symbol::CloseParenthesis) {
            return Ok(arguments);
        }
        loop {
            if matches!(self.current().kind, TokenKind::Identifier(_)) && self.symbol_follows(Symbol::Assign) {
                return Err(self.refuse("a named argument"));
            }
            arguments.push(self.expression()?);
            match self.current().kind {
                TokenKind::Symbol(Symbol::Comma) => {
                    self.advance();
                }
                TokenKind::Symbol(Symbol::CloseParenthesis) => return Ok(arguments),
                _ => return Err(self.refuse_after_expression()),
            }
        }
    }

    fn primary(&mut self) -> Result<Expression, Failure> {
        let token = self.current().clone();
        match token.kind {
            TokenKind::Identifier(name) => {
                self.advance();
                Ok(Expression::Name(Identifier { name, span: token.span }))
            }
            TokenKind::String(parts) => {
                let text = plain_text(&parts).ok_or_else(|| self.refuse("string interpolation"))?;
                self.advance();
                Ok(Expression::String { text, span: token.span })
            }
            _ => Err(self.refuse(format!("an expression starting at {}", token.describe()))),
        }
    }
}

/// The text of a string literal without interpolation: its only part is text.
fn plain_text(parts: &[StringPart]) -> Option<String> {
    match parts {
        [StringPart::Text(text)] => Some(text.clone()),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::lexer::tokenize;
    use base::source::{SourceFile, Span};

    fn parse_text(text: &str) -> Result<Module, Failure> {
        let file = SourceFile::new("test.huros", text);
        parse(tokenize(&file).expect("valid tokens"))
    }

    fn refused_construct(text: &str) -> String {
        match parse_text(text) {
            Err(Failure::NotImplemented(limitation)) => limitation.construct,
            other => panic!("{text:?} gave {other:?}"),
        }
    }

    #[test]
    fn parses_the_walking_skeleton() {
        let module = parse_text("function main()\n    print(\"hello\")\n").expect("the skeleton parses");
        let [Item::Function(main)] = module.items.as_slice() else { panic!("one function") };
        assert_eq!(main.name.name, "main");
        let body = main.body.as_ref().expect("a body");
        let [Statement::Expression(Expression::Call { callee, arguments, .. })] = body.statements.as_slice() else {
            panic!("one call");
        };
        assert_eq!(**callee, Expression::Name(Identifier { name: "print".into(), span: Span::new(20, 25) }));
        assert_eq!(arguments.len(), 1);
    }

    #[test]
    fn keeps_export_and_a_missing_body() {
        let module = parse_text("export function greet()\n    pass\nfunction later()\n").expect("parses");
        let [Item::Function(greet), Item::Function(later)] = module.items.as_slice() else { panic!("two functions") };
        assert!(greet.exported);
        assert_eq!(greet.body.as_ref().map(|body| body.statements.as_slice()), Some([Statement::Pass].as_slice()));
        assert!(!later.exported);
        assert_eq!(later.body, None);
    }

    #[test]
    fn refuses_declarations_beyond_the_skeleton_by_their_names() {
        for (text, construct) in [
            ("import memory\n", "an import line"),
            ("from memory import heap\n", "an import line"),
            ("export structure Point\n    integer x\n", "a structure declaration"),
            ("enumeration Side\n    left\n", "an enumeration declaration"),
            ("interface Drawable\n    function draw(Self value)\n", "an interface declaration"),
            ("type Count = integer\n", "a type declaration"),
            ("constant limit = 1\n", "a module-level binding"),
            ("variable count = 1\n", "a module-level binding"),
            ("foreign function abs(integer32 value)\n", "a foreign declaration"),
            ("unchecked function peek()\n    pass\n", "an unchecked function"),
            ("pragma inline always\nfunction main()\n    pass\n", "a pragma line"),
            ("return\n", "this declaration"),
            ("main()\n", "a declaration starting at 'main'"),
            ("function integer one()\n    return 1\n", "a declared result type"),
            ("function Point origin()\n    pass\n", "a declared result type"),
            ("function f(integer x)\n    pass\n", "a function parameter"),
            ("function f() fails Error\n    pass\n", "a take, from, fails or where clause"),
            ("function f() + 1\n    pass\n", "the syntax starting at '+'"),
        ] {
            assert_eq!(refused_construct(text), construct, "{text:?}");
        }
    }

    #[test]
    fn refuses_statements_beyond_the_skeleton_by_their_names() {
        for (statement, construct) in [
            ("function inner()\n        pass", "a nested function"),
            ("pragma unroll 4", "a pragma line"),
            ("if true\n        pass", "an if statement"),
            ("while true\n        pass", "a while loop"),
            ("for x in y\n        pass", "a for loop"),
            ("repeat\n        pass\n    until true", "a repeat loop"),
            ("match x\n        case none\n            pass", "a match statement"),
            ("unchecked\n        pass", "an unchecked block"),
            ("defer print(\"a\")", "a defer statement"),
            ("constant x = 1", "a binding declaration"),
            ("variable x = 1", "a binding declaration"),
            ("return", "a return statement"),
            ("break", "a loop exit"),
            ("continue", "a loop exit"),
            ("fail none", "a fail statement"),
            ("import memory", "this statement"),
            ("x = \"a\"", "an assignment"),
            ("x += \"a\"", "an assignment"),
        ] {
            assert_eq!(refused_construct(&format!("function main()\n    {statement}\n")), construct, "{statement:?}");
        }
    }

    #[test]
    fn refuses_expressions_beyond_the_skeleton_by_their_names() {
        for (expression, construct) in [
            ("print(\"{1}\")", "string interpolation"),
            ("print(value = \"a\")", "a named argument"),
            ("print(\"a\") + 1", "an operator or expression starting at '+'"),
            ("print(\"a\" \"b\")", "an operator or expression starting at string literal"),
            ("print(1)", "an expression starting at '1'"),
            ("print(-x)", "an expression starting at '-'"),
            ("x.y()", "member access"),
            ("x[y]", "indexing"),
            ("list of integer", "type arguments"),
        ] {
            assert_eq!(refused_construct(&format!("function main()\n    {expression}\n")), construct, "{expression:?}");
        }
    }

    #[test]
    fn refuses_documentation_until_its_fields_are_checked() {
        let cases = [
            "documentation Greets.\nfunction main()\n    pass\n",
            "documentation\n    Prints a greeting.\n    parameter name the person to greet\nfunction main()\n    pass\n",
            "documentation\n    see nothere.atall\nexport function main()\n    pass\n",
            "function main()\n    documentation Inside.\n    pass\n",
        ];
        for text in cases {
            assert_eq!(refused_construct(text), "documentation", "{text:?}");
        }
    }

    #[test]
    fn a_call_of_the_result_of_a_call_is_refused() {
        let chain = |calls: usize| format!("function main()\n    main{}\n", "()".repeat(calls));
        assert!(parse_text(&chain(1)).is_ok());
        for calls in [2, 3, 100_000] {
            assert_eq!(refused_construct(&chain(calls)), "a call of the result of a call", "{calls}");
        }
    }

    #[test]
    fn expressions_nested_beyond_the_limit_are_refused() {
        let nested = |depth: usize| format!("function main()\n    {}\"x\"{}\n", "f(".repeat(depth), ")".repeat(depth));
        assert!(parse_text(&nested(NESTING_LIMIT - 1)).is_ok());
        let side_by_side = format!("function main()\n{}", "    f(\"x\")\n".repeat(NESTING_LIMIT + 1));
        assert!(parse_text(&side_by_side).is_ok(), "expressions that are not nested do not count");
        assert_eq!(
            refused_construct(&nested(NESTING_LIMIT)),
            format!("an expression nested in more than {NESTING_LIMIT} expressions")
        );
    }
}
