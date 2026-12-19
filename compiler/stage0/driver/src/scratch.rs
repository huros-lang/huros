/*!
    A private directory in the system's temporary folder for the files of one build that
    the build folder of Section 8.2 has no place for: the runtime support library's IR and
    object (decision 0007). It is removed when dropped.
*/

use std::fs;
use std::io;
use std::path::{Path, PathBuf};

/**
    How many names are tried before giving up. A name holds the process number, so only
    directories that earlier processes with the same number left behind can be in the way.
*/
const CREATION_ATTEMPTS: u32 = 64;

#[derive(Debug)]
pub struct ScratchDirectory {
    path: PathBuf,
}

impl ScratchDirectory {
    pub fn create() -> io::Result<Self> {
        let parent = std::env::temp_dir();
        let process = std::process::id();
        for attempt in 0..CREATION_ATTEMPTS {
            let path = parent.join(format!("huros-stage0-{process}-{attempt}"));
            match fs::create_dir(&path) {
                Ok(()) => return Ok(Self { path }),
                Err(error) if error.kind() == io::ErrorKind::AlreadyExists => {}
                Err(error) => return Err(error),
            }
        }
        Err(io::Error::new(
            io::ErrorKind::AlreadyExists,
            format!("{CREATION_ATTEMPTS} names for a temporary directory in {} are all taken", parent.display()),
        ))
    }

    pub fn path(&self) -> &Path {
        &self.path
    }
}

impl Drop for ScratchDirectory {
    fn drop(&mut self) {
        if let Err(error) = fs::remove_dir_all(&self.path) {
            eprintln!("huros: cannot remove the temporary directory {}: {error}", self.path.display());
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn is_created_empty_and_removed_with_its_files() {
        let scratch = ScratchDirectory::create().expect("the temporary folder is writable");
        let path = scratch.path().to_path_buf();
        assert_eq!(fs::read_dir(&path).expect("the directory exists").count(), 0);
        fs::write(path.join("runtime.o"), b"object").expect("the directory is writable");
        let second = ScratchDirectory::create().expect("a second name is free");
        assert_ne!(second.path(), path);
        drop(scratch);
        assert!(!path.exists());
    }
}
