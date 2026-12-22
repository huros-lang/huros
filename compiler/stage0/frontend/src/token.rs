//! Tokens of the lexical grammar of Appendix A.1.

use base::source::Span;
use std::fmt;

/**
    Declares an enumeration of the words of one token class with their spellings, and the
    lookups that the code uses for that class: `all`, the variants in order, `all_in_tests`,
    the same for the unit tests only, and `from_spelling`, the variant that a spelling names.
*/
macro_rules! words {
    ($(#[$meta:meta])* $name:ident $words:tt with [$($lookup:ident),* $(,)?]) => {
        words!(@declare $(#[$meta])* $name $words);
        $(words!(@$lookup $name $words);)*
    };
    (@declare $(#[$meta:meta])* $name:ident { $($variant:ident = $spelling:literal),* $(,)? }) => {
        $(#[$meta])*
        #[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
        pub enum $name {
            $($variant),*
        }

        impl $name {
            pub fn spelling(self) -> &'static str {
                match self {
                    $($name::$variant => $spelling),*
                }
            }
        }

        impl fmt::Display for $name {
            fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
                formatter.write_str(self.spelling())
            }
        }
    };
    (@all $name:ident { $($variant:ident = $spelling:literal),* $(,)? }) => {
        impl $name {
            pub const ALL: &'static [$name] = &[$($name::$variant),*];
        }
    };
    (@all_in_tests $name:ident { $($variant:ident = $spelling:literal),* $(,)? }) => {
        #[cfg(test)]
        impl $name {
            pub const ALL: &'static [$name] = &[$($name::$variant),*];
        }
    };
    (@from_spelling $name:ident { $($variant:ident = $spelling:literal),* $(,)? }) => {
        impl $name {
            pub fn from_spelling(word: &str) -> Option<Self> {
                match word {
                    $($spelling => Some($name::$variant),)*
                    _ => None,
                }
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
    with [from_spelling, all_in_tests]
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
    with [all]
}

words! {
    /// The reserved type names of Section 2.7 that have no width.
    FixedType {
        Boolean = "boolean", Character = "character", String = "string", Integer = "integer",
        UnsignedInteger = "unsignedinteger", Float16 = "float16", BFloat16 = "bfloat16",
        Float32 = "float32", Float64 = "float64", Float128 = "float128", Nothing = "nothing",
        Never = "never",
    }
    with [from_spelling]
}

impl Symbol {
    /**
        The symbols listed in `ALL` are ordered longest first, so the first one that matches
        at a position is the longest match.
    */
    pub fn longest_at(text: &str) -> Option<Symbol> {
        Symbol::ALL.iter().copied().find(|symbol| text.starts_with(symbol.spelling()))
    }

    /// The assignment operators of Section 3.3.1: `=` and the ten compound assignments.
    pub fn is_assignment(self) -> bool {
        matches!(
            self,
            Symbol::Assign
                | Symbol::PlusAssign
                | Symbol::MinusAssign
                | Symbol::TimesAssign
                | Symbol::DivideAssign
                | Symbol::RemainderAssign
                | Symbol::AndAssign
                | Symbol::OrAssign
                | Symbol::XorAssign
                | Symbol::ShiftLeftAssign
                | Symbol::ShiftRightAssign
        )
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

/**
    One segment of a string literal: literal text, or an interpolation hole (Section 2.9.5),
    whose lexical rules the lexer checks. The parser refuses interpolation until milestone 3
    (decision 0010), so the lexer keeps nothing of a hole but its place.
*/
#[derive(Clone, Debug, PartialEq)]
pub enum StringPart {
    Text(String),
    Hole,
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
    /**
        A documentation line or block (Section 2.4), whose extent the lexer checks. The
        parser refuses documentation until milestone 4 (decision 0011), so its text is not
        kept.
    */
    Documentation,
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
            TokenKind::Documentation => "documentation".to_string(),
            TokenKind::Newline => "end of line".to_string(),
            TokenKind::Indent => "indented block".to_string(),
            TokenKind::Dedent => "end of block".to_string(),
            TokenKind::EndOfFile => "end of file".to_string(),
        }
    }
}

/// The smallest width of a signed sized type name (Section 2.7).
pub const SMALLEST_SIGNED_WIDTH: u8 = 2;
/// The smallest width of an unsigned sized type name (Section 2.7).
pub const SMALLEST_UNSIGNED_WIDTH: u8 = 1;
/// The largest width of a sized type name (Section 2.7).
pub const LARGEST_WIDTH: u8 = 128;

/**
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

/**
    The words that a width follows in a sized type name, and whether the type is signed
    (Sections 2.7 and 2.8). A longer prefix comes before its own prefix.
*/
const SIZED_TYPE_PREFIXES: [(&str, bool); 4] =
    [("unsignedinteger", false), ("integer", true), ("uint", false), ("int", true)];

fn is_decimal_digits(text: &str) -> bool {
    !text.is_empty() && text.bytes().all(|byte| byte.is_ascii_digit())
}

fn sized_type(word: &str) -> Option<ReservedType> {
    let (signed, digits) = SIZED_TYPE_PREFIXES
        .iter()
        .find_map(|(prefix, signed)| word.strip_prefix(prefix).map(|digits| (*signed, digits)))?;
    if !is_decimal_digits(digits) || digits.starts_with('0') {
        return None;
    }
    let width: u8 = digits.parse().ok()?;
    let smallest = if signed { SMALLEST_SIGNED_WIDTH } else { SMALLEST_UNSIGNED_WIDTH };
    (smallest..=LARGEST_WIDTH).contains(&width).then_some(ReservedType::Sized { signed, width })
}

/**
    The reserved word that `word` differs from only in letter case, if there is one: the
    condition of warning W0101 (Section 2.5).
*/
pub fn reserved_word_differing_in_case(word: &str) -> Option<String> {
    let lowercase = word.to_ascii_lowercase();
    if lowercase == word {
        return None;
    }
    match classify_word(&lowercase) {
        TokenKind::Identifier(_) => None,
        _ => Some(lowercase),
    }
}

/**
    Whether `word` has the form of a sized type name, `integer`, `unsignedinteger`, `int`
    or `uint` followed by decimal digits, with a width that makes it an identifier: the
    condition of warning W0102 (Section 2.7).
*/
pub fn has_invalid_sized_type_form(word: &str) -> bool {
    let has_form =
        SIZED_TYPE_PREFIXES.iter().any(|(prefix, _)| word.strip_prefix(prefix).is_some_and(is_decimal_digits));
    has_form && sized_type(word).is_none()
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
    fn a_line_continues_after_six_of_the_keywords() {
        let continuing: Vec<&str> =
            Keyword::ALL.iter().filter(|keyword| keyword.continues_line()).map(|keyword| keyword.spelling()).collect();
        assert_eq!(continuing, ["else", "until", "to", "and", "or", "is"]);
    }

    #[test]
    fn every_token_reads_as_it_is_written_or_by_its_name() {
        let string = TokenKind::String(vec![StringPart::Text("a".into())]);
        for (kind, description) in [
            (classify_word("function"), "'function'"),
            (classify_word("bool"), "'boolean'"),
            (classify_word("int8"), "'integer8'"),
            (classify_word("uint1"), "'unsignedinteger1'"),
            (classify_word("total"), "'total'"),
            (TokenKind::Integer("0x1F".into()), "'0x1F'"),
            (TokenKind::Float("1.5e3".into()), "'1.5e3'"),
            (string, "string literal"),
            (TokenKind::Symbol(Symbol::ShiftLeftAssign), "'<<='"),
            (TokenKind::Documentation, "documentation"),
            (TokenKind::Newline, "end of line"),
            (TokenKind::Indent, "indented block"),
            (TokenKind::Dedent, "end of block"),
            (TokenKind::EndOfFile, "end of file"),
        ] {
            assert_eq!(Token::new(kind, Span::new(0, 0)).describe(), description);
        }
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
    fn words_that_differ_from_reserved_words_only_in_case() {
        assert_eq!(reserved_word_differing_in_case("Match").as_deref(), Some("match"));
        assert_eq!(reserved_word_differing_in_case("READ").as_deref(), Some("read"));
        assert_eq!(reserved_word_differing_in_case("Int").as_deref(), Some("int"));
        assert_eq!(reserved_word_differing_in_case("INTEGER8").as_deref(), Some("integer8"));
        for word in ["match", "Type1", "Int1", "Count", "Print", "_"] {
            assert_eq!(reserved_word_differing_in_case(word), None, "{word}");
        }
    }

    #[test]
    fn words_of_the_sized_type_form_with_an_invalid_width() {
        for word in [
            "int1",
            "integer1",
            "integer2000",
            "integer129",
            "uint129",
            "uint256",
            "int08",
            "uint0",
            "unsignedinteger0",
        ] {
            assert!(has_invalid_sized_type_form(word), "{word}");
        }
        for word in
            ["int2", "integer128", "uint1", "uint128", "unsignedinteger1", "integer", "int", "Int1", "int1x", "intx1"]
        {
            assert!(!has_invalid_sized_type_form(word), "{word}");
        }
    }

    #[test]
    fn widths_at_the_edges_of_their_ranges() {
        assert_eq!(classify_word("integer2"), TokenKind::Type(ReservedType::Sized { signed: true, width: 2 }));
        assert_eq!(classify_word("uint128"), TokenKind::Type(ReservedType::Sized { signed: false, width: 128 }));
        for word in ["integer129", "uint129", "unsignedinteger129", "int256"] {
            assert_eq!(classify_word(word), TokenKind::Identifier(word.to_string()), "{word}");
            assert!(has_invalid_sized_type_form(word), "{word}");
        }
    }

    #[test]
    fn invalid_widths_are_identifiers() {
        for word in ["integer200", "int1", "uint256", "int08", "integer1", "unsignedinteger0", "Match", "READ", "_"] {
            assert_eq!(classify_word(word), TokenKind::Identifier(word.to_string()), "{word}");
        }
    }
}
