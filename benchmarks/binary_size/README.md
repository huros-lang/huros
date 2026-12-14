# Benchmark: Executable size

Method (Section 10.2): For the `release` and `small` profiles, two measurements of each executable: as built, with the debug information of its profile, and after `llvm-strip --strip-all`. Each gives the file size and the size of every section as `llvm-size -A` prints them; debug information that a target keeps in separate files is not counted.

Common rules of Section 10.2: timing benchmarks run on dedicated machines, not on shared CI runners, with frequency scaling and turbo modes disabled, the benchmark process pinned to a reserved core, and no other workload. Each report records the processor model, memory, operating system version, toolchain version, target, profile and the exact command. Results are kept as raw measurements; summaries give the median, the interquartile range, the minimum, the maximum and the number of runs. A change between two commits is reported only when a Mann-Whitney U test over the two sets of runs rejects equality at the 1 percent level.

No results are published here; the harnesses are written in milestone 10.
