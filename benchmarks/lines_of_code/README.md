# Benchmark: Source size

Method (Section 10.2): Non-blank lines that are not comments or documentation, counted for Huros sources with the Huros lexer; another implementation of the same program is counted with the comment syntax that the benchmark's configuration file records for it.

Common rules of Section 10.2: timing benchmarks run on dedicated machines, not on shared CI runners, with frequency scaling and turbo modes disabled, the benchmark process pinned to a reserved core, and no other workload. Each report records the processor model, memory, operating system version, toolchain version, target, profile and the exact command. Results are kept as raw measurements; summaries give the median, the interquartile range, the minimum, the maximum and the number of runs. A change between two commits is reported only when a Mann-Whitney U test over the two sets of runs rejects equality at the 1 percent level.

No results are published here; the harnesses are written in milestone 10.
