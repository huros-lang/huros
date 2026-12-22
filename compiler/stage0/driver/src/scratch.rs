/*!
    A directory in the system's temporary folder for the files of one build that the build
    folder of Section 8.2 has no place for (decision 0007): the IR of the program, the IR and
    the object of the runtime support library, and the linked executable until it is copied
    to its place. Only the user who builds can open it. A build that succeeds removes it with
    `remove`, which returns a failure; one that stops earlier removes it when it is dropped.
*/

use crate::output::print_error;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU32, Ordering};

/**
    How many names are tried before giving up. A name holds the process number and a number
    that no other directory of the process has taken, so only directories that earlier
    processes with the same number left behind can be in the way.
*/
const CREATION_ATTEMPTS: u32 = 64;

/**
    The number of the next name to try, shared by every directory that the process creates,
    so that two directories never take one name, even when one is created while another,
    removed a moment before, has left its name free.
*/
static NEXT_NAME: AtomicU32 = AtomicU32::new(0);

/// The permissions of the directory on Unix systems, whose temporary folder every user shares.
#[cfg(unix)]
const OWNER_ONLY: u32 = 0o700;

#[cfg(unix)]
fn create_private_directory(path: &Path) -> io::Result<()> {
    use std::os::unix::fs::DirBuilderExt;
    fs::DirBuilder::new().mode(OWNER_ONLY).create(path)
}

/// On other systems, which are Windows alone, each user has a temporary folder of their own.
#[cfg(not(unix))]
fn create_private_directory(path: &Path) -> io::Result<()> {
    fs::create_dir(path)
}

fn directory_name(process: u32, number: u32) -> String {
    format!("huros-stage0-{process}-{number}")
}

#[derive(Debug)]
pub struct ScratchDirectory {
    path: PathBuf,
    /// Whether the directory is still to be removed, by `remove` or when it is dropped.
    present: bool,
}

impl ScratchDirectory {
    pub fn create() -> io::Result<Self> {
        Self::create_in(&std::env::temp_dir())
    }

    fn create_in(parent: &Path) -> io::Result<Self> {
        let process = std::process::id();
        for _ in 0..CREATION_ATTEMPTS {
            let number = NEXT_NAME.fetch_add(1, Ordering::Relaxed);
            let path = parent.join(directory_name(process, number));
            match create_private_directory(&path) {
                Ok(()) => return Ok(Self { path, present: true }),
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

    /// Removes the directory and every file in it.
    pub fn remove(mut self) -> io::Result<()> {
        self.present = false;
        fs::remove_dir_all(&self.path)
    }
}

impl Drop for ScratchDirectory {
    /**
        Removes the directory of a build that stopped before `remove`, whose own failure is
        reported as its exit status. A failure to remove it is reported on standard error,
        and a failure to write that report is ignored: standard error is then the channel
        that failed, and the build's exit status still stands (decision 0012).
    */
    fn drop(&mut self) {
        if !self.present {
            return;
        }
        if let Err(error) = fs::remove_dir_all(&self.path) {
            let _ =
                print_error(&format!("huros: cannot remove the temporary directory {}: {error}", self.path.display()));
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
        second.remove().expect("an empty directory can be removed");
    }

    #[cfg(unix)]
    #[test]
    fn only_its_owner_can_open_it() {
        use std::os::unix::fs::PermissionsExt;
        let scratch = ScratchDirectory::create().expect("the temporary folder is writable");
        let permissions = fs::metadata(scratch.path()).expect("the directory exists").permissions();
        assert_eq!(permissions.mode() & 0o777, OWNER_ONLY);
        scratch.remove().expect("an empty directory can be removed");
    }

    /**
        A name that a removed directory leaves free is not taken again by the process, so a
        directory created by one build cannot appear where another has just removed its own.
    */
    #[test]
    fn a_freed_name_is_not_taken_again() {
        let first = ScratchDirectory::create().expect("the temporary folder is writable");
        let path = first.path().to_path_buf();
        first.remove().expect("an empty directory can be removed");
        let second = ScratchDirectory::create().expect("the temporary folder is writable");
        assert_ne!(second.path(), path);
        second.remove().expect("an empty directory can be removed");
    }

    /// Names that directories of an earlier process with the same number left behind are passed over.
    #[test]
    fn a_name_that_is_taken_is_passed_over() {
        const LEFT_BEHIND: u32 = 8;
        let folder = ScratchDirectory::create().expect("the temporary folder is writable");
        let next = NEXT_NAME.load(Ordering::Relaxed);
        for number in next..next + LEFT_BEHIND {
            let taken = folder.path().join(directory_name(std::process::id(), number));
            fs::create_dir(taken).expect("the new folder is empty");
        }
        for _ in 0..=LEFT_BEHIND {
            ScratchDirectory::create_in(folder.path()).expect("a later name is free");
        }
        folder.remove().expect("the folder can be removed");
    }

    #[test]
    fn a_folder_that_does_not_exist_is_reported_at_once() {
        let folder = ScratchDirectory::create().expect("the temporary folder is writable");
        let missing = ScratchDirectory::create_in(&folder.path().join("missing"));
        assert_eq!(missing.expect_err("the folder does not exist").kind(), io::ErrorKind::NotFound);
        folder.remove().expect("the folder can be removed");
    }

    /// Puts a file where the directory was, so that removing it fails.
    fn unremovable() -> (ScratchDirectory, PathBuf) {
        let scratch = ScratchDirectory::create().expect("the temporary folder is writable");
        let path = scratch.path().to_path_buf();
        fs::remove_dir(&path).expect("the new directory is empty");
        fs::write(&path, b"not a directory").expect("the temporary folder is writable");
        (scratch, path)
    }

    #[test]
    fn a_failure_to_remove_is_returned() {
        let (scratch, path) = unremovable();
        assert!(scratch.remove().is_err());
        fs::remove_file(&path).expect("the file can be removed");
    }

    /// Dropping writes a report through `print_error`, which returns a failure instead of panicking.
    #[test]
    fn a_failure_to_remove_on_drop_does_not_panic() {
        let (scratch, path) = unremovable();
        drop(scratch);
        fs::remove_file(&path).expect("the file can be removed");
    }
}
