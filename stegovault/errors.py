"""Messages the window and the command line can show to the user."""


class HideError(Exception):
    """The picture was not written. The user can fix the cause."""


class RevealError(Exception):
    """The message stayed hidden. Wrong password and a changed picture use one sentence."""
