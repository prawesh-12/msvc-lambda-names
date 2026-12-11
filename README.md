# msvc-lambda-names

Small test for https://github.com/getsentry/symbolicator/issues/1723.

It builds a C++ program with lambdas inside functions using MSVC, then compares:

- the function name stored in the PDB debug info
- the name you get by demangling the mangled symbol (`?...`)
