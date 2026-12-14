# Benchmark: Dependencies and time to first build

Method (Section 10.2): The number of packages in the lockfile, direct and transitive; and the time from a fresh clone with an empty cache to the first successful `huros compile`, split into fetching and compiling, with the network conditions recorded.

Common rules of Section 10.2: timing benchmarks run on dedicated machines, not on shared CI runners, with frequency scaling and turbo modes disabled, the benchmark process pinned to a reserved core, and no other workload. Each report records the processor model, memory, operating system version, toolchain version, target, profile and the exact command. Results are kept as raw measurements; summaries give the median, the interquartile range, the minimum, the maximum and the number of runs. A change between two commits is reported only when a Mann-Whitney U test over the two sets of runs rejects equality at the 1 percent level.

No results are published here; the harnesses are written in milestone 10.
