//! Textual LLVM IR emission (decision 0002).

use crate::stack::check_stack_use;
use crate::symbol::{PackageIdentity, default_symbol};
use crate::target::Target;
use base::TOOLCHAIN_VERSION;
use base::diagnostic::Limitation;
use flow::{FlowProgram, FlowStatement, Terminator};
use std::fmt::Write as _;

/// What the emitter needs besides the flow IR.
#[derive(Debug)]
pub struct ModuleInput<'a> {
    pub program: &'a FlowProgram,
    pub target: &'a Target,
    /// The source file's name, recorded as the module's `source_filename`.
    pub source_name: &'a str,
    pub package: &'a PackageIdentity,
    /**
        The index of the program's `main`, which the start-up glue's C-level `main` calls
        (decision 0007).
    */
    pub entry: usize,
}

/// The runtime functions that compiled code calls (`libraries/runtime`).
const RUNTIME_DECLARATIONS: &str = "\
declare void @_H0start(i32, ptr, ptr) nounwind
declare void @_H0outputbegin() nounwind
declare void @_H0outputwrite(ptr, i64) nounwind
declare void @_H0outputend() nounwind
declare void @_H0finish() nounwind
";

/**
    The text of the LLVM module for one Huros module, or the refusal of a program whose
    stack use stage 0 cannot bound yet (decision 0011).
*/
pub fn emit(input: &ModuleInput<'_>) -> Result<String, Limitation> {
    check_stack_use(input.program)?;
    let symbols: Vec<String> = input
        .program
        .functions
        .iter()
        .map(|function| default_symbol(input.package, &input.program.module_path, &function.name))
        .collect();
    let mut constants = Vec::new();
    let mut functions = String::new();
    for (function, symbol) in input.program.functions.iter().zip(&symbols) {
        let linkage = if function.exported { "" } else { "internal " };
        let _ = writeln!(functions, "define {linkage}void {}() nounwind {{", global_name(symbol));
        for (index, block) in function.blocks.iter().enumerate() {
            let _ = writeln!(functions, "block{index}:");
            for statement in &block.statements {
                match statement {
                    FlowStatement::Call { function, .. } => {
                        let _ = writeln!(functions, "  call void {}()", global_name(&symbols[*function]));
                    }
                    FlowStatement::Print { text } => {
                        let constant = constants.len();
                        constants.push(text.as_bytes());
                        functions.push_str("  call void @_H0outputbegin()\n");
                        let _ = writeln!(
                            functions,
                            "  call void @_H0outputwrite(ptr @huros.text.{constant}, i64 {})",
                            text.len()
                        );
                        functions.push_str("  call void @_H0outputend()\n");
                    }
                }
            }
            match block.terminator {
                Terminator::Return => functions.push_str("  ret void\n"),
            }
        }
        functions.push_str("}\n\n");
    }
    let mut text = String::new();
    let _ = writeln!(text, "; LLVM IR emitted by huros {TOOLCHAIN_VERSION} stage 0");
    let _ = writeln!(text, "source_filename = {}", quoted(input.source_name.as_bytes()));
    let _ = writeln!(text, "target datalayout = \"{}\"", input.target.data_layout);
    let _ = writeln!(text, "target triple = \"{}\"\n", input.target.triple);
    for (index, bytes) in constants.iter().enumerate() {
        let _ = writeln!(
            text,
            "@huros.text.{index} = private unnamed_addr constant [{} x i8] c{}, align 1",
            bytes.len(),
            quoted(bytes)
        );
    }
    if !constants.is_empty() {
        text.push('\n');
    }
    text.push_str(&functions);
    text.push_str(&start_up_glue(&symbols[input.entry]));
    text.push_str(RUNTIME_DECLARATIONS);
    Ok(text)
}

/**
    The C-level main that the system's start-up objects call (decision 0007): it starts the
    runtime, calls the program's main, writes the standard output buffer, and turns the
    return of main into exit status 0 (Section 7.11).
*/
fn start_up_glue(main_symbol: &str) -> String {
    format!(
        "define i32 @main(i32 %count, ptr %arguments, ptr %environment) nounwind {{\n\
         entry:\n  \
         call void @_H0start(i32 %count, ptr %arguments, ptr %environment)\n  \
         call void {}()\n  \
         call void @_H0finish()\n  \
         ret i32 0\n\
         }}\n\n",
        global_name(main_symbol)
    )
}

/// The bytes that an LLVM string shows as themselves: the printable ASCII characters.
const PRINTABLE_ASCII: std::ops::Range<u8> = 0x20..0x7F;

/// A global name, quoted because default symbol names may contain dots.
fn global_name(symbol: &str) -> String {
    format!("@{}", quoted(symbol.as_bytes()))
}

/**
    An LLVM string: printable ASCII other than the quotation mark and the backslash as it
    is, every other byte as a backslash and two hexadecimal digits.
*/
fn quoted(bytes: &[u8]) -> String {
    let mut text = String::with_capacity(bytes.len() + 2);
    text.push('"');
    for &byte in bytes {
        if PRINTABLE_ASCII.contains(&byte) && byte != b'"' && byte != b'\\' {
            text.push(char::from(byte));
        } else {
            let _ = write!(text, "\\{byte:02X}");
        }
    }
    text.push('"');
    text
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::target::IMPLEMENTED_TARGETS;
    use flow::{BasicBlock, FlowFunction};

    fn hello() -> FlowProgram {
        FlowProgram {
            module_path: "hello".into(),
            functions: vec![FlowFunction {
                name: "main".into(),
                exported: false,
                blocks: vec![BasicBlock {
                    statements: vec![FlowStatement::Print { text: "hi \"there\"\n".into() }],
                    terminator: Terminator::Return,
                }],
            }],
        }
    }

    #[test]
    fn emits_the_program_and_its_start_up_glue() {
        let program = hello();
        let package = PackageIdentity::single_file_program();
        let input = ModuleInput {
            program: &program,
            target: &IMPLEMENTED_TARGETS[0],
            source_name: "hello.huros",
            package: &package,
            entry: 0,
        };
        let text = emit(&input).expect("the program has no cycle of calls");
        let main = default_symbol(&package, "hello", "main");
        assert!(text.contains("target triple = \"x86_64-unknown-linux-gnu\""));
        assert!(
            text.contains("@huros.text.0 = private unnamed_addr constant [11 x i8] c\"hi \\22there\\22\\0A\", align 1")
        );
        assert!(text.contains(&format!("define internal void @\"{main}\"() nounwind {{")));
        assert!(text.contains("call void @_H0outputwrite(ptr @huros.text.0, i64 11)"));
        assert!(text.contains(&format!("  call void @\"{main}\"()\n  call void @_H0finish()\n  ret i32 0\n")));
    }

    /// One empty line separates the parts of the text, whether or not the program has text constants.
    #[test]
    fn a_program_without_text_has_no_constants() {
        let mut program = hello();
        let package = PackageIdentity::single_file_program();
        let target = &IMPLEMENTED_TARGETS[0];
        let text_of = |program: &FlowProgram| {
            emit(&ModuleInput { program, target, source_name: "hello.huros", package: &package, entry: 0 })
                .expect("the program has no cycle of calls")
        };
        assert!(text_of(&program).contains("align 1\n\ndefine internal void"));
        program.functions[0].blocks[0].statements.clear();
        let text = text_of(&program);
        assert!(!text.contains("@huros.text."));
        assert!(text.contains(&format!("target triple = \"{}\"\n\ndefine internal void", target.triple)), "{text}");
    }

    #[test]
    fn emission_is_deterministic() {
        let program = hello();
        let package = PackageIdentity::single_file_program();
        let input = ModuleInput {
            program: &program,
            target: &IMPLEMENTED_TARGETS[0],
            source_name: "hello.huros",
            package: &package,
            entry: 0,
        };
        assert_eq!(emit(&input), emit(&input));
        assert!(emit(&input).is_ok());
    }
}
