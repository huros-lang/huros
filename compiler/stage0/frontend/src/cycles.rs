/*!
    Cycles of calls within a module (Section 4.18, rule 6): which functions are part of a
    recursive cycle. The search keeps its own stack, so a module of any size cannot exhaust
    the compiler's stack.
*/

/// The index that marks a function the search has not reached yet.
const UNVISITED: usize = usize::MAX;

/// What the search records for each function: Tarjan's numbering of strongly connected components.
struct Search<'a> {
    callees: &'a [Vec<usize>],
    order: Vec<usize>,
    lowest: Vec<usize>,
    open: Vec<bool>,
    stack: Vec<usize>,
    next: usize,
    on_cycle: Vec<bool>,
}

impl Search<'_> {
    fn enter(&mut self, function: usize) {
        self.order[function] = self.next;
        self.lowest[function] = self.next;
        self.next += 1;
        self.stack.push(function);
        self.open[function] = true;
    }

    /// Closes the component whose first function is `root`, marking it when it is a cycle.
    fn close(&mut self, root: usize) {
        let mut members = Vec::new();
        loop {
            let member = self.stack.pop().expect("the component's first function is on the stack");
            self.open[member] = false;
            members.push(member);
            if member == root {
                break;
            }
        }
        if members.len() > 1 || self.callees[root].contains(&root) {
            for member in members {
                self.on_cycle[member] = true;
            }
        }
    }

    fn from(&mut self, root: usize) {
        self.enter(root);
        let mut path: Vec<(usize, usize)> = vec![(root, 0)];
        while let Some(&(function, next)) = path.last() {
            if let Some(&callee) = self.callees[function].get(next) {
                path.last_mut().expect("the path is not empty").1 += 1;
                if self.order[callee] == UNVISITED {
                    self.enter(callee);
                    path.push((callee, 0));
                } else if self.open[callee] {
                    self.lowest[function] = self.lowest[function].min(self.order[callee]);
                }
                continue;
            }
            path.pop();
            if let Some(&(caller, _)) = path.last() {
                self.lowest[caller] = self.lowest[caller].min(self.lowest[function]);
            }
            if self.lowest[function] == self.order[function] {
                self.close(function);
            }
        }
    }
}

/**
    For each function, given the functions each one calls, whether it is part of a cycle of
    calls: it calls itself, or it shares a strongly connected component of the call graph
    with another function.
*/
pub fn on_cycles(callees: &[Vec<usize>]) -> Vec<bool> {
    let count = callees.len();
    let mut search = Search {
        callees,
        order: vec![UNVISITED; count],
        lowest: vec![0; count],
        open: vec![false; count],
        stack: Vec::new(),
        next: 0,
        on_cycle: vec![false; count],
    };
    for root in 0..count {
        if search.order[root] == UNVISITED {
            search.from(root);
        }
    }
    search.on_cycle
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn finds_self_calls_and_mutual_calls() {
        assert_eq!(on_cycles(&[vec![0]]), [true]);
        assert_eq!(on_cycles(&[vec![1], vec![2], vec![1]]), [false, true, true]);
        assert_eq!(on_cycles(&[vec![1, 2], vec![2], vec![]]), [false, false, false]);
        assert_eq!(on_cycles(&[]), Vec::<bool>::new());
    }

    #[test]
    fn finds_cycles_that_the_first_function_does_not_reach() {
        assert_eq!(on_cycles(&[vec![], vec![2], vec![3], vec![1]]), [false, true, true, true]);
    }

    #[test]
    fn a_long_chain_needs_no_recursion_of_the_search() {
        let length = 200_000;
        let mut callees: Vec<Vec<usize>> = (0..length).map(|index| vec![index + 1]).collect();
        callees[length - 1] = vec![0];
        assert!(on_cycles(&callees).iter().all(|on_cycle| *on_cycle));
    }
}
