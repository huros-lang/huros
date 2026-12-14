# Installation scripts

Two scripts with the same behaviour: one for the standard Unix shell, used on Linux, macOS and the BSDs, and one for the Windows command shell. Each detects the host target, downloads the matching archive over HTTPS, verifies its hash, installs it under the user's home directory without administrator rights, and prints the line to add to the shell profile. Both accept a version and a path to a local archive for offline installation (Section 10.1).

Status: Built in milestone 10.
