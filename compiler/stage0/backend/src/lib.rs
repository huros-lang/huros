/*!
    The backend of the stage 0 compiler (Section 7.5, decision 0002): textual LLVM IR
    emission, default symbol names, and the LLVM tools that turn the IR into objects and
    link them with the runtime support library.
*/

pub mod emit;
pub mod stack;
pub mod symbol;
pub mod target;
pub mod tools;
