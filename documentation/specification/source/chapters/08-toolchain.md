# Toolchain {#toolchain}

## Commands {#commands}

The toolchain is one executable, `huros`, with a small set of commands. The commands that work on a package, `compile`, `run`, `test`, `check`, `document` and `clean`, take an optional **source**: a `.huros` file, or a directory containing a manifest. Without one, the current directory is used, and so it is for `fetch`, which works on the package in the current directory. `new` takes the name of the package to create, `format` the files and directories to rewrite, and `targets` and `languageserver` take no source.

- When the source is a directory with `huros.toml`, the command applies to that package.
- When the source is a file, the file is compiled as a single-module program that may import only the standard library. Its **source root** is the directory that contains it.

The **source root** of a package is the directory that contains its manifest.

| Command | Purpose |
|---|---|
| `huros new name [--library]` | Create a package directory with a manifest and `source/main.huros`, or `source/library.huros` with `--library`. |
| `huros compile [source]` | Compile ([Section 8.2](#tool-compile){.xref}). |
| `huros run [source] [-- arguments]` | Compile for the host and run the program with the given arguments. |
| `huros test [source]` | Compile and run tests and documentation examples ([Section 8.4](#tool-test){.xref}). |
| `huros check [source]` | Check without generating code, and write reports ([Section 8.5](#tool-check){.xref}). |
| `huros format [paths]` | Rewrite source files in the canonical layout. |
| `huros document [source]` | Generate reference pages from documentation ([Section 8.6](#tool-document){.xref}). |
| `huros fetch` | Resolve and download dependencies and write the lockfile ([Section 8.9](#dependencies){.xref}). |
| `huros targets` | List the supported targets and whether their support packages are installed. |
| `huros clean [source]` | Remove the `compiled` folder of the source root. |
| `huros languageserver` | Serve the Language Server Protocol on standard input and output, for editors. |

These options apply to every command.

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `--help` | none | | Print usage for the command. |
| `--version` | none | | Print the toolchain version and the LLVM release it contains. |
| `--jobs` | a number | the number of processors | Maximum parallel jobs. |
| `--offline` | none | off | Never use the network; use only the cache and the `vendor` folder. |
| `--locked` | none | off | Fail if the lockfile is missing or would change. |
| `--color` | `auto`, `always` or `never` | `auto` | Colour in diagnostics. |
| `--quiet` | none | off | Print only errors. |

## huros compile {#tool-compile}

```text
huros compile [source] [--output directory] [--target identifier]... [--profile name]
              [--emit kind]... [--report kind]... [--cpu name]
```

`huros compile` compiles the package or file and writes its artefacts. **With no `--output` option, the artefacts are written to a folder named `compiled` in the source root**, which is created if it does not exist. Inside the output folder, each target and profile has its own directory:

```tree
compiled/
    x86_64-unknown-linux-gnu/
        debug/
            greeter                 the executable
            modules/                object and interface files, one pair per module
            reports/                reports requested with --report
        release/
            greeter
    aarch64-unknown-none/
        release/
            greeter.elf
```

Executables are named after the package (after the file for a single-file program), with the conventional extension of the target: `.exe` on Windows, `.wasm` on WebAssembly, `.efi` on UEFI and `.elf` on freestanding targets. For `nvptx64-nvidia-cuda` the executable kind is a PTX text file with the extension `.ptx`, which a host program embeds with `embedfile` ([Section 9.20](#library-gpu){.xref}).

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `--output` | a directory | `compiled` in the source root | Where artefacts are written. |
| `--target` | a target identifier | `build.targets` from the manifest, else the host | Target to compile for. May be repeated. |
| `--profile` | a profile name | `debug` | Build profile ([Section 7.6](#optimization){.xref}). |
| `--emit` | `executable`, `library`, `object`, `assembly`, `llvm` or `interface` | `executable` for executable packages, `library` for libraries | Kinds of output. May be repeated. A `library` is a static archive named after the package, `NAME.lib` on Windows and `libNAME.a` elsewhere, holding the object files of every module, and the interface files beside it; its symbols are those of exported declarations and of functions with `pragma linkname`. |
| `--report` | `checks`, `unchecked`, `layout` or `timings` | none | Writes the named report to the `reports` directory. May be repeated. |
| `--cpu` | a processor name, such as `x86-64-v3` or `cortex-m4` | the target's baseline | Processor model to optimize for and whose features may be used. The default keeps the program runnable on every processor of the target. |

```console
huros compile
huros compile source/main.huros --output build
huros compile --target aarch64-unknown-linux-musl --profile release
huros compile --target thumbv7em-none-eabihf --profile small --emit executable --emit assembly
huros compile --report checks --report unchecked
```

## huros run {#tool-run}

`huros run` compiles for the host target and runs the executable with the arguments that follow `--`, and returns the program's exit status. Its options are those of `huros compile` that apply to one host build.

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `--output` | a directory | `compiled` in the source root | Where artefacts are written. |
| `--profile` | a profile name | `debug` | Build profile. |
| `--report` | `checks`, `unchecked`, `layout` or `timings` | none | Writes the named report to the `reports` directory. May be repeated. |
| `--cpu` | a processor name | the host's baseline | Processor model to optimize for. |

```console
huros run -- --port 8080
huros run --profile release examples/server.huros -- --verbose
```

## huros test {#tool-test}

`huros test` compiles the package with its tests, which are functions marked `pragma test`, together with the examples of its documentation, and runs them. On hosted targets each test runs in its own process, so a trap fails one test and the others still run. A test passes when it returns normally, or, if it declares `fails`, when it returns without failure. A documentation example passes when it compiles, runs without a trap, and prints exactly its `output` field when it has one. Tests and examples run with an empty standard input that is already at its end, so code that reads standard input sees its end at once. For a target other than the host, each test executable is run by the target's **runner**: a command line from the `runners` table of the manifest, or else the default that the target's support package records, such as `qemu-riscv64 {executable}` for a RISC-V Linux target or a QEMU system emulator command line for the reference board of a freestanding target. On a freestanding target, every test runs in the freestanding harness of [Section 9.5](#library-conventions){.xref}, linked with the support package's start-up code and linker script, and so does every documentation example labelled as run in that harness; for a test, the harness's `example` calls the test function and then reports `passed`. Other documentation examples may use the hosted layer, such as `print`, so they are compiled and run only when the package is tested on a hosted target. The runner shows what the program writes to the board's serial port. A test passes when that output equals the expected output, which is `passed` for a test, and the runner then stops the emulator; it fails when the emulator stops first, when the output differs, or after a time limit of 60 seconds. A trap makes the trap handler report the trap's message, so the output differs and the test fails. On the WebAssembly targets without a system the runner is Node, which calls the harness's entry function and prints what the harness passes to its imported `report`; on UEFI targets the runner shows the firmware's console; BPF tests follow the model of [Section 6.12](#hardware){.xref}, and their documentation examples are compiled but not run.

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `--filter` | text | none | Run only tests whose qualified name contains the text. |
| `--target` | a target identifier | the host | Run the tests with the target's runner. |
| `--profile` | a profile name | `debug` | Build profile. |
| `--documentation` | `on` or `off` | `on` | Include documentation examples. |

```huros
import strings
import testing

pragma test
function parsesnumbers()
    testing.expectequal(must strings.parseinteger("42"), 42)
```

```console
huros test
huros test --filter parsesnumbers --documentation off
huros test --target thumbv7em-none-eabihf --profile small
```

## huros check {#tool-check}

`huros check` runs every phase up to and including the flow checks and stops before code generation. It is what editors and the CI lint step use.

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `--report` | `checks`, `unchecked`, `layout` or `timings` | none | Writes the named report to standard output. May be repeated. |
| `--target` | a target identifier | `build.targets` from the manifest, else the host | Target whose configuration conditions, widths and layouts are checked. May be repeated. |

| Report | Contents |
|---|---|
| `checks` | Every residual run-time check: location, kind (`bounds`, `overflow`, `division`, `shift`, `slice`, `region`, `stack` or `must`) and the fact that would have discharged it. |
| `unchecked` | Every unchecked block, unchecked function, foreign declaration and assumption pragma in the package and its dependencies, and every replaced linker script or start-up code. The report is UTF-8 text with one line per item, ordered by package, file path and line. A line gives, separated by tab characters: the package; its version, which is the selected release, or the full commit hash for a dependency selected by tag, branch or commit; the file path relative to the package root; the line number; the kind of item; the content hash of the whole package ([Section 8.11](#dependencies){.xref}), which for a git dependency is the hash that the lockfile records; and the reason or `safety` text. In every field a backslash is written `\\`, a tab `\t` and a line feed `\n`, so a line can always be split back into its fields. The `audit` value of a dependency is the SHA-256 hash of that dependency's lines, each ended by one line feed ([Section 8.9](#dependencies){.xref}). |
| `layout` | The size, alignment and field offsets of every type, for each target compiled. |
| `timings` | Time spent in each compiler phase. |

```console
huros check --report checks
huros check --target aarch64-unknown-none --report unchecked --report layout
```

In a package named `example` whose `increases.huros` holds the rejected function of [Section 5.12](#example-forbid){.xref} without its `pragma checks forbid` line, so that its checks are residual instead of errors, and whose `parse.huros` has one more residual check, the first command prints:

```output
increases.huros line 4 column 12: bounds check; needed index + 1 < values.length
increases.huros line 5 column 13: overflow check on count + 1; no upper bound on count
parse.huros line 41 column 20: overflow check on count + width; no bound on width
3 residual checks in package example
```

## huros format and huros document {#tool-document}

`huros format` rewrites files in the canonical layout: four-space indentation, one space around binary operators, no space inside brackets, one blank line between declarations, and imports sorted. Its paths are files or directories, and default to the `source` directory of the package.

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `--check` | none | off | Report the files that would change and exit with status 1, without rewriting them. |
| `--canonical` | none | off | Also replace aliases with their canonical words ([Section 2.8](#aliases){.xref}). |

```console
huros format
huros format source/net --check
huros format --canonical
```

`huros document` writes static web pages describing every exported declaration of the package: its signature, its documentation fields, its examples with their outputs, and links between declarations.

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `--output` | a directory | `documentation` in the `compiled` folder of the source root | Where the pages are written. |

```console
huros document
huros document --output site/reference
```

## Other commands {#tool-other}

`huros new` creates a package directory named after its argument, with a manifest whose name field is that name.

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `--library` | none | off | Create a library with `source/library.huros` instead of an executable with `source/main.huros`. |

```console
huros new greeter
huros new textformat --library
```

`huros fetch` resolves and downloads the dependencies and writes the lockfile ([Section 8.11](#lockfile){.xref}).

| Option | Argument | Default | Meaning |
|---|---|---|---|
| `--vendor` | none | off | Also copy every dependency into `vendor/NAME-SELECTION/` in the source root ([Section 8.11](#dependencies){.xref}). |
| `--update` | a dependency name, optional | none | Without a name, resolve every branch dependency again and report newer releases; with a name, raise that dependency's request to its newest release. |

```console
huros fetch
huros fetch --vendor
huros fetch --update textformat
```

`huros clean`, `huros targets` and `huros languageserver` have no options of their own beyond those of [Section 8.1](#commands){.xref}. `huros targets` prints one line per supported target with its identifier, whether it is hosted or freestanding, and whether its support package is installed. `huros languageserver` is started by editor integrations rather than by hand.

```console
huros clean
huros targets
huros languageserver
```

## Exit status {#exit-status}

| Status | Meaning |
|---|---|
| 0 | Success. |
| 1 | The program has errors, a test failed, or `format --check` found differences. |
| 2 | The command line is invalid. |
| 3 | A dependency could not be resolved, fetched or verified. |
| 4 | An internal compiler error; the message identifies the compiler version and phase. |

`huros run` returns the status of the program it ran instead.

## The project manifest {#manifest}

A package is described by a **[manifest]{.ix}** named `huros.toml` in its source root, written in TOML version 1.0. Only the `package` table is required, and only two of its fields. The example shows every field.

```toml
# Identity of the package.
[package]
name = "greeter"                    # required: an identifier
version = "1.2.0"                   # required: MAJOR.MINOR.PATCH
kind = "executable"                 # "executable" (default) or "library"
huros = "0.1"                       # language version the sources are written for
private = ["greeter.internal"]      # modules other packages may not import

# Each dependency is a git repository plus one way to choose a revision,
# or a local path.
[dependencies]
textformat = { git = "https://example.org/huros/textformat.git", version = "2.1" }
logging = { git = "https://example.org/huros/logging.git", tag = "v0.4.2" }
devicetree = { git = "ssh://git@example.org/firmware/devicetree.git", branch = "main" }
shared = { path = "../shared" }

# A dependency can also be written as its own table.
[dependencies.vectors]
git = "https://example.org/huros/vectors.git"
commit = "4f1c2a9e0d3b7c6a5f8e1d2c3b4a59687f6e5d4c"
# hash of the reviewed unchecked report of this dependency
audit = "sha256:3c9a0f5e1b7d2c8a4e6f0b9d1c3a5e7f9b2d4c6e8a0f1b3d5c7e9a2b4d6f8e0c"

[dependencies.codecs]
git = "https://example.org/huros/tools.git"
version = "1.0"
directory = "codecs"                # the package is in this subdirectory
unchecked = "deny"                  # fail if the package contains unchecked code

# Build settings. Every field has a default.
[build]
unchecked = "allow"                 # "allow" or "deny" unchecked code in this package
resultregion = 8388608              # bytes for the main thread's result region; 0 disables it
threadregion = 1048576              # bytes for the result region of each other thread
linkerscript = "boards/board.ld"    # freestanding targets: memory map of the board
startup = "default"                 # freestanding targets: "default" or "none"
trapstack = 1024                    # freestanding targets: bytes of the trap stack
compiletimelimit = 100000000        # operations allowed in one compile-time evaluation
targets = ["x86_64-unknown-linux-gnu", "aarch64-unknown-linux-musl"]

# Commands that run test executables of other targets; {executable} is the file.
[runners]
"riscv64gc-unknown-linux-gnu" = "qemu-riscv64 {executable}"

# A profile table changes a built-in profile or defines a new one, which starts from release.
[profile.release]
optimize = "speed"                  # "none", "speed" or "size"
debuginfo = "lines"                 # "none", "lines" or "full"
lto = "thin"                        # "off", "thin" or "full"
```

| Field | Type | Default | Required | Meaning |
|---|---|---|---|---|
| `package.name` | string, an identifier | | yes | The package name; the first word of its module paths. |
| `package.version` | string | | yes | The package version, three numbers separated by dots. |
| `package.kind` | `"executable"` or `"library"` | `"executable"` | no | An executable has `main` in `source/main.huros` or, when freestanding, an entry function; a library has `source/library.huros`. |
| `package.huros` | string | `"0.1"` | no | The language version. |
| `package.private` | array of module paths | empty | no | Modules that other packages cannot import. |
| `dependencies.NAME` | table | | no | A dependency, imported under NAME. |
| `dependencies.NAME.git` | string, a git address | | one of `git` or `path` | Any repository address that git accepts: an `https`, `http`, `ssh`, `git` or `file` URL, or the form `user@host:path`. |
| `dependencies.NAME.version` | string | | with `git`, exactly one of `version`, `tag`, `branch`, `commit` | Minimum version within its compatibility line ([Section 8.9](#dependencies){.xref}). |
| `dependencies.NAME.tag` | string | | as above | An exact tag. |
| `dependencies.NAME.branch` | string | | as above | The current head of a branch, pinned in the lockfile. |
| `dependencies.NAME.commit` | string, a full commit hash | | as above | An exact commit. |
| `dependencies.NAME.path` | string | | one of `git` or `path` | A local directory, relative to the source root. |
| `dependencies.NAME.directory` | string | the repository root | no | Subdirectory of the repository that holds the package. |
| `dependencies.NAME.unchecked` | `"allow"` or `"deny"` | `"allow"` | no | `"deny"` fails the build if the dependency contains unchecked code. |
| `dependencies.NAME.audit` | string, `"sha256:"` and a hash | none | no | Fails the build if the dependency's unchecked report differs from the audited one. |
| `build.unchecked` | `"allow"` or `"deny"` | `"allow"` | no | Whether this package may contain unchecked code. |
| `build.resultregion` | integer | 8388608 on hosted targets, 0 on freestanding targets | no | Result region size of the main thread, in bytes; GPU kernel modules have no region ([Section 6.12](#hardware){.xref}). |
| `build.threadregion` | integer | 1048576 | no | Result region size of each thread created by the `threads` module, in bytes. |
| `build.linkerscript` | string, a path | the reference board's script from the target support package | no | Linker script for freestanding targets, relative to the source root ([Section 6.12](#hardware){.xref}). |
| `build.startup` | `"default"` or `"none"` | `"default"` | no | Whether freestanding executables link the support package's start-up code and vector table. `"none"`, like a `build.linkerscript` of the package's own, is listed in the audit report ([Section 5.11](#unchecked){.xref}). |
| `build.trapstack` | integer | 1024 | no | Size of the trap stack of freestanding targets, in bytes ([Section 6.13](#traps){.xref}). |
| `build.compiletimelimit` | integer | 100000000 | no | Operation limit for compile-time evaluation. |
| `build.targets` | array of target identifiers | the host | no | Targets compiled when `--target` is not given. |
| `runners.TARGET` | string, a command line | the target support package's runner | no | Command that runs a test executable of TARGET; `{executable}` is replaced by its path. |
| `profile.NAME.optimize` | `"none"`, `"speed"` or `"size"` | per profile | no | Optimization goal. A profile that the manifest defines takes every setting it does not give from `release`. |
| `profile.NAME.debuginfo` | `"none"`, `"lines"` or `"full"` | per profile | no | Debug information. |
| `profile.NAME.lto` | `"off"`, `"thin"` or `"full"` | per profile | no | Link-time optimization. |

An unknown field is error `H1002`, so a misspelt setting is never ignored. A manifest that is not valid TOML is error `H1001`.

## Targets and their names {#target-names}

A **target identifier** names the processor architecture, the vendor, the system and the environment of a compilation target, joined by hyphens: `architecture-vendor-system-environment`. The vendor is omitted for Android (`aarch64-linux-android`), for the WASI targets, whose system is the WASI version (`wasm32-wasip1`, with the environment `threads` in `wasm32-wasip1-threads`), for `wasm32v1-none`, and for the freestanding Thumb targets (`thumbv7em-none-eabihf`). The environment is omitted for a system's default environment: when the system has only one (`aarch64-apple-darwin`), for the hard-float default of `aarch64-unknown-none` against `aarch64-unknown-none-softfloat`, and for an Apple device against its simulator (`sim`) and Mac Catalyst (`macabi`) environments. On x86-64, where the Apple mobile systems exist only as simulators, the default environment is the simulator, so `x86_64-apple-ios` and `x86_64-apple-tvos` are simulator targets; `x86_64-apple-watchos-sim` keeps the environment written out, as its registered name does. Identifiers are matched exactly; `huros targets` lists all accepted identifiers.

| Component | Values used by the supported targets |
|---|---|
| Architecture | `x86_64`, `x86_64h` (x86-64 with a Haswell baseline), `i586`, `i686`, `aarch64`, `arm64e` (with pointer authentication), `arm64_32` (64-bit instructions, 32-bit addresses), `arm64ec` (Arm code compatible with x86-64 code), `arm`, `armv5te`, `armv7`, `thumbv6m`, `thumbv7m`, `thumbv7em`, `thumbv7neon`, `thumbv8m.base`, `thumbv8m.main`, `riscv32i`, `riscv32im`, `riscv32imc`, `riscv32imac`, `riscv32imafc`, `riscv64imac`, `riscv64gc`, `riscv64`, `powerpc`, `powerpc64`, `powerpc64le`, `s390x`, `loongarch64`, `mips`, `mipsel`, `mips64`, `mips64el`, `sparc64`, `wasm32`, `wasm32v1` (WebAssembly 1.0 features only), `wasm64`, `bpfel`, `bpfeb`, `nvptx64` |
| Vendor | `unknown`, `pc`, `apple`, `nvidia` |
| System | `linux`, `windows`, `darwin` (macOS), `ios`, `tvos`, `watchos`, `visionos`, `freebsd`, `netbsd`, `openbsd`, `dragonfly`, `illumos`, `solaris`, `cygwin`, `wasip1`, `wasip2`, `wasip3`, `emscripten`, `uefi`, `cuda`, `none`, and `unknown` for WebAssembly without a system |
| Environment | `gnu`, `gnueabi`, `gnueabihf`, `gnuabi64`, `musl`, `musleabi`, `musleabihf`, `muslabi64`, `msvc`, `gnullvm`, `android`, `androideabi`, `eabi`, `eabihf`, `elf`, `softfloat`, `sim` (simulator), `macabi` (Mac Catalyst), `threads` |

Each target fixes the address width, byte order, whether it is **hosted** (it has an operating system: every Linux, Android, Windows, Apple, BSD, illumos, Solaris, Cygwin, WASI and Emscripten target) or **freestanding** (every `none`, `uefi`, `cuda` and `wasm32-unknown-unknown`, `wasm64-unknown-unknown` and `wasm32v1-none` target), its baseline processor features, the LLVM target it maps to, its linker and its system libraries. The `target` module exposes these properties to programs ([Section 9.28](#library-target){.xref}).

## Dependencies {#dependencies}

A dependency is a **[package]{.ix}** in a git repository on any host, or in a local directory. Nothing beyond a valid manifest and valid sources is required of it: there is no central registry, no account and no publication step. (G6)

**Revisions.** A dependency selects its revision in exactly one way.

- `version = "2.1"` accepts any tagged release of the same compatibility line at or above 2.1.0. A release is a tag of the form `v2.4.0` or `2.4.0`. The compatibility line of a version with a non-zero major number is its major number; for major version 0, it is the major and minor number, so `0.3` and `0.4` are different lines. Pre-release tags are considered only when requested exactly with `tag`.
- `tag = "v0.4.2"` selects that tag.
- `branch = "main"` selects the branch head at the time of resolution; the lockfile records the commit, so later builds use the same commit until the dependency is updated.
- `commit = "..."` selects that commit.

**Resolution.** Resolution reads the manifests of dependencies at their selected revisions, recursively, and selects one version for each repository and compatibility line: the **lowest release at or above the highest minimum version** requested anywhere in the graph, so a minimum that is not itself a release selects the next release above it. The lockfile records that highest minimum as `requested`. This selection needs no search and no backtracking, gives the same result on every machine, and never moves to a newer release unless a manifest asks for it. Two compatibility lines of one repository may both appear in a program, under different dependency names. A tag, branch or commit in the root manifest overrides every version request for that repository; a pin in a non-root package is accepted only if no other package requests the same repository (`H1004`). A cycle among packages is error `H0204`.

**Identity.** A package is identified by its repository address, written as a URL with scheme and host in lowercase and a trailing `.git` removed, so that `user@host:path` is identified as `ssh://user@host/path`, together with its directory within the repository and its compatibility line. Integrity does not depend on the transport: the content hash in the lockfile is checked on every fetch, so an address over `http` or `git` is trusted only on the first fetch, before the lockfile records its hash.

**Integrity.** For every package fetched from a git repository, the lockfile records the commit and the package's content hash. Every fetch, and every build from a vendored copy, recomputes the hash; a mismatch is error `H1005` and nothing is built. The content hash, not the commit hash alone, is the integrity check, so the guarantee does not depend on the hash algorithm the git host uses.

**Content hash.** The **[content hash]{.ix}** of a package is `sha256:` followed by the 64 lowercase hexadecimal digits of the SHA-256 hash of one byte string built from the package's files.

- For a git dependency, the files are the regular files of the selected commit's tree below the package's directory, with the bytes git stores for them, before any conversion of line endings or other filter. For the root package, a path dependency and a vendored copy, they are the regular files below the package's directory on disk, so a checkout that converts line endings changes the root package's hash, though never the hash that its dependents compute from the commit.
- Each file is named by its path relative to the package's directory, in UTF-8, with `/` between components, and the files are taken in the order of these paths, compared byte by byte.
- For each file, the string holds its path, a zero byte, its size in bytes as an eight-byte unsigned integer in little-endian order, and its bytes.
- Every directory named `.git`, and the directories `compiled` and `vendor` directly in the package's directory, are left out, and so are git submodules, which are never fetched. The mode of a file is not part of the hash, because no file of a package is ever executed (see below).
- A package that contains a symbolic link, or a path that is not valid UTF-8, is error `H1008`, since neither could be hashed in the same way on every system.

For a package whose only files are `huros.toml`, with the three lines `[package]`, `name = "hello"` and `version = "1.0.0"`, and `source/main.huros`, with the line `function main()` and a line that indents `print("hello")` by four spaces, every line ended by a line feed, the files are 43 and 35 bytes long, the string is 123 bytes long, and the content hash is:

```text
sha256:8f46a10da0417f288605f7d9b22dd26adb55fe21d0f121adac2dcb060bbcb44f
```

**Cache, offline and vendored operation.** Fetched repositories are kept in a per-user cache, `HUROS_CACHE` or a `huros` directory in the user's cache directory, keyed by URL and content hash. With `--offline`, only the cache and the `vendor` folder are used, and a missing package is error `H1006`. `huros fetch --vendor` copies every dependency into `vendor/NAME-SELECTION/` in the source root, where SELECTION is the selected release for a version request, the tag for a tag, and the first twelve hexadecimal digits of the commit for a branch or commit; a dependency in a local directory is not copied, since it is already part of the source tree or the machine. It also writes `vendor/.gitattributes` with the line `* -text -filter -ident -working-tree-encoding`, which turns off every conversion that git can apply when it stores or checks out the vendored files, so their content hashes are the same on every system. When the folder exists, builds use it, verify it against the lockfile, and never access the network.

**No code at fetch or build time.** Fetching and compiling never run code from a dependency: there are no build scripts, compile-time evaluation cannot perform input or output beyond `embedfile` within the package, and git submodules are not fetched. Credentials for private repositories come from the user's git configuration.

## The lockfile {#lockfile}

`huros fetch`, and any command that has to resolve dependencies, writes `huros.lock` in the source root. It is TOML and is meant to be committed with the sources. It records, for every package in the dependency graph other than the root package, the revision that resolution selected and the content hash that every fetch verifies; which packages depend on which is not recorded, because it follows from the manifests at those revisions, which the content hashes cover.

```lock
# Written by huros fetch. Edit the manifest instead of this file.
version = 1

[[package]]
name = "logging"
source = "git+https://example.org/huros/logging"
line = "0.4"
tag = "v0.4.2"
commit = "7c3e9a1f5b2d8c4e6a0f3b5d7e9c1a2b4d6f8e0a"
content = "sha256:a1c3e5f7092b4d6f8a0c2e4f6b8d0a2c4e6f8b0d2a4c6e8f0b2d4a6c8e0f2b4d"

[[package]]
name = "textformat"
source = "git+https://example.org/huros/textformat"
line = "2"
requested = "2.1"
selected = "2.1.0"
commit = "9b8e1f0c2d4a6b8c0e2f4a6c8e0b2d4f6a8c0e2f"
content = "sha256:5d1e0c2b6f0a9e8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f1e0d9c8b7a6f5e4d"

[[package]]
name = "codecs"
source = "git+https://example.org/huros/tools"
directory = "codecs"
line = "1"
requested = "1.0"
selected = "1.0.3"
commit = "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d"
content = "sha256:0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0"

[[package]]
name = "vectors"
source = "git+https://example.org/huros/vectors"
line = "1"
commit = "4f1c2a9e0d3b7c6a5f8e1d2c3b4a59687f6e5d4c"
content = "sha256:e2d4f6a8c0b1d3f5a7c9e0b2d4f6a8c1e3b5d7f9a0c2e4b6d8f1a3c5e7b9d0f2"

[[package]]
name = "devicetree"
source = "git+ssh://git@example.org/firmware/devicetree"
line = "3"
branch = "main"
commit = "2e4a6c8e0f1b3d5f7a9c2e4b6d8f0a1c3e5b7d9f"
content = "sha256:6b8d0f2a4c6e8b1d3f5a7c9e2b4d6f8a0c3e5b7d9f1a2c4e6b8d0f3a5c7e9b1d"

[[package]]
name = "shared"
source = "path+../shared"
line = "0.3"
```

| Field | Type | Present | Meaning |
|---|---|---|---|
| `version` | integer | always | The format of the file; this specification defines format 1. |
| `package` | array of tables | when the root package has dependencies | One table for every package in the graph other than the root package. |
| `package.name` | string | always | The package's own name, `package.name` in its manifest. It helps readers and does not identify the package. |
| `package.source` | string | always | `git+` followed by the repository address in the form that identifies the package ([Section 8.11](#dependencies){.xref}), or `path+` followed by the path of a local package relative to the root package's source root, with `/` between components. |
| `package.directory` | string | when a git package is not at the root of its repository | The package's directory within the repository, with `/` between components. |
| `package.line` | string | always | The compatibility line of the version in the package's manifest at the selected revision. |
| `package.requested` | string | for a version request | The highest minimum version requested anywhere in the graph. |
| `package.selected` | string | for a version request | The selected release. |
| `package.tag` | string | for a tag | The tag. |
| `package.branch` | string | for a branch | The branch whose head was resolved. |
| `package.commit` | string | for a git package | The full hash of the selected commit. |
| `package.content` | string | for a git package | The content hash of the package at that commit ([Section 8.11](#dependencies){.xref}). |

`source`, `directory` and `line` together are the package's identity, so no two entries agree in all three. A git package selected by a commit has none of `requested`, `selected`, `tag` and `branch`, and a package in a local directory has only `name`, `source` and `line`: its files are part of the developer's tree, are never fetched, and so have nothing to verify.

The file has one canonical text, so every conforming tool writes the same bytes for the same graph: the comment line and `version = 1` as in the example, then the package tables ordered by `source`, then `directory`, with an absent directory first, then `line`, each compared byte by byte. Each table follows a blank line and writes its fields in the order of the table above, one per line, as `key = value` with TOML basic strings, and every line ends with a line feed.

When the lockfile exists and agrees with the manifests, commands use it as is. When a manifest adds, removes or changes a dependency, only the affected part of the graph is resolved again and the lockfile is updated, unless `--locked` is given, in which case the command fails with `H1007`. `huros fetch --update` resolves every branch dependency again and reports newer releases available in each compatibility line; `huros fetch --update NAME` raises the manifest request of NAME to the newest release in its line and resolves again.

## Diagnostic catalogue {#diagnostic-catalogue}

Every code that this specification assigns is listed below. Codes beginning with `H` are errors and codes beginning with `W` are warnings; codes not listed are unassigned.

| Code | Meaning |
|---|---|
| `H0001` | A carriage return that is not followed by a line feed. |
| `H0002` | A tab character in indentation. |
| `H0003` | A block indented by an amount other than four spaces. |
| `H0004` | A comment or documentation block with an empty body, a trailing `comment` without text, or a multi-line comment that starts inside brackets. |
| `H0005` | A line whose indentation matches no enclosing block. |
| `H0010` | A malformed numeric literal, including a decimal literal with a leading zero. |
| `H0011` | A character that is not allowed outside string literals, comments and documentation. |
| `H0013` | An interpolation hole that is not closed on its line. |
| `H0014` | A string literal that is not closed on its line. |
| `H0015` | A closing brace in a string literal without an opening brace. |
| `H0016` | A control character in a string literal. |
| `H0017` | An unknown or malformed escape sequence. |
| `H0018` | An empty interpolation hole. |
| `H0019` | A malformed format specification or an unknown format word. |
| `H0020` | Documentation that is not followed by a declaration it can attach to. |
| `H0021` | A closing bracket without an opening bracket. |
| `H0022` | A continuation line that is not indented more than the first line of its logical line. |
| `H0023` | A file that ends inside a bracket or after a continuation operator. |
| `H0024` | A documentation `parameter` field that names no parameter of the declaration. |
| `H0101` | An unexpected token; a construct, pragma or import in a position the grammar does not allow; an unknown pragma; or an invalid pragma argument. |
| `H0102` | `and` and `or` mixed without parentheses. |
| `H0103` | A chained comparison. |
| `H0104` | Arithmetic and bitwise operators, or two different bitwise operators, mixed without parentheses. |
| `H0201` | An unknown name, or a top-level name in a pattern that is not a variant. |
| `H0203` | A name or module that is not visible from here. |
| `H0204` | A cycle between packages. |
| `H0205` | A duplicate declaration. |
| `H0206` | A package name equal to a standard library module, or a dependency name equal to a standard library module or the package's own name. |
| `H0207` | A module, function or type that is not available on the compilation target. |
| `H0301` | A type mismatch, including a reinterpretation between types of different sizes or with fields hidden from the caller, and an exclusive type argument for a type parameter that is the type of a parameter in `read` mode, written with `read` or without a mode. |
| `H0302` | A conversion `T(x)` that is not exact for every value. |
| `H0303` | A function in a recursive cycle without a stated result type. |
| `H0304` | An exported function, interface member or foreign function that returns a value without a stated result type, or an exported constant without a type. |
| `H0305` | A `match` that does not cover every value. |
| `H0306` | A failure that is not handled. |
| `H0307` | A value that is not used. |
| `H0308` | An interface that is not satisfied, or satisfied ambiguously. |
| `H0309` | A literal outside the range of its type. |
| `H0310` | A type that cannot be inferred. |
| `H0311` | A format word that does not apply to the type, or two conflicting format words. |
| `H0312` | Integer vector `+`, `-`, `*` or negation outside `wrapping` or `saturating`, `/` on an integer vector, or `%` on any vector. |
| `H0313` | A feature name that the compilation target does not define. |
| `H0314` | A module-level constant or compile-time result whose type has interior mutability or contains an exclusive value. |
| `H0315` | A compile-time argument outside the range the function allows. |
| `H0316` | An expression that cannot be evaluated at compile time where that is required. |
| `H0317` | A compile-time evaluation that exceeds its operation limit. |
| `H0318` | A trap during compile-time evaluation. |
| `H0320` | A structure or enumeration that contains itself by value. |
| `H0321` | A module-level constant whose value depends on itself. |
| `H0322` | A field type that the `bits`, `overlay` or `packed` layout does not allow, including an overlay field type that contains a type parameter and a packed field with alignment above 1 whose type needs a cleanup function, or unused bits of a `bits` structure that are not declared. |
| `H0323` | An entry function whose signature is not the one its target requires, a `main` with parameters or a result type other than `nothing`, or a trap handler whose signature differs from `function never name(diagnostics.trapinfo information)`. |
| `H0324` | A parameter default that is not a compile-time constant, or a parameter with a default before one without. |
| `H0325` | A function without a body outside an interface or a `foreign` declaration. |
| `H0326` | A second `create` function for one type, or a call of `create` other than through a type call. |
| `H0327` | `dynamic of I` or `editdynamic of I` for an interface that cannot be used dynamically. |
| `H0328` | A function whose result type is not `nothing` and whose end is reachable, or a function whose result type is `never` that contains `return`. |
| `H0329` | A deferred statement that leaves itself through `return`, `fail`, `try`, an exiting `else` fallback, or a `break` or `continue` of an outer loop. |
| `H0330` | A cleanup function declared `unchecked function`. |
| `H0401` | A read or move of a place that is empty because its value was moved. |
| `H0402` | An access that conflicts with a live read loan. |
| `H0403` | An access that conflicts with a live edit loan. |
| `H0404` | Overlapping arguments of one call where one is passed in `edit` mode or re-lent. |
| `H0405` | A place destroyed while a loan of it is live. |
| `H0406` | A place moved while a loan of it is live. |
| `H0407` | A returned value that depends on a local. |
| `H0408` | A value in the result region that would outlive its owner, by reaching a place rooted in a parameter, a captured variable or a local outside the loop body that created it, or by being returned or reported from a function with `pragma region`; an allocation when the region is disabled, in GPU kernel code or in a BPF program; or, in handler code, an allocation or a call through a function value or a `dynamic` value. |
| `H0409` | An assignment or edit loan of a place that is not mutable. |
| `H0410` | A value moved in an earlier loop iteration and not assigned again. |
| `H0411` | A move out of an element, or out of a field of a value whose type has a cleanup function. |
| `H0412` | A loan of a field of a `bits` structure, or of a field with alignment above 1 of a `packed` structure. |
| `H0413` | A missing `move` marker, including a named place of a type that is not copyable used as the receiver of a function whose first parameter is in `take` mode. |
| `H0414` | A missing `edit` marker, other than for the receiver of a method call. |
| `H0415` | A returned value or error not covered by the `from` clause, or a fresh value returned from a function that has one. |
| `H0416` | A value that depends on a loan of a local, or on the loan of a parameter, stored into a place rooted in a parameter or a captured variable. |
| `H0417` | A module-level variable of an anchored type. |
| `H0418` | A callable used with more access than its call capability allows: a consuming closure called without ownership or coerced to an erased function type, a closure given for a bound that asks for more than its capability, a generic body that calls or passes a callable beyond its bound, or a closure that owns a value with a cleanup function returned as an erased value. |
| `H0419` | A move out of a module-level constant. |
| `H0420` | A `from p.f` clause naming a field that gives mutable access or holds an exclusive value. |
| `H0421` | A move out of a place the function does not own: through a loan, which includes `read` and `edit` parameters and variables captured by a loan, or through a view or an editview. |
| `H0501` | A read before assignment. |
| `H0502` | A constant assigned more than once. |
| `H0601` | A type that is not sendable where `sendable` is required. |
| `H0602` | A type that is not shareable where `shareable` is required. |
| `H0603` | A value that may outlive its thread's locals, such as a task given to `threads.spawn`, that depends on local storage. |
| `H0701` | A residual check that `pragma checks` forbids. |
| `H0704` | A call or function value of a `targetfeature` function without a matching feature test. |
| `H0801` | An unchecked operation outside an unchecked context. |
| `H0802` | Unchecked code, an assumption pragma or a foreign declaration in a package whose policy denies it. |
| `H0803` | A type not allowed in a foreign signature. |
| `H0804` | A `naked` function whose body is not a single unchecked block of assembly. |
| `H0805` | An unchecked block without a reason. |
| `H0806` | An unchecked function without `safety` documentation. |
| `H0807` | A dependency whose unchecked code differs from its audited hash. |
| `H0808` | A freestanding program without a trap handler on a target whose program model requires one. |
| `H0809` | A kernel parameter of a type that kernels do not accept, or kernel code that recurses or calls through a function value. |
| `H0810` | A direct call of a function with the `interrupt` or `ptxkernel` calling convention, a use of one as a value other than as the argument of `hardware.handler`, or an argument of `hardware.handler` that is not an interrupt function. |
| `H0811` | A trap handler whose calls could need more stack than the trap stack, that recurses or calls through a function value, or whose calls can reach `hardware.enableinterrupts` or `hardware.restoreinterrupts`. |
| `H0812` | A BPF program that recurses, calls through a function value, or could use more than 512 bytes of stack. |
| `H0813` | A vector array longer than the part of the board's vector table that follows the entries of the start-up code, or a second constant in the `vectors` section. |
| `H0901` | A conformance that would need a function from a third module. |
| `H1001` | A manifest or lockfile that is not valid TOML. |
| `H1002` | An unknown manifest field. |
| `H1003` | An invalid value in a manifest field. |
| `H1004` | Dependency requests that cannot be satisfied together. |
| `H1005` | A fetched or vendored package whose content hash differs from the lockfile. |
| `H1006` | A package missing from the cache and the `vendor` folder while offline. |
| `H1007` | A lockfile that would change when `--locked` is given. |
| `H1008` | A package that contains a symbolic link or a file path that is not valid UTF-8. |
| `W0101` | An identifier that differs from a reserved word only in letter case. |
| `W0102` | An identifier that has the form of a sized type name with an invalid width, such as `int1`. |
| `W0205` | A module-level declaration that hides a prelude function, type or constant other than an interface member. |
| `W0302` | An implicit copy larger than 256 bytes. |
| `W0314` | An unreachable `case`. |
| `W0901` | A use of a deprecated declaration. |

Every diagnostic is printed in the same format: the severity, the code, the file, line and column; the message; the relevant source lines with markers under the spans involved and a short label for each; and, where useful, a `why` line and a `help` line, as in [Section 5.12](#safety-examples){.xref}.
