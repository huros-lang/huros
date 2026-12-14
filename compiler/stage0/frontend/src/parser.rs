/*
    The recursive-descent parser of Appendix A. It implements the constructs of the
    walking skeleton: modules of function declarations without parameters, result types or
    clauses, whose bodies hold `pass` and calls of names with string literal arguments.
    Every other construct is refused with exit status 4 (decision 0010); milestone 3
    completes the grammar.
*/

use crate::ast::{Block, Expression, FunctionDeclaration, Identifier, Item, Module, Statement};
use crate::token::{Keyword, StringPart, Symbol, Token, TokenKind};
use base::diagnostic::{Failure, Limitation};

const PHASE: &str = "parser";

pub fn parse(tokens: Vec<Token>) -> Result<Module, Failure> {
    let mut parser = Parser { tokens, position: 0 };
    let mut items = Vec::new();
    while !parser.at(&TokenKind::EndOfFile) {
        items.push(parser.declaration_item()?);
    }
    Ok(Module { items })
}

struct Parser {
    tokens: Vec<Token>,
    position: usize,
}

impl Parser {
    fn current(&self) -> &Token {
        &self.tokens[self.position.min(self.tokens.len() - 1)]
    }

    fn ahead(&self, distance: usize) -> &Token {
        &self.tokens[(self.position + distance).min(self.tokens.len() - 1)]
    }

    fn at(&self, kind: &TokenKind) -> bool {
        &self.current().kind == kind
    }

    fn advance(&mut self) -> Token {
        let token = self.current().clone();
        if self.position < self.tokens.len() - 1 {
            self.position += 1;
        }
        token
    }

    fn refuse(&self, construct: impl Into<String>) -> Failure {
        Failure::NotImplemented(Limitation::new(PHASE, construct, Some(self.current().span)))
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
        let mut documentation: Option<String> = None;
        while let TokenKind::Documentation(text) = &self.current().kind {
            let text = text.clone();
            self.advance();
            self.expect(&TokenKind::Newline)?;
            documentation = Some(match documentation {
                Some(earlier) => format!("{earlier}\n{text}"),
                None => text,
            });
        }
        let exported = self.at(&TokenKind::Keyword(Keyword::Export));
        if exported {
            self.advance();
        }
        match &self.current().kind {
            TokenKind::Keyword(Keyword::Function) => {
                Ok(Item::Function(self.function_declaration(documentation, exported)?))
            }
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

    fn function_declaration(
        &mut self,
        documentation: Option<String>,
        exported: bool,
    ) -> Result<FunctionDeclaration, Failure> {
        let start = self.expect(&TokenKind::Keyword(Keyword::Function))?.span;
        let names_function =
            matches!(self.current().kind, TokenKind::Identifier(_)) && self.ahead(1).is_symbol(Symbol::OpenParenthesis);
        if !names_function {
            return Err(self.refuse("a declared result type"));
        }
        let name_token = self.advance();
        let TokenKind::Identifier(name) = name_token.kind else {
            unreachable!("names_function checked the identifier");
        };
        let name = Identifier { name, span: name_token.span };
        self.expect(&TokenKind::Symbol(Symbol::OpenParenthesis))?;
        if !self.current().is_symbol(Symbol::CloseParenthesis) {
            return Err(self.refuse("a function parameter"));
        }
        let close = self.advance();
        if let TokenKind::Keyword(Keyword::Take | Keyword::From | Keyword::Fails | Keyword::Where) = self.current().kind
        {
            return Err(self.refuse("a take, from, fails or where clause"));
        }
        self.expect(&TokenKind::Newline)?;
        let body = if self.at(&TokenKind::Indent) { Some(self.block()?) } else { None };
        Ok(FunctionDeclaration { documentation, exported, name, header: start.to(close.span), body })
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
            TokenKind::Keyword(Keyword::Pass) => Statement::Pass(self.advance().span),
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
            TokenKind::Documentation(_) => return Err(self.refuse("a nested function")),
            _ => {
                let expression = self.expression()?;
                if let TokenKind::Symbol(symbol) = self.current().kind
                    && symbol.spelling().ends_with('=')
                    && !matches!(
                        symbol,
                        Symbol::Equal | Symbol::NotEqual | Symbol::LessOrEqual | Symbol::GreaterOrEqual
                    )
                {
                    return Err(self.refuse("an assignment"));
                }
                Statement::Expression(expression)
            }
        };
        self.expect(&TokenKind::Newline)?;
        Ok(statement)
    }

    fn expression(&mut self) -> Result<Expression, Failure> {
        let mut expression = self.primary()?;
        loop {
            match &self.current().kind {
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
                TokenKind::Symbol(Symbol::Comma | Symbol::CloseParenthesis) | TokenKind::Newline => {
                    return Ok(expression);
                }
                _ => {
                    return Err(
                        self.refuse(format!("an operator or expression starting at {}", self.current().describe()))
                    );
                }
            }
        }
    }

    fn arguments(&mut self) -> Result<Vec<Expression>, Failure> {
        let mut arguments = Vec::new();
        if self.current().is_symbol(Symbol::CloseParenthesis) {
            return Ok(arguments);
        }
        loop {
            if matches!(self.current().kind, TokenKind::Identifier(_)) && self.ahead(1).is_symbol(Symbol::Assign) {
                return Err(self.refuse("a named argument"));
            }
            arguments.push(self.expression()?);
            if !self.current().is_symbol(Symbol::Comma) {
                return Ok(arguments);
            }
            self.advance();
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
    fn keeps_documentation_and_export() {
        let module = parse_text("documentation Greets.\nexport function greet()\n    pass\n").expect("parses");
        let [Item::Function(greet)] = module.items.as_slice() else { panic!("one function") };
        assert!(greet.exported);
        assert_eq!(greet.documentation.as_deref(), Some("Greets."));
    }

    #[test]
    fn refuses_constructs_beyond_the_skeleton() {
        let cases = [
            ("import memory\n", "an import line"),
            ("function integer one()\n    return 1\n", "a declared result type"),
            ("function f(integer x)\n    pass\n", "a function parameter"),
            ("function main()\n    if true\n        pass\n", "an if statement"),
            ("function main()\n    print(\"{1}\")\n", "string interpolation"),
            ("structure Point\n    integer x\n", "a structure declaration"),
        ];
        for (text, construct) in cases {
            match parse_text(text) {
                Err(Failure::NotImplemented(limitation)) => assert_eq!(limitation.construct, construct, "{text:?}"),
                other => panic!("{text:?} gave {other:?}"),
            }
        }
    }
}
