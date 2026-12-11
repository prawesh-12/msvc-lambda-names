# msvc-lambda-names

Small test for https://github.com/getsentry/symbolicator/issues/1723.

`crash.cpp` has a local struct and a lambda inside a member function.
The workflow builds it with MSVC twice: once without inlining (`/Od`) and once with inlining (`/O2`).
Each build uploads the `.exe` and `.pdb`.

## Result

Function names as read by `symbolic` (`examples/debuginfo_debug`) from each PDB:

Without inlining (`/Od`), `Local::Run` is a normal function:

```
`URGIHandler::SwitchText'::`2'::Local::Run(int)
```

With inlining (`/O2`), `Local::Run` is inlined into `SwitchText`:

```
URGIHandler::SwitchText::__l2::Local::Run(int)
```

Both names are for the same function, and both come from the PDB. The format depends on whether
the function was inlined:

- A normal function's name comes from its procedure record (`S_GPROC32`). MSVC writes local
  scopes there as `` `Func'::`N' ``.
- An inlined function's name is built from its type records (`LF_MFUNC_ID` plus the class name).
  MSVC writes local scopes there as `Func::__lN`.
