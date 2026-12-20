//! Targets (Section 8.10) and the ones that stage 0 implements (decision 0004).

/**
    Every target identifier of the matrix of Chapter 11, with the correction of Section
    11.5, which `--target` accepts (Section 8.10).
*/
pub const ACCEPTED_TARGETS: [&str; 118] = [
    "aarch64-apple-darwin",
    "aarch64-apple-ios",
    "aarch64-apple-ios-macabi",
    "aarch64-apple-ios-sim",
    "aarch64-apple-tvos",
    "aarch64-apple-tvos-sim",
    "aarch64-apple-visionos",
    "aarch64-apple-visionos-sim",
    "aarch64-apple-watchos",
    "aarch64-apple-watchos-sim",
    "aarch64-linux-android",
    "aarch64-pc-windows-gnullvm",
    "aarch64-pc-windows-msvc",
    "aarch64-unknown-freebsd",
    "aarch64-unknown-linux-gnu",
    "aarch64-unknown-linux-musl",
    "aarch64-unknown-netbsd",
    "aarch64-unknown-none",
    "aarch64-unknown-none-softfloat",
    "aarch64-unknown-openbsd",
    "aarch64-unknown-uefi",
    "arm-linux-androideabi",
    "arm-unknown-linux-gnueabi",
    "arm-unknown-linux-gnueabihf",
    "arm-unknown-linux-musleabi",
    "arm-unknown-linux-musleabihf",
    "arm64_32-apple-watchos",
    "arm64e-apple-darwin",
    "arm64e-apple-ios",
    "arm64e-apple-tvos",
    "arm64ec-pc-windows-msvc",
    "armv5te-unknown-linux-gnueabi",
    "armv5te-unknown-linux-musleabi",
    "armv7-linux-androideabi",
    "armv7-unknown-linux-gnueabi",
    "armv7-unknown-linux-gnueabihf",
    "armv7-unknown-linux-musleabi",
    "armv7-unknown-linux-musleabihf",
    "bpfeb-unknown-none",
    "bpfel-unknown-none",
    "i586-unknown-linux-gnu",
    "i586-unknown-linux-musl",
    "i686-linux-android",
    "i686-pc-windows-gnu",
    "i686-pc-windows-gnullvm",
    "i686-pc-windows-msvc",
    "i686-unknown-linux-gnu",
    "i686-unknown-linux-musl",
    "i686-unknown-uefi",
    "loongarch64-unknown-linux-gnu",
    "loongarch64-unknown-linux-musl",
    "mips-unknown-linux-gnu",
    "mips-unknown-linux-musl",
    "mips64-unknown-linux-gnuabi64",
    "mips64-unknown-linux-muslabi64",
    "mips64el-unknown-linux-gnuabi64",
    "mips64el-unknown-linux-muslabi64",
    "mipsel-unknown-linux-gnu",
    "mipsel-unknown-linux-musl",
    "nvptx64-nvidia-cuda",
    "powerpc-unknown-linux-gnu",
    "powerpc-unknown-linux-musl",
    "powerpc64-unknown-linux-gnu",
    "powerpc64-unknown-linux-musl",
    "powerpc64le-unknown-linux-gnu",
    "powerpc64le-unknown-linux-musl",
    "riscv32i-unknown-none-elf",
    "riscv32im-unknown-none-elf",
    "riscv32imac-unknown-none-elf",
    "riscv32imafc-unknown-none-elf",
    "riscv32imc-unknown-none-elf",
    "riscv64-linux-android",
    "riscv64gc-unknown-linux-gnu",
    "riscv64gc-unknown-linux-musl",
    "riscv64gc-unknown-none-elf",
    "riscv64imac-unknown-none-elf",
    "s390x-unknown-linux-gnu",
    "s390x-unknown-linux-musl",
    "sparc64-unknown-linux-gnu",
    "thumbv6m-none-eabi",
    "thumbv7em-none-eabi",
    "thumbv7em-none-eabihf",
    "thumbv7m-none-eabi",
    "thumbv7neon-linux-androideabi",
    "thumbv7neon-unknown-linux-gnueabihf",
    "thumbv7neon-unknown-linux-musleabihf",
    "thumbv8m.base-none-eabi",
    "thumbv8m.main-none-eabi",
    "thumbv8m.main-none-eabihf",
    "wasm32-unknown-emscripten",
    "wasm32-unknown-unknown",
    "wasm32-wasip1",
    "wasm32-wasip1-threads",
    "wasm32-wasip2",
    "wasm32-wasip3",
    "wasm32v1-none",
    "wasm64-unknown-unknown",
    "x86_64-apple-darwin",
    "x86_64-apple-ios",
    "x86_64-apple-ios-macabi",
    "x86_64-apple-tvos",
    "x86_64-apple-watchos-sim",
    "x86_64-linux-android",
    "x86_64-pc-cygwin",
    "x86_64-pc-solaris",
    "x86_64-pc-windows-gnu",
    "x86_64-pc-windows-gnullvm",
    "x86_64-pc-windows-msvc",
    "x86_64-unknown-dragonfly",
    "x86_64-unknown-freebsd",
    "x86_64-unknown-illumos",
    "x86_64-unknown-linux-gnu",
    "x86_64-unknown-linux-musl",
    "x86_64-unknown-netbsd",
    "x86_64-unknown-none",
    "x86_64-unknown-openbsd",
    "x86_64-unknown-uefi",
    "x86_64h-apple-darwin",
];

/// How stage 0 links executables of a target.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Linker {
    /// `ld.lld` against the build machine's GNU system library (decision 0009).
    GnuLinux {
        dynamic_linker: &'static str,
        emulation: &'static str,
        start_objects: [&'static str; 2],
        end_object: &'static str,
    },
}

/// A target that stage 0 implements.
#[derive(Debug, PartialEq, Eq)]
pub struct Target {
    pub identifier: &'static str,
    /// The LLVM target triple (decision 0004).
    pub triple: &'static str,
    /// The data layout of LLVM 23.1.7 for the triple (decision 0004).
    pub data_layout: &'static str,
    pub linker: Linker,
    /// The extension of object files, which `modules` holds (erratum E28).
    pub object_extension: &'static str,
    /// The runtime support library in LLVM IR (decision 0007).
    pub runtime: &'static str,
    /// Directories searched, in order, for the system's start-up objects and libraries.
    pub library_directories: &'static [&'static str],
}

const LINUX_RUNTIME: &str = include_str!("../../../../libraries/runtime/linux.ll");

/// The targets that stage 0 implements, in the order of decision 0004.
pub const IMPLEMENTED_TARGETS: [Target; 1] = [Target {
    identifier: "x86_64-unknown-linux-gnu",
    triple: "x86_64-unknown-linux-gnu",
    data_layout: "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128",
    linker: Linker::GnuLinux {
        dynamic_linker: "/lib64/ld-linux-x86-64.so.2",
        emulation: "elf_x86_64",
        start_objects: ["crt1.o", "crti.o"],
        end_object: "crtn.o",
    },
    object_extension: ".o",
    runtime: LINUX_RUNTIME,
    library_directories: &["/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib"],
}];

/**
    The conventional extension of a target's executables (Section 8.2): .wasm on WebAssembly,
    .ptx for nvptx64-nvidia-cuda, .efi on UEFI, .exe on Windows, which the matrix of Chapter
    11 takes to include x86_64-pc-cygwin, .elf on the freestanding targets, whose system
    component is none, and nothing on every other target.
*/
pub fn executable_extension(identifier: &str) -> &'static str {
    let components: Vec<&str> = identifier.split('-').collect();
    let architecture = components.first().copied().unwrap_or("");
    if architecture.starts_with("wasm") {
        ".wasm"
    } else if architecture.starts_with("nvptx") {
        ".ptx"
    } else if components.contains(&"uefi") {
        ".efi"
    } else if components.contains(&"windows") || components.contains(&"cygwin") {
        ".exe"
    } else if components.contains(&"none") {
        ".elf"
    } else {
        ""
    }
}

/// What `--target` means for stage 0.
#[derive(Debug, PartialEq, Eq)]
pub enum Lookup {
    Implemented(&'static Target),
    /// A target of the matrix that stage 0 does not implement yet (decision 0010).
    NotImplemented,
    /// Not a target identifier at all: the command line is invalid (Section 8.8).
    Unknown,
}

pub fn lookup(identifier: &str) -> Lookup {
    if let Some(target) = IMPLEMENTED_TARGETS.iter().find(|target| target.identifier == identifier) {
        return Lookup::Implemented(target);
    }
    if ACCEPTED_TARGETS.contains(&identifier) { Lookup::NotImplemented } else { Lookup::Unknown }
}

/// The identifier of the machine stage 0 runs on, when it is a target of the matrix.
pub fn host_identifier() -> Option<&'static str> {
    if cfg!(all(target_arch = "x86_64", target_os = "linux", target_env = "gnu")) {
        Some("x86_64-unknown-linux-gnu")
    } else if cfg!(all(target_arch = "aarch64", target_os = "linux", target_env = "gnu")) {
        Some("aarch64-unknown-linux-gnu")
    } else if cfg!(all(target_arch = "aarch64", target_os = "macos")) {
        Some("aarch64-apple-darwin")
    } else if cfg!(all(target_arch = "x86_64", target_os = "windows", target_env = "msvc")) {
        Some("x86_64-pc-windows-msvc")
    } else {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_matrix_has_118_distinct_targets() {
        let mut sorted = ACCEPTED_TARGETS.to_vec();
        sorted.sort_unstable();
        sorted.dedup();
        assert_eq!(sorted.len(), 118);
        assert!(ACCEPTED_TARGETS.contains(&"armv7-unknown-linux-musleabihf"));
        assert!(!ACCEPTED_TARGETS.contains(&"armv7-unknown-linux-muslhfbihf"));
    }

    #[test]
    fn every_implemented_target_is_in_the_matrix() {
        for target in &IMPLEMENTED_TARGETS {
            assert!(ACCEPTED_TARGETS.contains(&target.identifier), "{}", target.identifier);
        }
    }

    #[test]
    fn executables_have_the_extensions_of_section_8_2() {
        for (identifier, extension) in [
            ("x86_64-unknown-linux-gnu", ""),
            ("aarch64-apple-darwin", ""),
            ("aarch64-linux-android", ""),
            ("x86_64-pc-windows-msvc", ".exe"),
            ("aarch64-pc-windows-gnullvm", ".exe"),
            ("x86_64-pc-cygwin", ".exe"),
            ("wasm32-wasip1", ".wasm"),
            ("wasm32v1-none", ".wasm"),
            ("x86_64-unknown-uefi", ".efi"),
            ("thumbv7em-none-eabihf", ".elf"),
            ("riscv32imac-unknown-none-elf", ".elf"),
            ("bpfel-unknown-none", ".elf"),
            ("nvptx64-nvidia-cuda", ".ptx"),
        ] {
            assert!(ACCEPTED_TARGETS.contains(&identifier), "{identifier}");
            assert_eq!(executable_extension(identifier), extension, "{identifier}");
        }
    }

    #[test]
    fn lookup_distinguishes_unknown_identifiers() {
        assert!(matches!(lookup("x86_64-unknown-linux-gnu"), Lookup::Implemented(_)));
        assert_eq!(lookup("thumbv7em-none-eabihf"), Lookup::NotImplemented);
        assert_eq!(lookup("x86_64-unknown-linux"), Lookup::Unknown);
    }
}
