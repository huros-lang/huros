"""Error type shared by the specification build steps."""


class BuildError(Exception):
    """A defect in the sources that must be fixed before the document is produced."""
