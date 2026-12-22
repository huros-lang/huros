//! Which opening bracket each closing bracket closes (Section 2.2.1 and erratum E37).

use crate::token::{Symbol, Token, TokenKind};
use base::diagnostic::{Diagnostic, Failure};

/// The brackets that are open in a logical line or in an interpolation hole, innermost last.
#[derive(Default)]
pub struct OpenBrackets {
    openings: Vec<Symbol>,
}

impl OpenBrackets {
    pub fn innermost(&self) -> Option<Symbol> {
        self.openings.last().copied()
    }

    /**
        Follows the next token. A closing bracket closes the innermost open bracket, which
        must be of its own kind; otherwise it is H0021.
    */
    pub fn follow(&mut self, token: &Token) -> Result<(), Failure> {
        match token.kind {
            TokenKind::Symbol(opening @ (Symbol::OpenParenthesis | Symbol::OpenBracket)) => {
                self.openings.push(opening);
                Ok(())
            }
            TokenKind::Symbol(closing @ Symbol::CloseParenthesis) => {
                self.close(closing, Symbol::OpenParenthesis, token)
            }
            TokenKind::Symbol(closing @ Symbol::CloseBracket) => self.close(closing, Symbol::OpenBracket, token),
            _ => Ok(()),
        }
    }

    fn close(&mut self, closing: Symbol, opening: Symbol, token: &Token) -> Result<(), Failure> {
        let message = match self.openings.pop() {
            Some(innermost) if innermost == opening => return Ok(()),
            Some(innermost) => format!("the closing bracket '{closing}' does not match the open bracket '{innermost}'"),
            None => format!("the closing bracket '{closing}' has no opening bracket"),
        };
        Err(Diagnostic::error("H0021", token.span, message).into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use base::source::Span;

    /// Follows the brackets of `text`, and gives what stays open or the message of H0021.
    fn follow(text: &str) -> Result<Option<Symbol>, String> {
        let mut open = OpenBrackets::default();
        for (offset, _) in text.char_indices() {
            let symbol = Symbol::longest_at(&text[offset..]).expect("the text holds only symbols");
            let token = Token::new(TokenKind::Symbol(symbol), Span::new(offset, offset + 1));
            match open.follow(&token) {
                Ok(()) => {}
                Err(Failure::Rejected(diagnostics)) => {
                    assert_eq!((diagnostics[0].code, diagnostics[0].span), ("H0021", token.span));
                    return Err(diagnostics[0].message.clone());
                }
                Err(other) => panic!("{text:?} gave {other:?}"),
            }
        }
        Ok(open.innermost())
    }

    #[test]
    fn each_closing_bracket_closes_the_innermost_open_one() {
        assert_eq!(follow(""), Ok(None));
        assert_eq!(follow("([()][])"), Ok(None));
        assert_eq!(follow("([()"), Ok(Some(Symbol::OpenBracket)));
        assert_eq!(follow("[]("), Ok(Some(Symbol::OpenParenthesis)));
    }

    #[test]
    fn a_closing_bracket_of_the_other_kind_or_without_an_open_one_is_h0021() {
        let mismatched = |closing: char, open: char| {
            Err(format!("the closing bracket '{closing}' does not match the open bracket '{open}'"))
        };
        assert_eq!(follow("(]"), mismatched(']', '('));
        assert_eq!(follow("[(])"), mismatched(']', '('));
        assert_eq!(follow("([)"), mismatched(')', '['));
        assert_eq!(follow("())"), Err("the closing bracket ')' has no opening bracket".to_string()));
        assert_eq!(follow("]"), Err("the closing bracket ']' has no opening bracket".to_string()));
    }
}
