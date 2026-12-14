# Benchmark: Peak resident memory

Method (Section 10.2): The maximum resident set size reported by the operating system after the process exits: the resource usage call on POSIX systems and the peak working set on Windows. It includes the pages of the result regions that the program has touched.

Common rules of Section 10.2: timing benchmarks run on dedicated machines, not on shared CI runners, with frequency scaling and turbo modes disabled, the benchmark process pinned to a reserved core, and no other workload. Each report records the processor model, memory, operating system version, toolchain version, target, profile and the exact command. Results are kept as raw measurements; summaries give the median, the interquartile range, the minimum, the maximum and the number of runs. A change between two commits is reported only when a Mann-Whitney U test over the two sets of runs rejects equality at the 1 percent level.

No results are published here; the harnesses are written in milestone 10.
