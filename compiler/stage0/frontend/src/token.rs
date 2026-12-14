//! Tokens of the lexical grammar of Appendix A.1.

use base::source::Span;
use std::fmt;

macro_rules! words {
    ($(#[$meta:meta])* $name:ident { $($variant:ident = $spelling:literal),* $(,)? }) => {
        $(#[$meta])*
        #[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
        pub enum $name {
            $($variant),*
        }

        impl $name {
            pub const ALL: &'static [$name] = &[$($name::$variant),*];

            pub fn spelling(self) -> &'static str {
                match self {
                    $($name::$variant => $spelling),*
                }
            }

            pub fn from_spelling(word: &str) -> Option<Self> {
                match word {
                    $($spelling => Some($name::$variant),)*
                    _ => None,
                }
            }
        }

        impl fmt::Display for $name {
            fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
                formatter.write_str(self.spelling())
            }
        }
    };
}

words! {
    /// The 49 keywords of Section 2.6 and the production `keyword` of Appendix A.1.
    Keyword {
        Function = "function", Return = "return", If = "if", Elseif = "elseif", Else = "else",
        For = "for", In = "in", While = "while", Repeat = "repeat", Until = "until", To = "to",
        Break = "break", Continue = "continue", Match = "match", Case = "case", Pass = "pass",
        Defer = "defer", Structure = "structure", Enumeration = "enumeration",
        Interface = "interface", Type = "type", Constant = "constant", Variable = "variable",
        Foreign = "foreign", Unchecked = "unchecked", Import = "import", Export = "export",
        From = "from", As = "as", Fails = "fails", Fail = "fail", Try = "try", Must = "must",
        Read = "read", Edit = "edit", Take = "take", Move = "move", And = "and", Or = "or",
        Not = "not", Is = "is", Of = "of", Where = "where", True = "true", False = "false",
        None = "none", Comment = "comment", Documentation = "documentation", Pragma = "pragma",
    }
}

words! {
    /// The symbol tokens of Section 2.10 and the production `symbol` of Appendix A.1.
    Symbol {
        ShiftLeftAssign = "<<=", ShiftRightAssign = ">>=", Equal = "==", NotEqual = "!=",
        LessOrEqual = "<=", GreaterOrEqual = ">=", ShiftLeft = "<<", ShiftRight = ">>",
        PlusAssign = "+=", MinusAssign = "-=", TimesAssign = "*=", DivideAssign = "/=",
        RemainderAssign = "%=", AndAssign = "&=", OrAssign = "|=", XorAssign = "^=",
        Plus = "+", Minus = "-", Times = "*", Divide = "/", Remainder = "%", Assign = "=",
        Less = "<", Greater = ">", BitAnd = "&", BitOr = "|", BitXor = "^", Complement = "~",
        OpenParenthesis = "(", CloseParenthesis = ")", OpenBracket = "[", CloseBracket = "]",
        Dot = ".", Comma = ",",
    }
}

words! {
    /// The reserved type names of Section 2.7 that have no width.
    FixedType {
        Boolean = "boolean", Character = "character", String = "string", Integer = "integer",
        UnsignedInteger = "unsignedinteger", Float16 = "float16", BFloat16 = "bfloat16",
        Float32 = "float32", Float64 = "float64", Float128 = "float128", Nothing = "nothing",
        Never = "never",
    }
}

impl Symbol {
    /**
        The symbols listed in `ALL` are ordered longest first, so the first one that matches
        at a position is the longest match.
    */
    pub fn longest_at(text: &str) -> Option<Symbol> {
        Symbol::ALL.iter().copied().find(|symbol| text.starts_with(symbol.spelling()))
    }

    /// Symbols after which a logical line continues on the next physical line (Section 2.2.1).
    pub fn continues_line(self) -> bool {
        !matches!(
            self,
            Symbol::OpenParenthesis
                | Symbol::CloseParenthesis
                | Symbol::OpenBracket
                | Symbol::CloseBracket
                | Symbol::Dot
                | Symbol::Complement
        )
    }
}

impl Keyword {
    /// Words after which a logical line continues on the next physical line (Section 2.2.1).
    pub fn continues_line(self) -> bool {
        matches!(self, Keyword::And | Keyword::Or | Keyword::To | Keyword::Until | Keyword::Else | Keyword::Is)
    }
}

/// A reserved type name of Section 2.7, after alias replacement (Section 2.8).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum ReservedType {
    Fixed(FixedType),
    /// `integer` or `unsignedinteger` followed by a width.
    Sized {
        signed: bool,
        width: u8,
    },
}

impl fmt::Display for ReservedType {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ReservedType::Fixed(fixed) => fixed.fmt(formatter),
            ReservedType::Sized { signed: true, width } => write!(formatter, "integer{width}"),
            ReservedType::Sized { signed: false, width } => write!(formatter, "unsignedinteger{width}"),
        }
    }
}

/// One segment of a string literal: literal text, or an interpolation hole.
#[derive(Clone, Debug, PartialEq)]
pub enum StringPart {
    Text(String),
    Hole(Hole),
}

/**
    An interpolation hole (Section 2.9.5): the tokens of its expression and of its format
    specification, which follows `as`.
*/
#[derive(Clone, Debug, PartialEq)]
pub struct Hole {
    pub tokens: Vec<Token>,
    pub format: Vec<Token>,
    pub span: Span,
}

#[derive(Clone, Debug, PartialEq)]
pub enum TokenKind {
    Keyword(Keyword),
    Type(ReservedType),
    Identifier(String),
    /// An integer literal, as written (Section 2.9.1).
    Integer(String),
    /// A floating-point literal, as written (Section 2.9.2).
    Float(String),
    String(Vec<StringPart>),
    Symbol(Symbol),
    /// The text of a documentation line or block (Section 2.4).
    Documentation(String),
    Newline,
    Indent,
    Dedent,
    EndOfFile,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Token {
    pub kind: TokenKind,
    pub span: Span,
}

impl Token {
    pub fn new(kind: TokenKind, span: Span) -> Self {
        Self { kind, span }
    }

    pub fn is_keyword(&self, keyword: Keyword) -> bool {
        self.kind == TokenKind::Keyword(keyword)
    }

    pub fn is_symbol(&self, symbol: Symbol) -> bool {
        self.kind == TokenKind::Symbol(symbol)
    }

    /// How the token reads in a message: "'name'", "end of line", "string literal".
    pub fn describe(&self) -> String {
        match &self.kind {
            TokenKind::Keyword(keyword) => format!("'{keyword}'"),
            TokenKind::Type(reserved) => format!("'{reserved}'"),
            TokenKind::Identifier(name) => format!("'{name}'"),
            TokenKind::Integer(text) | TokenKind::Float(text) => format!("'{text}'"),
            TokenKind::String(_) => "string literal".to_string(),
            TokenKind::Symbol(symbol) => format!("'{symbol}'"),
            TokenKind::Documentation(_) => "documentation".to_string(),
            TokenKind::Newline => "end of line".to_string(),
            TokenKind::Indent => "indented block".to_string(),
            TokenKind::Dedent => "end of block".to_string(),
            TokenKind::EndOfFile => "end of file".to_string(),
        }
    }
}

const SMALLEST_SIGNED_WIDTH: u8 = 2;
const SMALLEST_UNSIGNED_WIDTH: u8 = 1;
const LARGEST_WIDTH: u8 = 128;

/*
    Classifies a word (Sections 2.5 to 2.8): a keyword or keyword alias, a reserved type
    name or type alias, or an identifier. A width is decimal digits without a leading zero,
    from 2 to 128 after integer and int, and from 1 to 128 after unsignedinteger and uint;
    any other word of that form is an identifier.
*/
pub fn classify_word(word: &str) -> TokenKind {
    if let Some(keyword) = Keyword::from_spelling(word) {
        return TokenKind::Keyword(keyword);
    }
    let canonical = match word {
        "int" => "integer",
        "uint" => "unsignedinteger",
        "bool" => "boolean",
        "char" => "character",
        "const" => "constant",
        "var" => "variable",
        "struct" => "structure",
        "enum" => "enumeration",
        "float" => "float64",
        other => other,
    };
    if let Some(keyword) = Keyword::from_spelling(canonical) {
        return TokenKind::Keyword(keyword);
    }
    if let Some(fixed) = FixedType::from_spelling(canonical) {
        return TokenKind::Type(ReservedType::Fixed(fixed));
    }
    if let Some(sized) = sized_type(word) {
        return TokenKind::Type(sized);
    }
    TokenKind::Identifier(word.to_string())
}

fn sized_type(word: &str) -> Option<ReservedType> {
    let (signed, digits) = [("unsignedinteger", false), ("integer", true), ("uint", false), ("int", true)]
        .iter()
        .find_map(|(prefix, signed)| word.strip_prefix(prefix).map(|digits| (*signed, digits)))?;
    if digits.is_empty() || digits.starts_with('0') || !digits.bytes().all(|byte| byte.is_ascii_digit()) {
        return None;
    }
    let width: u8 = digits.parse().ok()?;
    let smallest = if signed { SMALLEST_SIGNED_WIDTH } else { SMALLEST_UNSIGNED_WIDTH };
    (smallest..=LARGEST_WIDTH).contains(&width).then_some(ReservedType::Sized { signed, width })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn there_are_49_keywords() {
        assert_eq!(Keyword::ALL.len(), 49);
    }

    #[test]
    fn symbols_are_ordered_longest_first() {
        for (index, symbol) in Symbol::ALL.iter().enumerate() {
            for later in &Symbol::ALL[index + 1..] {
                assert!(
                    !later.spelling().starts_with(symbol.spelling()) || later.spelling() == symbol.spelling(),
                    "{symbol} precedes the longer {later}"
                );
            }
        }
        assert_eq!(Symbol::longest_at("<<= 1"), Some(Symbol::ShiftLeftAssign));
        assert_eq!(Symbol::longest_at("<= 1"), Some(Symbol::LessOrEqual));
        assert_eq!(Symbol::longest_at("< 1"), Some(Symbol::Less));
        assert_eq!(Symbol::longest_at("!x"), None);
    }

    #[test]
    fn aliases_map_to_their_canonical_words() {
        assert_eq!(classify_word("var"), TokenKind::Keyword(Keyword::Variable));
        assert_eq!(classify_word("float"), TokenKind::Type(ReservedType::Fixed(FixedType::Float64)));
        assert_eq!(classify_word("int32"), TokenKind::Type(ReservedType::Sized { signed: true, width: 32 }));
        assert_eq!(classify_word("uint1"), TokenKind::Type(ReservedType::Sized { signed: false, width: 1 }));
        assert_eq!(classify_word("integer128"), TokenKind::Type(ReservedType::Sized { signed: true, width: 128 }));
    }

    #[test]
    fn invalid_widths_are_identifiers() {
        for word in ["integer200", "int1", "uint256", "int08", "integer1", "unsignedinteger0", "Match", "READ", "_"] {
            assert_eq!(classify_word(word), TokenKind::Identifier(word.to_string()), "{word}");
        }
    }
}
