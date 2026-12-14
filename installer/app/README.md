# Installer application

A graphical installer, written in Huros, that downloads the toolchain archive for the host, verifies its SHA-256 hash against a signed list of hashes, installs it in a per-user directory, optionally installs editor integrations, and puts `huros` on the user's path. It is distributed as a signed Windows installer, a notarized macOS installer package and a Linux archive, and it can also remove an installation (Section 10.1).

Status: Built in milestone 10, after the stage 1 compiler exists.
