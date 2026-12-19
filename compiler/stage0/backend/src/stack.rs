/*!
    The bound on stack use that stage 0 needs while executables have no trap path for stack
    exhaustion (decision 0011). Until milestone 6 there is no alternate signal stack and no
    T0006 report (Sections 6.13 and 7.11), so stage 0 compiles a program only when its stack
    use is small and fixed: no function reaches a cycle of calls, and no chain of calls goes
    through more than `FRAME_LIMIT` functions.
*/

use base::diagnostic::Limitation;
use base::source::Span;
use flow::FlowProgram;

const PHASE: &str = "backend";

/**
    The most functions that one chain of calls may go through. A function of the walking
    skeleton that calls another takes 16 bytes of stack on `x86_64` at `-O0`, the return
    address and one aligning push, so the longest chain uses 64 KiB, besides the runtime's
    own frames at its end: a small part of the 8 MiB that Linux gives the main thread under
    the usual stack limit.
*/
pub const FRAME_LIMIT: usize = 4096;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Visit {
    New,
    /// On the path of the depth-first search.
    Open,
    /// Finished: the number of frames of the deepest chain of calls that starts here.
    Done(usize),
}

/**
    Refuses a program that has a cycle of calls, or a chain of calls through more than
    `FRAME_LIMIT` functions. The search keeps its own path, so a program of any size cannot
    exhaust the compiler's stack.
*/
pub fn check_stack_use(program: &FlowProgram) -> Result<(), Limitation> {
    let callees: Vec<Vec<(usize, Span)>> =
        program.functions.iter().map(|function| function.calls().collect()).collect();
    let mut visits = vec![Visit::New; callees.len()];
    for root in 0..callees.len() {
        if visits[root] != Visit::New {
            continue;
        }
        visits[root] = Visit::Open;
        let mut path: Vec<(usize, usize)> = vec![(root, 0)];
        while let Some(&(function, next)) = path.last() {
            if let Some(&(callee, span)) = callees[function].get(next) {
                path.last_mut().expect("the path is not empty").1 += 1;
                match visits[callee] {
                    Visit::New => {
                        visits[callee] = Visit::Open;
                        path.push((callee, 0));
                    }
                    Visit::Open => {
                        return Err(Limitation::new(
                            PHASE,
                            format!(
                                "a cycle of calls through {}, which needs the stack exhaustion trap T0006,",
                                program.functions[callee].name
                            ),
                            Some(span),
                        ));
                    }
                    Visit::Done(_) => {}
                }
                continue;
            }
            let deepest = callees[function]
                .iter()
                .filter_map(|&(callee, span)| match visits[callee] {
                    Visit::Done(frames) => Some((frames, span)),
                    Visit::New | Visit::Open => None,
                })
                .max_by_key(|&(frames, _)| frames);
            let frames = deepest.map_or(1, |(frames, _)| frames + 1);
            if let Some((_, span)) = deepest
                && frames > FRAME_LIMIT
            {
                return Err(Limitation::new(
                    PHASE,
                    format!(
                        "a chain of calls through more than {FRAME_LIMIT} functions, which needs the stack \
                         exhaustion trap T0006,"
                    ),
                    Some(span),
                ));
            }
            visits[function] = Visit::Done(frames);
            path.pop();
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use flow::{BasicBlock, FlowFunction, FlowStatement, Terminator};

    /// A program whose function `index` calls the functions listed at `index`.
    fn program(calls: &[&[usize]]) -> FlowProgram {
        let functions = calls
            .iter()
            .enumerate()
            .map(|(index, callees)| FlowFunction {
                name: format!("f{index}"),
                exported: false,
                blocks: vec![BasicBlock {
                    statements: callees
                        .iter()
                        .map(|&function| FlowStatement::Call { function, span: Span::new(index, index + 1) })
                        .collect(),
                    terminator: Terminator::Return,
                }],
            })
            .collect();
        FlowProgram { module_path: "test".into(), functions }
    }

    fn refusal(program: &FlowProgram) -> Limitation {
        check_stack_use(program).expect_err("the program is refused")
    }

    #[test]
    fn accepts_calls_without_cycles() {
        assert_eq!(check_stack_use(&program(&[&[1, 2], &[2], &[]])), Ok(()));
        assert_eq!(check_stack_use(&program(&[])), Ok(()));
    }

    #[test]
    fn refuses_a_function_that_calls_itself() {
        let limitation = refusal(&program(&[&[0]]));
        assert_eq!(limitation.phase, PHASE);
        assert_eq!(limitation.construct, "a cycle of calls through f0, which needs the stack exhaustion trap T0006,");
        assert_eq!(limitation.span, Some(Span::new(0, 1)));
    }

    #[test]
    fn refuses_mutual_recursion_and_cycles_that_main_does_not_reach() {
        let limitation = refusal(&program(&[&[], &[2], &[1]]));
        assert_eq!(limitation.construct, "a cycle of calls through f1, which needs the stack exhaustion trap T0006,");
        assert_eq!(limitation.span, Some(Span::new(2, 3)));
    }

    #[test]
    fn bounds_the_depth_of_a_chain_of_calls() {
        let chain = |length: usize| {
            let calls: Vec<Vec<usize>> =
                (0..length).map(|index| if index + 1 < length { vec![index + 1] } else { vec![] }).collect();
            let calls: Vec<&[usize]> = calls.iter().map(Vec::as_slice).collect();
            program(&calls)
        };
        assert_eq!(check_stack_use(&chain(FRAME_LIMIT)), Ok(()));
        let limitation = refusal(&chain(FRAME_LIMIT + 1));
        assert_eq!(
            limitation.construct,
            "a chain of calls through more than 4096 functions, which needs the stack exhaustion trap T0006,"
        );
        assert_eq!(limitation.span, Some(Span::new(0, 1)));
    }
}
