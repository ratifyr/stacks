## .NET

This repository uses .NET. A shared `Directory.Build.props` has been placed at the solution
root -- see that file's own header comment for the conventions it enforces and the process for
changing it. Analyzer violations are build errors, not warnings, in application projects: code
that trips one does not compile. Test projects (name ending in `Tests`) report them as warnings.
