class BlogsiftError(Exception):
    """User-facing error: printed as `[x] <message>` and exits non-zero."""


class UsageError(BlogsiftError):
    pass


class FetchError(BlogsiftError):
    pass
