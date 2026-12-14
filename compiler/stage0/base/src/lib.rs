/*!
    Pieces shared by every phase of the stage 0 compiler: source files and positions,
    diagnostics in the format of Section 8.13, and SHA-256.
*/

pub mod diagnostic;
pub mod sha256;
pub mod source;

/// The toolchain version that `huros --version` prints.
pub const TOOLCHAIN_VERSION: &str = "0.1.0";

/// The language version of Section 8.9 that this toolchain implements.
pub const LANGUAGE_VERSION: &str = "0.1";

/// The LLVM release that stage 0 drives (decision 0002).
pub const LLVM_RELEASE: &str = "23.1.7";
