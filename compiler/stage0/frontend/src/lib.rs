/*!
    The frontend of the stage 0 compiler: lexer and layout (Chapter 2), parser (Chapter 3
    and Appendix A), and the resolver and checker (Chapters 4 and 6), which produce the
    checked tree of Section 7.3.
*/

pub mod ast;
pub mod check;
pub mod lexer;
pub mod parser;
pub mod token;
