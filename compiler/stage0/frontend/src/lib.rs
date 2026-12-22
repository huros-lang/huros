/*!
    The frontend of the stage 0 compiler: lexer and layout (Chapter 2), parser (Chapter 3
    and Appendix A), and the resolver and checker (Chapters 4 and 6), which produce the
    checked tree of Section 7.3.
*/

pub mod ast;
mod brackets;
pub mod check;
pub mod cycles;
pub mod lexer;
pub mod parser;
pub mod prelude;
pub mod token;

/**
    The deepest nesting that stage 0 reads: string literals inside interpolation holes, and
    expressions inside expressions. Deeper nesting is refused with exit status 4 (decision
    0011), so that the recursion of the lexer and the parser stays well inside the stack.
*/
pub const NESTING_LIMIT: usize = 256;
