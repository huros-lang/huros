//! Default symbol names (Section 7.5, errata E11 and E13).

use base::sha256;

/// How many hexadecimal digits of the identity's hash begin a default symbol name (erratum E11).
const HASH_PREFIX_DIGITS: usize = 16;

/// The identity of a package, as erratum E13 defines its text.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PackageIdentity {
    pub source: String,
    pub directory: String,
    pub line: String,
}

impl PackageIdentity {
    /// The identity of a single-file program (erratum E13).
    pub fn single_file_program() -> Self {
        Self { source: "path+.".into(), directory: String::new(), line: String::new() }
    }

    /// The three fields, each followed by one line feed.
    pub fn text(&self) -> String {
        format!("{}\n{}\n{}\n", self.source, self.directory, self.line)
    }

    /// The first 16 lowercase hexadecimal digits of the SHA-256 hash of the identity.
    pub fn hash_prefix(&self) -> String {
        let mut digits = sha256::hexadecimal(&sha256::digest(self.text().as_bytes()));
        digits.truncate(HASH_PREFIX_DIGITS);
        digits
    }
}

/**
    The default symbol name of a definition without type arguments: `_H` followed by the
    decimal length and bytes of each component (erratum E11).
*/
pub fn default_symbol(package: &PackageIdentity, module_path: &str, name: &str) -> String {
    let mut symbol = String::from("_H");
    for component in [package.hash_prefix().as_str(), module_path, name] {
        symbol.push_str(&component.len().to_string());
        symbol.push_str(component);
    }
    symbol
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_identity_text_of_a_single_file_program() {
        assert_eq!(PackageIdentity::single_file_program().text(), "path+.\n\n\n");
    }

    #[test]
    fn a_digit_always_follows_the_prefix() {
        let package = PackageIdentity::single_file_program();
        let symbol = default_symbol(&package, "hello", "main");
        let prefix = package.hash_prefix();
        assert_eq!(prefix.len(), HASH_PREFIX_DIGITS);
        assert!(prefix.bytes().all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte)));
        assert_eq!(symbol, format!("_H16{prefix}5hello4main"));
    }

    #[test]
    fn lengths_count_bytes_of_dotted_module_paths() {
        let package = PackageIdentity { source: "path+.".into(), directory: String::new(), line: "1".into() };
        let symbol = default_symbol(&package, "web.net.http", "get");
        assert!(symbol.ends_with("12web.net.http3get"), "{symbol}");
    }
}
