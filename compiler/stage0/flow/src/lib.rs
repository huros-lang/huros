/*!
    The flow IR of Section 7.3: a control-flow graph per function whose statements read,
    write, move and lend places, with explicit destruction points, region marks and
    releases, and check sites, so that the LLVM IR emitter makes no safety decisions of
    its own.

    The programs that the checker accepts so far declare no places: their statements are
    calls, and each function is one basic block that returns. The analyses of Section 7.4
    therefore have nothing to decide yet; they are added in milestone 5, together with the
    places, loans and regions that give them work.
*/

use base::source::Span;
use frontend::check::{CheckedStatement, Program};

/// The flow IR of one module.
#[derive(Clone, Debug, PartialEq)]
pub struct FlowProgram {
    pub module_path: String,
    pub functions: Vec<FlowFunction>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct FlowFunction {
    pub name: String,
    pub exported: bool,
    pub blocks: Vec<BasicBlock>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct BasicBlock {
    pub statements: Vec<FlowStatement>,
    pub terminator: Terminator,
}

#[derive(Clone, Debug, PartialEq)]
pub enum FlowStatement {
    /**
        A call of the function of the module with this index, which takes nothing and
        returns nothing, written at this span.
    */
    Call { function: usize, span: Span },
    /**
        `print` of a string constant: its text and a line feed, written to standard output
        through the runtime's buffer (Section 9.2).
    */
    Print { text: String },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Terminator {
    /// Return from a function whose result type is `nothing`.
    Return,
}

impl FlowFunction {
    /// The calls that the function makes, with their spans, in the order they are written.
    pub fn calls(&self) -> impl Iterator<Item = (usize, Span)> + '_ {
        self.blocks.iter().flat_map(|block| &block.statements).filter_map(|statement| match statement {
            FlowStatement::Call { function, span } => Some((*function, *span)),
            FlowStatement::Print { .. } => None,
        })
    }
}

/// Builds the flow IR of a checked module.
pub fn build(program: &Program) -> FlowProgram {
    let functions = program
        .functions
        .iter()
        .map(|function| {
            let statements = function
                .body
                .iter()
                .map(|statement| match statement {
                    CheckedStatement::Call { function, span } => {
                        FlowStatement::Call { function: *function, span: *span }
                    }
                    CheckedStatement::Print { text } => FlowStatement::Print { text: text.clone() },
                })
                .collect();
            FlowFunction {
                name: function.name.clone(),
                exported: function.exported,
                blocks: vec![BasicBlock { statements, terminator: Terminator::Return }],
            }
        })
        .collect();
    FlowProgram { module_path: program.module_path.clone(), functions }
}

#[cfg(test)]
mod tests {
    use super::*;
    use frontend::check::Function;

    #[test]
    fn each_function_is_one_block_that_returns() {
        let program = Program {
            module_path: "hello".into(),
            functions: vec![
                Function {
                    name: "main".into(),
                    exported: false,
                    body: vec![
                        CheckedStatement::Print { text: "hello".into() },
                        CheckedStatement::Call { function: 1, span: Span::new(39, 46) },
                    ],
                },
                Function { name: "greet".into(), exported: true, body: vec![] },
            ],
        };
        let flow = build(&program);
        assert_eq!(flow.functions.len(), 2);
        assert_eq!(
            flow.functions[0].blocks,
            [BasicBlock {
                statements: vec![
                    FlowStatement::Print { text: "hello".into() },
                    FlowStatement::Call { function: 1, span: Span::new(39, 46) },
                ],
                terminator: Terminator::Return,
            }]
        );
        assert_eq!(flow.functions[0].calls().collect::<Vec<_>>(), [(1, Span::new(39, 46))]);
        assert_eq!(flow.functions[1].blocks[0].statements, []);
    }
}
