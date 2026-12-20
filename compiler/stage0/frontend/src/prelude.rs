/*!
    The names that the prelude declares (Sections 9.2 and 9.4) and the compile-time target
    module (Section 9.1), as name lookup (Section 6.9) and warning W0205 (Section 2.5,
    erratum E23) need them.
*/

/// The composite type constructors, `order`, `formatter` and the prelude interfaces.
const TYPES: &[&str] = &[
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
    "copyable",
    "sendable",
    "shareable",
    "unanchored",
    "plain",
    "integral",
    "byteintegral",
    "floatingpoint",
    "numeric",
];

/// The builtin functions and forms of Table 4 (Section 9.2).
const BUILTINS: &[&str] = &[
    "print",
    "printerror",
    "assert",
    "debugassert",
    "staticassert",
    "trap",
    "unreachable",
    "ignore",
    "wrapping",
    "saturating",
    "checked",
    "compiletime",
    "embedfile",
    "addressof",
    "swap",
    "replace",
    "minimum",
    "maximum",
    "regionview",
    "uncheckedelement",
    "assembly",
];

/**
    The members of sequences, pointers, views and foreign function values, properties
    included (Sections 5.11 and 9.2). Member syntax reaches them through the module that
    declares the receiver's type before any name in scope (Section 3.4.2), so declaring one
    in a module changes only plain calls, and produces no W0205 (erratum E23).
*/
const MEMBERS: &[&str] = &[
    "length",
    "start",
    "bytes",
    "first",
    "last",
    "splitat",
    "editsplitat",
    "swapelements",
    "fill",
    "copyfrom",
    "contains",
    "find",
    "sortelements",
    "address",
    "takevalue",
    "load",
    "store",
    "volatileload",
    "volatilestore",
    "offset",
    "fromaddress",
];

/// The three functions of `formatter`, members of that type like those above (Section 9.4).
const FORMATTER_FUNCTIONS: &[&str] = &["write", "writecharacter", "writevalue"];

/// The variants of `order`, written as bare names, which act as the prelude's constants (erratum E23).
const CONSTANTS: &[&str] = &["less", "equal", "greater"];

/**
    The functions that satisfy the requirements of the prelude interfaces for the built-in
    types (Section 9.4). They are interface members, so declaring one never produces W0205.
*/
const INTERFACE_MEMBERS: &[&str] = &[
    "equals",
    "compare",
    "format",
    "debugformat",
    "begin",
    "next",
    "beginedit",
    "nextedit",
    "consume",
    "nextowned",
    "add",
    "subtract",
    "multiply",
    "divide",
    "remainder",
    "negate",
];

/// The payload variants of `optional` and `outcome`, written in patterns (Section 4.11).
const PATTERN_VARIANTS: &[&str] = &["present", "success", "failure"];

/// The compile-time target module, which every module uses without an import (Section 9.1).
const TARGET_MODULE: &str = "target";

/// Whether a module-level declaration of this name hides a prelude name (W0205, erratum E23).
pub fn is_hidden_by_declaration(name: &str) -> bool {
    [TYPES, BUILTINS, CONSTANTS].iter().any(|names| names.contains(&name))
}

/// Whether name lookup reaches this name in the prelude or as the target module (Section 6.9).
pub fn is_in_scope(name: &str) -> bool {
    is_hidden_by_declaration(name)
        || [MEMBERS, FORMATTER_FUNCTIONS, INTERFACE_MEMBERS, PATTERN_VARIANTS].iter().any(|names| names.contains(&name))
        || name == TARGET_MODULE
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn interface_members_are_in_scope_but_hide_nothing() {
        for name in ["equals", "compare", "format", "add", "remainder"] {
            assert!(is_in_scope(name), "{name}");
            assert!(!is_hidden_by_declaration(name), "{name}");
        }
    }

    #[test]
    fn builtins_types_and_constants_are_hidden_by_a_declaration() {
        for name in ["print", "trap", "checked", "view", "printable", "order", "less"] {
            assert!(is_hidden_by_declaration(name), "{name}");
        }
    }

    #[test]
    fn members_the_target_module_and_pattern_variants_hide_nothing() {
        for name in ["start", "length", "first", "store", "write", "target", "present", "success", "failure"] {
            assert!(is_in_scope(name), "{name}");
            assert!(!is_hidden_by_declaration(name), "{name}");
        }
        assert!(!is_in_scope("greet"));
        assert!(!is_in_scope("Print"));
    }

    /// The forms of Table 5 (Section 9.3) are reached through their types, as `view of T.fromparts`.
    #[test]
    fn type_properties_are_not_names_in_scope() {
        for name in ["fromparts", "size", "convert", "truncate"] {
            assert!(!is_in_scope(name), "{name}");
        }
    }

    #[test]
    fn no_name_is_listed_twice() {
        let mut names: Vec<&str> = [TYPES, BUILTINS, MEMBERS, FORMATTER_FUNCTIONS, CONSTANTS, INTERFACE_MEMBERS]
            .concat()
            .into_iter()
            .chain(PATTERN_VARIANTS.iter().copied())
            .chain([TARGET_MODULE])
            .collect();
        let count = names.len();
        names.sort_unstable();
        names.dedup();
        assert_eq!(names.len(), count);
    }
}
