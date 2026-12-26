# Rebuilding Radia with MPI — Intel Mac (with Windows notes)

Oct 8, 2026 · @Hideki

**Contents**

1. [Overview](#mvnp1p4bxzy.75)
2. [Prerequisites](#mvnp1p4bxzy.1852)
3. [Step 1 — Install a working MPI and test it before touching Radia](#mvnp1p4bxzy.3302)
4. [Step 2 — Apply the macOS build changes](#mvnp1p4bxzy.5427)
5. [Step 3 — Build](#mvnp1p4bxzy.8708)
6. [Step 4 — Verify](#mvnp1p4bxzy.10655)
7. [Running parallel scripts](#mvnp1p4bxzy.12196)
   - [Design scans and optimization](#mvnp1p4bxzy.36537)
8. [Troubleshooting (Mac)](#mvnp1p4bxzy.14126)
9. [Windows — tested build with MS-MPI and setup\_win\_mpi.py](#mvnp1p4bxzy.23246)
   - [Steps](#mvnp1p4bxzy.23806)
   - [The build script](#mvnp1p4bxzy.26080)
   - [Windows troubleshooting](#mvnp1p4bxzy.32036)
   - [Mac ↔ Windows mapping](#mvnp1p4bxzy.33119)
10. [Rollback, backups and file reference](#mvnp1p4bxzy.19483)

## Overview

Radia was rebuilt with MPI on an Intel Mac on 8 Oct 2026 using a new build option, `MODE=mpi_mac`, plus three small source fixes. The resulting Python module links to Open MPI and passes all single-process checks. After Homebrew Open MPI was upgraded to 5.0.11 on 9 Oct 2026, 4-process runs also pass: about 2.5× faster, with results matching the serial run.

**Why rebuild at all.** The stock macOS `radia.so` was built without MPI. `rad.UtiMPI('on')` then prints "MPI is not supported in this version of code" and returns -1 in every process, so `mpiexec -n 4` just runs the same job four times.

**Tested environment**

| Item | Value |
| --- | --- |
| Machine | Intel MacBook Pro (x86\_64), macOS 15 (Darwin 24.6) |
| Compiler | Apple clang 17.0.0 (Xcode Command Line Tools) |
| MPI | Homebrew Open MPI 5.0.11 with pmix 6.1.0 (5.0.7 with pmix 5.0.6 could not start 2+ processes) |
| Python | conda env `radia` (Python 3.12.13) and pyenv 3.12.4 |
| mpi4py | 4.1.2 (conda env), 4.0.1 (pyenv) |
| Radia source | `~/Downloads/Radia-master` (hidecode221b fork of ochubar/Radia) |
| FFTW | prebuilt `ext_lib/libfftw.a` (FFTW 2.1.5, x86\_64) |

**Verified result of the MPI build**

- `radia.cpython-312-darwin.so` links `/usr/local/opt/open-mpi/lib/libmpi.40.dylib` (checked with `otool -L`).
- `rad.UtiMPI('on')` returns rank 0 with no warning.
- `Bz0` from the hybrid-undulator test = 0.910976 T, identical to the non-MPI build.
- `RADIA_Example01.py` prints the expected `[0.12737, 0.028644, 0.077505]`.
- `mpiexec -n 4` (9 Oct 2026, after the Open MPI upgrade): field at 561 points in 0.10 s vs 0.25 s with 1 process. Largest difference over all points 4.8e-9 T (peak field 1.19 T).

**The whole procedure at a glance**

1. Install the toolchain and a Python env (Prerequisites).
2. Install Open MPI and prove it can start 2+ processes (Step 1).
3. Apply the macOS build changes (Step 2).
4. Build: `make MODE=mpi_mac PYTHON=<python>` (Step 3).
5. Verify serial, then parallel (Step 4).

## Prerequisites

You need a C/C++ compiler, `make`, Homebrew, and one Python environment that you also use to run Radia. Run each block in Terminal.

1. **Command Line Tools (compiler, make, ar, otool).**

   ```bash
   xcode-select --install          # installs Apple clang, make, ar, otool
   clang --version                 # check: should print "Apple clang version ..."
   ```
2. **Homebrew** (package manager, needed for Open MPI and cmake). Install from https://brew.sh, then:

   ```bash
   brew --version                  # check Homebrew works
   brew install cmake wget         # only needed if you must rebuild FFTW (make fftw)
   ```
3. **Check the CPU type.** This guide is for Intel Macs; the bundled `ext_lib/libfftw.a` is x86\_64 only.

   ```bash
   uname -m                        # x86_64 = Intel. arm64 = Apple silicon: run "make all" to rebuild FFTW too
   lipo -info ext_lib/libfftw.a    # must match uname -m
   ```
4. **Python environment.** Build Radia with the same Python version you run it with. The module name encodes the version (`radia.cpython-312-darwin.so` = Python 3.12).

   ```bash
   conda activate radia            # your env; any 3.x env works
   python --version                # note the version, e.g. 3.12.x
   python -m pip install numpy matplotlib setuptools   # build + plotting needs
   python -m pip install pyvista   # optional: geometry export/view (radia_vtk.py)
   ```

Convention used below: `<python>` means the full path of that interpreter, found with `which python` inside the activated env (here `/opt/miniconda3/envs/radia/bin/python`).

## Step 1 — Install a working MPI and test it before touching Radia

Prove that MPI itself can start 2 or more processes before building Radia. If this test fails, Radia's parallel runs will fail the same way, whatever you rebuild.

1. **Install Open MPI** (provides `mpicc`, `mpicxx`, `mpiexec`, `libmpi`).

   ```bash
   brew install open-mpi           # first install
   brew upgrade open-mpi           # later: also upgrades pmix, hwloc, libevent together
   brew outdated | grep -E "mpi|pmix|hwloc|libevent"   # should print nothing
   ```

   On Intel Macs Homebrew may build GCC and Open MPI from source (no prebuilt bottles). Expect several hours (about 4.5 hours on this MacBook on 9 Oct 2026); let it finish.
2. **Check the compiler wrapper flags** (the Radia build reads these).

   ```bash
   mpicxx --showme:compile         # include flags, e.g. -I/usr/local/Cellar/open-mpi/5.0.x/include
   mpicxx --showme:link            # link flags, e.g. -L... -lmpi
   mpiexec --version               # Open MPI version that will launch jobs
   ```
3. **C hello-world test** (no Python, no Radia: isolates MPI problems).

   ```bash
   cat > /tmp/mpi_hello.c <<'EOF'
   #include <mpi.h>
   #include <stdio.h>
   int main(int c, char** v){ int r, s; MPI_Init(&c, &v);
     MPI_Comm_rank(MPI_COMM_WORLD, &r); MPI_Comm_size(MPI_COMM_WORLD, &s);
     printf("rank %d of %d\n", r, s); MPI_Finalize(); }
   EOF
   mpicc /tmp/mpi_hello.c -o /tmp/mpi_hello   # compile with the MPI wrapper
   mpiexec -n 4 /tmp/mpi_hello                 # expect 4 lines: rank 0..3 of 4
   ```
4. **mpi4py test** (needed only for the mpi4py-style scripts).

   ```bash
   python -m pip install --force-reinstall --no-cache-dir mpi4py   # builds against the current Open MPI
   mpiexec -n 4 python -c "from mpi4py import MPI; c=MPI.COMM_WORLD; print(c.Get_rank(), 'of', c.Get_size())"
   ```

**Pass criterion:** every process prints "of 4". If you see "rank 0 of 1" plus `PML add procs failed`, the Open MPI install is broken or half-upgraded. This was the state on 8 Oct 2026 with Open MPI 5.0.7. The upgrade to 5.0.11 (pmix 6.1.0) fixed it on 9 Oct 2026; it built from source (GCC 16.2, then Open MPI) for about 4.5 hours.

**Faster alternative to Homebrew:** a prebuilt conda-forge MPI inside the env (`conda install -c conda-forge openmpi mpi4py`). If you use it, Radia must be built with that env's `mpicxx` first in `PATH`, and run with that env's `mpiexec`. Never mix two MPI installs in one build or run.

## Step 2 — Apply the macOS build changes

Five edits make the MPI build work on macOS. They are already applied in `~/Downloads/Radia-master`. Re-apply them only if you start again from a fresh download of the Radia source.

| # | File | Change | Why |
| --- | --- | --- | --- |
| 1 | `cpp/gcc/Makefile` | New `MODE=mpi_mac`: adds `$(shell mpicxx --showme:compile)` and `-D_WITH_MPI` to `LIBCFLAGS` | The stock `mpi` mode hard-codes Linux paths (`/usr/lib/openmpi/include`) |
| 2 | `cpp/gcc/Makefile` | On Darwin, `radsbdrc.o` is built with `-O1` | Apple clang 17 segfaults on `radsbdrc.cpp` at `-O2`/`-O3`, with or without MPI |
| 3 | `cpp/py/setup.py` | New `mpi_mac` branch: compile and link flags come from `mpicxx --showme:compile/link` | The stock `mpi` mode links `mpi_cxx`, which Open MPI 5 no longer ships |
| 4 | `cpp/py/Makefile` | Copies the module under its own name and as `radia.so`; adds `PYTHON ?= python3` | Python imports `radia.cpython-3XX-darwin.so` before `radia.so`, so a stale versioned file would shadow the new build |
| 5 | `cpp/src/core/radapl1.cpp` line 2389, `radapl2.cpp` line 1697 | Add `(int)` casts in `int Dims[] = {...}` | Modern clang (and MSVC) reject narrowing `long` to `int` in brace initialisers. The radapl1 line is compiled only with `_WITH_MPI` |

**Edit 1 — `cpp/gcc/Makefile`, inside the `MODE` block** (after the `mpi_nersc` case; add one extra `endif` at the end):

```makefile
ifeq ($(MODE), mpi_mac)
#macOS with Homebrew (or any) Open MPI / MPICH: include paths are taken from the MPI compiler wrapper
LIBCFLAGS += $(shell mpicxx --showme:compile 2>/dev/null || mpicxx -compile_info | cut -d' ' -f2-) -D_WITH_MPI
else
```

`mpicxx --showme:compile` is Open MPI syntax; the `-compile_info` fallback covers MPICH.

**Edit 2 — `cpp/gcc/Makefile`, before the `%.o:` pattern rules:**

```makefile
#Apple clang 17 crashes (segfault) compiling radsbdrc.cpp at -O2/-O3; build this file at -O1 on macOS
ifeq ($(UNAME_S),Darwin)
radsbdrc.o: LIBCFLAGS += -O1
endif
```

This is a target-specific variable. The later `-O1` overrides the earlier `-O3` for that one file only.

**Edit 3 — `cpp/py/setup.py`, inside `if 'MODE' in os.environ:`** (before `elif sMode == '0':`):

```python
    elif sMode == 'mpi_mac': #macOS with Homebrew Open MPI (5.x has no mpi_cxx library; C API only)
        import shlex, subprocess
        def mpi_flags(opt):
            return shlex.split(subprocess.check_output(['mpicxx', '--showme:' + opt]).decode())
        ext_kwargs.update({
            'extra_compile_args': mpi_flags('compile') + ['-D_WITH_MPI'],
            'extra_link_args': mpi_flags('link')})
```

**Edit 4 — `cpp/py/Makefile`** (whole file; recipe lines must start with a TAB):

```makefile
.PHONY: python clean

MODE ?= 0
PYTHON ?= python3

python: radia.so

radia.so:
	MODE=$(MODE) $(PYTHON) setup.py build_ext --build-lib='../gcc'
	for f in ../gcc/radia*.so; do cp $$f ../../env/radia_python/; done
	cp ../gcc/radia*.so ../../env/radia_python/radia.so
	rm -rf build

clean:
	rm -rf build
	rm -f ../gcc/radia*.so
	rm -f ../../env/radia_python/radia*.so
```

**Edit 5 — the two casts:**

```cpp
// cpp/src/core/radapl1.cpp, line ~2389
int Dims[] = { (int)nData };
// cpp/src/core/radapl2.cpp, line ~1697
int Dims[] = { (int)InnerCount, (int)Np};
```

**Why only the C API matters:** Radia's MPI code (`radapl1/2/3.cpp`, `radintrc.cpp`) calls only plain C functions such as `MPI_Init`, `MPI_Bcast`, `MPI_Send` and `MPI_Barrier`. No C++ MPI bindings are needed, so it builds against Open MPI 5, MPICH or MS-MPI.

## Step 3 — Build

One command builds the C++ core and the Python module with MPI. Back up the working binaries first, so you can always roll back.

1. **Back up the current binaries.**

   ```bash
   cd ~/Downloads/Radia-master
   B=backup_$(date +%Y%m%d); mkdir -p $B
   cp -p cpp/gcc/libradia.a cpp/gcc/radia*.so env/radia_python/radia*.so $B/
   ```
2. **(Only if needed) Build FFTW 2.1.5.** Skip this on Intel Macs: `ext_lib/libfftw.a` is already there. Needed on Apple silicon or if `libfftw.a` is missing. It downloads FFTW, so you must be online.

   ```bash
   make fftw                       # -> ext_lib/libfftw.a (static, single-precision FFTW 2)
   ```
3. **Build core + Python module with MPI.**

   ```bash
   conda activate radia
   make MODE=mpi_mac PYTHON=$(which python) 2>&1 | tee build_mpi.log
   ```

   What this runs (top-level `Makefile`, default target `nofftw` = `core` + `pylib`):
   - `core`: `cd cpp/gcc; make clean lib`. Compiles \~36 `.cpp` files with `-O3 -D_WITH_MPI -I<mpi include>`, then archives them into `cpp/gcc/libradia.a`.
   - `pylib`: `cd cpp/py; make python`. Runs `MODE=mpi_mac <python> setup.py build_ext --build-lib=../gcc`, which compiles `radpy.cpp` and links `libradia.a + libfftw.a + libmpi` into `radia.cpython-3XX-darwin.so`. The Makefile then copies it to `env/radia_python/` under both names.
   - `MODE` and `PYTHON` given on the command line reach both sub-makes automatically.
   - Build time: about 1–2 minutes.
4. **Check the build.**

   ```bash
   grep -c "D_WITH_MPI" build_mpi.log                    # > 0: MPI flag was used
   grep -iE "error" build_mpi.log                         # should print nothing
   otool -L env/radia_python/radia.cpython-3*-darwin.so   # must list .../open-mpi/lib/libmpi.40.dylib
   ```

**Rebuild after an Open MPI upgrade.** The module links `/usr/local/opt/open-mpi/lib/libmpi.40.dylib`, a stable path that survives minor upgrades (5.0.7 → 5.0.11). A rebuild is needed only after a major ABI change (e.g. Open MPI 6), or if `import radia` reports a missing `libmpi`.

**Build without MPI (back to stock).** `make MODE=0 PYTHON=$(which python)`, or just `make`.

## Step 4 — Verify

Check in this order: import, serial MPI call, physics unchanged, then parallel. Run everything from `env/radia_python` so Python finds the new module.

```bash
cd ~/Downloads/Radia-master/env/radia_python
```

| # | Command | Expected (result 8–9 Oct 2026) | Checks |
| --- | --- | --- | --- |
| 1 | `python -c "import radia; print(radia.__file__)"` | `.../env/radia_python/radia.cpython-312-darwin.so` | The new module is the one imported |
| 2 | `python -c "import radia as r; print(r.UtiMPI('on')); r.UtiMPI('off')"` | `0`, no warning (passed) | Radia was compiled with `_WITH_MPI` |
| 3 | `python RADIA_Example01.py` | `[0.12737, 0.028644, 0.077505]` (passed) | Core physics unaffected |
| 4 | `python RADIA_TestParallel01a_mpi4py.py --no-plot --no-display` | `Parallelization: Radia (built with MPI)`, `Bz0 = 0.910976 T` (passed) | MPI build matches the non-MPI result |
| 5 | `mpiexec -n 4 /tmp/mpi_hello` | 4 lines "of 4" (passed with Open MPI 5.0.11) | MPI runtime works (Step 1) |
| 6 | `mpiexec -n 4 python RADIA_TestParallel01a.py` | Banner printed once, no warning, field time 0.06 s to 0.01 s (passed) | Radia's own MPI (C++ init) |
| 7 | `mpiexec -n 4 python RADIA_TestParallel01a_mpi4py.py --no-plot` | `Number of processes: 4`, `Bz0 = 0.9109764 T`, field time 0.25 s to 0.10 s (passed) | mpi4py init + Radia MPI |

With 4 processes, `Bz0` and the field values differ from the serial run only in the 8th–9th digit (largest difference 4.8e-9 T), because partial sums are added in a different order. Use `--no-plot` for unattended runs, because the matplotlib window blocks until it is closed.

**Speed check.** Compare the "Field ... was calculated in" time for `-n 1` and `-n 4`. The default test has only 561 points (0.35 s), so MPI start-up can outweigh the gain. Raise `nyPer` or `nPer` in the script to see a real speed-up.

## Running parallel scripts

Radia's MPI and mpi4py run on the same MPI library (Open MPI on the Mac, MS-MPI on Windows). They differ in who starts MPI and who can use the processes: Radia alone, or your Python code too. Use exactly one mode per script.

|  | Radia starts MPI | mpi4py starts MPI, Radia joins | mpi4py only, task-parallel |
| --- | --- | --- | --- |
| Code at the top | `rank = rad.UtiMPI('on')` | `from mpi4py import MPI`; `rank = MPI.COMM_WORLD.Get_rank()`; `rad.UtiMPI('in')` | `from mpi4py import MPI`; `comm = MPI.COMM_WORLD`; `rank = comm.Get_rank()` (no `UtiMPI`) |
| Who starts MPI | Radia's C++ code (`MPI_Init`) | mpi4py | mpi4py |
| Needs | MPI-built Radia | MPI-built Radia + mpi4py on the same MPI | mpi4py; any Radia build |
| What runs in parallel | Inside Radia: interaction matrix (`RlxPre`), relaxation (`RlxAuto`, `Solve`), `rad.Fld` on a point list | Same as left, at the same speed | Your own loop: each process runs a whole serial Radia model on its share of cases |
| Python can exchange data between processes | No; only the rank (and `UtiMPI('share')`) | Yes: `bcast`, `scatter`, `gather`, `send`/`recv`, `Barrier` | Yes, same as middle |
| Ends with | `rad.UtiMPI('off')` (`MPI_Finalize`) | `rad.UtiMPI('off')` | Nothing; mpi4py finalizes at exit |
| Best for | One large model | One large model plus your own MPI logic | Parameter scans: gaps, tolerances, optimisation |
| Example script | `RADIA_TestParallel01.py` | `RADIA_TestParallel01_mpi4py.py` | `RADIA_TestParallel01b_mpi4py.py` (gap scan); RADIA\_TestParallel01c\_mpi4py.py (design scan, optimization) |

**Task-parallel pattern.** Independent cases need no communication while they compute, so this mode usually scales better than splitting one `rad.Solve`. Never also call `rad.UtiMPI('in')` here: Radia would expect every process to make the same calls on the same model, and the run hangs.

```python
from mpi4py import MPI
comm = MPI.COMM_WORLD; rank = comm.Get_rank(); size = comm.Get_size()
gaps = [4 + i for i in range(17)]                 # mm
my_res = [run_radia_model(g) for g in gaps[rank::size]]   # round-robin share, serial Radia
all_res = comm.gather(my_res, root=0)             # collect on rank 0
if rank == 0:
    results = sorted(r for lst in all_res for r in lst)
```

**Check that mpi4py and `mpiexec` use the same MPI.** A conda-forge mpi4py can bring its own Intel MPI or MPICH. Then each process starts as its own rank 0 and nothing runs in parallel.

```bash
mpiexec -n 2 python -c "from mpi4py import MPI; print(MPI.COMM_WORLD.Get_rank(), MPI.Get_library_version()[:20])"
```

Expect ranks 0 and 1, and "Open MPI" on the Mac or "Microsoft MPI" on Windows.

### Design scans and optimization (RADIA\_TestParallel01c\_mpi4py.py)

`RADIA_TestParallel01c_mpi4py.py` extends the gap scan to any design variable: gap, magnet remanence Br, and pole and magnet dimensions. For every design it reports the peak field, K, and the vertical force between the jaws. It uses the task-parallel mode: each process evaluates whole designs serially, and there is no `UtiMPI` call.

```bash
mpiexec -n 8 python RADIA_TestParallel01c_mpi4py.py scan --quick       # test the set-up in about a minute
mpiexec -n 8 python RADIA_TestParallel01c_mpi4py.py scan                # every combination in SCAN
mpiexec -n 8 python RADIA_TestParallel01c_mpi4py.py optimize            # differential evolution over OPT['vars']
```

Options: `--quick` (coarse 3-period model), `--no-plot`, `--out <folder>` (default `design_results`). `optimize` needs scipy (`python -m pip install scipy`).

**Protocol**

1. **Set the base design** in `BASE`. Any numeric key there can be varied.
2. **Scan** to map the design space. List values in `SCAN`, e.g. `{'gap': [4, 6, 8, 10], 'magBr': [1.25, 1.40], 'poleWidth': [25, 30]}` gives 16 designs. Rank 0 writes `scan_results.csv` and `scan.png`.
3. **Optimize** inside the promising region. Give ranges in `OPT['vars']`, fixed values in `OPT['fixed']` (e.g. the operating gap and `nPer: 5` for speed), and the goal. Rank 0 runs scipy's differential evolution; each generation's candidates are broadcast to all processes, evaluated in parallel, and gathered back. Output: `optimize_history.csv`, `optimize_best.json`, `optimize_convergence.png`.
4. **Check the winner** at full length. With `final_check: True`, the best design is re-run with the `BASE` `nPer`.
5. **Run `--quick` first** after any change: same code path, coarse model, results in about a minute.

| Variable (key in `BASE`) | Meaning | Unit |
| --- | --- | --- |
| `gap`, `gapOffset` | Magnetic gap; magnet retraction from the gap | mm |
| `magBr`, `magKsi` | Magnet remanence; susceptibilities (parallel, perpendicular), as a list | T; – |
| `poleWidth`, `poleThick`, `poleHeight`, `chPole` | Pole x, y (longitudinal), z; pole-tip chamfer | mm |
| `magWidth`, `magHeight` | Magnet x, z. Magnet thickness follows: `per/2 − poleThick − 2·air` | mm |
| `per`, `nPer`, `air` | Period, periods in the model, pole–magnet air gap | mm; –; mm |

**Outputs per design:** `Bz0` and `Bpeak` \[T\] on the axis over the central ±1 period; `K` = 0.934 · Bpeak\[T\] · period\[cm\]; `Fz_N` and `Fz_N_per_m`, the vertical force on the upper jaw (negative = attraction); `magVol_cm3`; relaxation iterations and times. Impossible geometries (e.g. magnet thickness ≤ 0.2 mm) are skipped with a message, not crashed.

**Goals** (edit `Cost()` for others): `objective: 'max_Bpeak'`, or `'target_K'` with `K_target`. Optional penalties: `Fz_max_N_per_m` (jaw-force limit) and `w_volume` (magnet volume cost per cm³).

**How the force is computed.** `rad.FldFrc(grp, box)` integrates the Maxwell stress tensor over a box enclosing the upper jaw only (z from gap/4 upward). This keeps Radia's top–bottom symmetry, so relaxation costs no extra time. On a 3-period test model at 8 mm gap, it gave −84.5 N. A model built as two separate jaws gave −82 to −84 N with `rad.FldEnrFrc(upper, lower, 'fz', [k,k,k])` at k = 2–5. The force step is often slower than relaxation in small models, so set `calcForce: False` when the force is not needed. Force per metre includes end effects of the finite model.

**Cost and speed.** Each design is a full relax-and-evaluate run, so total time ≈ designs × time per design ÷ processes. Differential evolution evaluates about `popsize × (number of variables)` designs per generation. Use a short model (`nPer` 3–5) for the search and the full length only for the final check. Tested on Linux with the `--quick` model and 2 processes: the 16-design scan took 45 s and a 36-design optimization 53 s.

**What the `UtiMPI` commands do** (from `radapl1.cpp`, `ProcMPI`):

- `'on'` — calls `MPI_Init`, then returns this process's rank (0, 1, 2 …).
- `'in'` — MPI was already started (by mpi4py); only reads the rank and size.
- `'barrier'` — `MPI_Barrier`: every process waits here until all arrive.
- `'share'`, with data and optional rankFrom/rankTo — broadcasts or sends a list of numbers between processes.
- `'off'` — `MPI_Finalize`.
- In a non-MPI build, every command prints "MPI is not supported…" and `'on'`/`'in'` return -1.

**Writing scripts**

- Print and plot only on `rank == 0`; every rank runs the same script.
- Run with `mpiexec -n <N> python script.py`. `N` = number of physical cores or fewer.
- `rad.ObjDrwOpenGL` is not implemented on macOS. It prints `RuntimeError: This function is not implemented on that platform.` but does not raise, so `try/except` cannot catch it. Skip it when `sys.platform == 'darwin'` and export VTK instead (`radia_vtk.exportGeometryToVTK(obj, name)`, needs pyvista). On Windows it works.
- **Pitfall found on 8 Oct 2026:** `rad.MatLin({0.05, 0.15}, Br)` (a Python set) or a tuple is silently read as susceptibility `[0, 0]`. Always pass a list: `rad.MatLin([0.05, 0.15], Br)`. In the hybrid-undulator test this changed `Bz0` from 0.9507 T (wrong) to 0.9110 T.
- `RADIA_TestParallel01a_mpi4py.py` (revised 8 Oct 2026) detects the build itself. With MPI-built Radia it uses Radia's parallel code; with a non-MPI build it splits the field points across processes with mpi4py; without mpi4py it runs serially. Options: `--no-plot`, `--no-display`.

## Troubleshooting

Every row below was seen during the 8 Oct 2026 build, except the last three, which come from the repository readme.

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Warning: MPI is not supported in this version of code` and every process acts as rank 0 | Radia module built without `_WITH_MPI` | Rebuild with `MODE=mpi_mac`. Check that `radia.__file__` points to the new file |
| New build ignored; still the old behaviour | Python imports `radia.cpython-3XX-darwin.so` before `radia.so` | Copy the build to both names (Edit 4) or delete the stale versioned file |
| `error: non-constant-expression cannot be narrowed from type 'long' to 'int'` | Newer clang is stricter in MPI-only code | Edit 5 casts |
| `clang: error: unable to execute command: Segmentation fault: 11` on `radsbdrc.cpp` | Apple clang 17 optimizer bug at `-O2`/`-O3` | Edit 2 (`-O1` for that file) |
| `MPI_INIT failed … PML add procs failed`; process 0 says size 1 | Broken or half-upgraded Open MPI (pmix/hwloc/libevent out of step). Seen with 5.0.7 + pmix 5.0.6; fixed on 9 Oct 2026 by upgrading to 5.0.11 + pmix 6.1.0 | `brew upgrade open-mpi`, then re-run the C hello-world test. Still failing: `brew reinstall open-mpi pmix hwloc libevent`, or switch to conda-forge `openmpi` |
| mpi4py import error or a version mismatch after an Open MPI upgrade | mpi4py compiled against the old MPI | `python -m pip install --force-reinstall --no-cache-dir mpi4py` |
| `RuntimeError: This function is not implemented on that platform.` | `ObjDrwOpenGL` has no macOS viewer | Skip it on macOS; export VTK (`radia_vtk.py`) |
| `brew upgrade open-mpi` runs for hours | Intel Mac: Homebrew builds GCC/Open MPI from source | Wait, or use conda-forge prebuilt `openmpi` |
| `ld: library not found for -lfftw` | `ext_lib/libfftw.a` missing or wrong arch | `make fftw` (needs cmake, wget, internet) |
| `fatal error: 'fpu_control.h' file not found` | Linux-only header in `triangle.c` | Already commented out in this fork (see readme) |
| macOS blocks `radia.cpython-*.so` ("developer cannot be verified") | Gatekeeper quarantine on downloaded binaries | System Settings → Privacy & Security → Allow Anyway, or `xattr -d com.apple.quarantine <file>` |

## Windows — tested build with MS-MPI and setup\_win\_mpi.py

On Windows, one script, `setup_win_mpi.py`, compiles the Radia core with `_WITH_MPI`, links Microsoft MPI (MS-MPI) and installs the module for the active Python under its version-tagged name, e.g. `radia.cp314-win_amd64.pyd`. A module works only with the Python version it was built for, so rebuild after every Python upgrade; builds for different versions can sit side by side. No source edits are needed. The Visual Studio solution is not used: its `RadiaPython` project stops at Python 3.8.

| Tested | Python | Compiler | MPI | Result |
| --- | --- | --- | --- | --- |
| 28 Oct 2026 | 3.14.9 (conda env `radia`) | Visual Studio 2026 Community, MSVC 14.50 | MS-MPI 10.1.1 | Rebuilt after a conda reinstall; 2 ranks, Radia MPI on |
| 9 Oct 2026 | 3.12 (conda env `radia312`) | Visual Studio 2026 Community, MSVC 14.50 | MS-MPI | MPI warning gone; `RADIA_TestParallel01.py` and the gap scan run across processes |

### Steps

1. **Install MS-MPI, both files** from Microsoft: `msmpisetup.exe` (runtime: `mpiexec`, `msmpi.dll`) and `msmpisdk.msi` (SDK: sets `MSMPI_INC`, `MSMPI_LIB64`). Then open a new terminal and check:

   Download both from the [Microsoft MPI v10.1.3 page on the Microsoft Download Center](https://www.microsoft.com/en-us/download/details.aspx?id=105289) (click **Download**, tick both files). Mirror: [Microsoft-MPI releases on GitHub](https://github.com/microsoft/Microsoft-MPI/releases) (assets `msmpisetup.exe` and `msmpisdk.msi`).

   ```powershell
   $env:MSMPI_INC; $env:MSMPI_LIB64    # both must print a folder
   where.exe mpiexec                    # first line must be ...\Microsoft MPI\Bin\mpiexec.exe (in PowerShell 'where' alone is a different command)
   ```
2. **Prepare the Python env.** Open PowerShell (or "Developer PowerShell for VS" if setuptools reports "Microsoft Visual C++ 14.0 or greater is required"; it normally finds Visual Studio on its own). Use a standard CPython build, not the free-threaded "3.14t". Install mpi4py with pip, not conda, so it uses MS-MPI:

   ```powershell
   conda activate radia
   python --version                     # the module will be built for exactly this version
   python -m pip install -U setuptools
   python -m pip install numpy matplotlib scipy mpi4py
   ```
3. **Build.** Copy `setup_win_mpi.py` (listing below) into `<Radia>\cpp\py\` and run:

   ```powershell
   cd C:\Users\hideki\documents\radia-master\cpp\py
   Remove-Item -Recurse -Force build -ErrorAction SilentlyContinue   # clean rebuild
   python setup_win_mpi.py build_ext --inplace
   ```

   It compiles the 35 core sources with the `RadiaLib Release_mpi|x64` macros plus `_WITH_MPI`, links `msmpi.lib`, `ext_lib\fftw64_f.lib` and `GlutViewer64.lib`, and copies the result to `env\radia_python\radia.cp3XX-win_amd64.pyd`. It ends with `Installed MPI build -> ...`. A previous build for the same version is kept as `.bak`; builds for other versions and a plain `radia.pyd` are left alone, because Python loads the tagged file for its own version first.
4. **Verify** from the folder you run scripts in:

   ```powershell
   cd C:\Users\hideki\documents\radia-master\env\radia_python
   python -c "import radia; print(radia.__file__)"     # must end in radia.cp3XX-win_amd64.pyd
   @'
   from mpi4py import MPI
   import radia as rad
   comm = MPI.COMM_WORLD
   print('rank', comm.Get_rank(), 'of', comm.Get_size(), '| UtiMPI:', rad.UtiMPI('in'),
         '| MPI:', MPI.Get_library_version()[:20], '| module:', rad.__file__)
   '@ | Set-Content check_mpi.py
   mpiexec -n 2 python check_mpi.py
   ```

   Expect `rank 0 of 2` and `rank 1 of 2`, `UtiMPI` returning the rank, "Microsoft MPI", and no warning (28 Oct 2026: `Microsoft MPI 10.1.1`). A test file avoids PowerShell mangling the nested quotes of a long `mpiexec ... python -c "..."` line; keep `check_mpi.py` and rerun it after any rebuild or env change.
5. **Run.** Use at most the number of physical cores (PowerShell: `Get-CimInstance Win32_Processor | Select NumberOfCores, NumberOfLogicalProcessors`):

   ```powershell
   mpiexec -n 8 python RADIA_TestParallel01.py           # one model, Radia splits Solve and Fld
   mpiexec -n 8 python RADIA_TestParallel01b_mpi4py.py   # gap scan, one gap per process
   mpiexec -n 8 python RADIA_TestParallel01c_mpi4py.py scan   # design scan / optimize
   ```

**Which parallel mode.** `rad.UtiMPI('on')` lets Radia start MPI and split one relaxation or field-point list across processes. With mpi4py, a script can instead split its own work, such as one gap per process. In that case it must not call `rad.UtiMPI('in')`, or the processes wait on each other and hang. Edits 1–5 are not needed on Windows: Edits 1–4 are Mac build files, and MSVC accepts the `long` → `int` initialisers of Edit 5 because both types are 32-bit there.

### The build script

Save as `<Radia>\cpp\py\setup_win_mpi.py`. Set `RADIA_NO_GLUT=1` before building to leave out the OpenGL viewer (`rad.ObjDrwOpenGL`).

```python
"""
Build Radia's Python module (radia.cp3XX-win_amd64.pyd) on Windows WITH MPI support (MS-MPI).
The module works only with the Python version it is built for: rebuild after a Python upgrade.

Place this file in  <Radia>\\cpp\\py\\  and run, from PowerShell (or Developer PowerShell /
x64 Native Tools prompt) with your conda env (e.g. radia) activated:

    python setup_win_mpi.py build_ext --inplace

Requirements:
  * Visual Studio 2019 or later (or Build Tools) with "Desktop development with C++"
  * setuptools (python -m pip install -U setuptools); standard CPython, not free-threaded "t" builds
  * Microsoft MPI: BOTH msmpisetup.exe (runtime, gives mpiexec + msmpi.dll)
    and msmpisdk.msi (SDK, sets MSMPI_INC / MSMPI_LIB64)

Options (environment variables):
  RADIA_NO_GLUT=1   build without the OpenGL viewer (rad.ObjDrwOpenGL),
                    use if linking GlutViewer64.lib gives errors
"""
import os, sys, glob, shutil
from setuptools import setup, Extension
from setuptools.command.build_ext import build_ext

if sys.platform != 'win32':
    sys.exit('This script is for Windows. On Linux use:  make all MODE=mpi  (top-level Radia Makefile)')

HERE = os.path.dirname(os.path.abspath(__file__))          # <Radia>/cpp/py
CPP  = os.path.abspath(os.path.join(HERE, '..'))           # <Radia>/cpp
ROOT = os.path.abspath(os.path.join(CPP, '..'))            # <Radia>
SRC  = os.path.join(CPP, 'src')
EXT_LIB = os.path.join(ROOT, 'ext_lib')
OUT_DIR = os.path.join(ROOT, 'env', 'radia_python')

# ---- MS-MPI SDK ------------------------------------------------------------
MSMPI_INC   = os.environ.get('MSMPI_INC')
MSMPI_LIB64 = os.environ.get('MSMPI_LIB64')
if not MSMPI_INC or not MSMPI_LIB64:
    sys.exit('MSMPI_INC / MSMPI_LIB64 not set. Install the MS-MPI SDK (msmpisdk.msi) '
             'and open a NEW terminal so the variables are picked up.')
for p in (MSMPI_INC, MSMPI_LIB64):
    if not os.path.isdir(p):
        sys.exit('MS-MPI path not found: ' + p)

use_glut = os.environ.get('RADIA_NO_GLUT', '0') != '1'

# ---- Core library sources (same list as cpp/vc/RadiaLib.vcxproj) -----------
core = ['radapl1', 'radapl2', 'radapl3', 'radapl4', 'radapl5', 'radapl6', 'radapl7',
        'radarccu', 'radcast', 'radexpgn', 'radflm', 'radg3d', 'radg3dgr', 'radgroup',
        'radinter', 'radintrc', 'radiobuf', 'radmamet', 'radmater', 'radplnr1', 'radplnr2',
        'radptrj', 'radrec', 'radrlmet', 'radsbdac', 'radsbdep', 'radsbdrc', 'radsbdvp',
        'radsend', 'radvlpgn']
lib_sources = [os.path.join(SRC, 'core', c + '.cpp') for c in core] + [
    os.path.join(SRC, 'ext', 'auxparse', 'auxparse.cpp'),
    os.path.join(SRC, 'ext', 'genmath', 'gmfft.cpp'),
    os.path.join(SRC, 'ext', 'genmath', 'gmtrans.cpp'),
    os.path.join(SRC, 'ext', 'triangle', 'triangle.c'),
    os.path.join(SRC, 'lib', 'radentry.cpp'),
]
missing = [s for s in lib_sources if not os.path.isfile(s)]
if missing:
    sys.exit('Missing sources (is this file in <Radia>\\cpp\\py ?):\n  ' + '\n  '.join(missing))

lib_include = [os.path.join(SRC, d) for d in
               ('core', 'lib', 'ext\\triangle', 'ext\\auxparse', 'ext\\genmath', 'ext\\glut_viewer')]
lib_include += [MSMPI_INC, os.path.join(MSMPI_INC, 'x64')]

# Macros of RadiaLib "Release_mpi|x64"
lib_macros = [(m, None) for m in
              ('WIN32', '_WINDOWS', 'NDEBUG', '_LIB', 'ALPHA__LIB__', 'FFTW_ENABLE_FLOAT',
               '_CRT_SECURE_NO_DEPRECATE', 'NO_TIMER', 'ANSI_DECLARATORS', 'TRILIBRARY',
               '_GM_WITHOUT_BASE', '_WITH_MPI')]
if use_glut:
    lib_macros.append(('_WITH_GLUT', None))

# /MT to match the prebuilt ext_lib/*.lib (built with static CRT), as in the VS projects
CFLAGS = ['/O2', '/MT', '/EHsc', '/wd4996', '/wd4244', '/wd4267', '/wd4305']


class BuildRadiaMPI(build_ext):
    """Compile the Radia core with its own macros, then the Python wrapper."""
    def build_extension(self, ext):
        tmp = os.path.join(self.build_temp, 'radia_core')
        print('Compiling Radia core with _WITH_MPI (%d files)...' % len(lib_sources))
        objs = self.compiler.compile(lib_sources, output_dir=tmp, macros=lib_macros,
                                     include_dirs=lib_include, extra_postargs=CFLAGS)
        ext.extra_objects = list(objs) + list(ext.extra_objects or [])
        build_ext.build_extension(self, ext)

    def run(self):
        build_ext.run(self)
        # Copy the result to env/radia_python under Python's version-tagged name,
        # e.g. radia.cp314-win_amd64.pyd. Python loads the tagged file for its own
        # version first, so builds for several Python versions can sit side by side,
        # and a plain radia.pyd (any version) is only used when no tagged file matches.
        name = self.get_ext_filename('radia')        # radia.cp3XX-win_amd64.pyd
        built = os.path.join(HERE, name)
        if not os.path.isfile(built):
            built = os.path.join(self.build_lib, name)
        if os.path.isfile(built):
            dst = os.path.join(OUT_DIR, name)
            if os.path.isfile(dst):
                shutil.copy2(dst, dst + '.bak')
            shutil.copy2(built, dst)
            print('\nInstalled MPI build ->', dst)


libs = ['msmpi', 'fftw64_f', 'version', 'user32', 'gdi32', 'advapi32', 'shell32']
if use_glut:
    libs += ['GlutViewer64', 'comdlg32', 'opengl32', 'glu32', 'winmm']  # comdlg32: GetSaveFileNameA

radia = Extension(
    'radia',
    sources=[os.path.join(SRC, 'clients', 'python', 'radpy.cpp')],
    include_dirs=[os.path.join(SRC, 'lib'), os.path.join(SRC, 'ext', 'auxparse'),
                  os.path.join(SRC, 'clients', 'python')],
    # macros of RadiaPython.vcxproj
    define_macros=[(m, None) for m in ('ALPHA_NONE', 'WIN32', 'NDEBUG', '_WINDOWS', '_WINDLL',
                                       '_CRT_SECURE_NO_WARNINGS')],
    library_dirs=[MSMPI_LIB64, EXT_LIB],
    libraries=libs,
    extra_compile_args=CFLAGS,
    extra_link_args=['/NODEFAULTLIB:msvcrt.lib', '/IGNORE:4098'],
)

setup(name='radia', version='1.0', description='Radia (MPI build, Windows)',
      ext_modules=[radia], cmdclass={'build_ext': BuildRadiaMPI})
```

### Windows troubleshooting

The first two rows were hit during the 9 Oct 2026 build.

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ImportError: DLL load failed while importing radia: The specified module could not be found.` | The module was built for another Python version (seen 28 Oct 2026: a 3.12 `radia.pyd` after the env was reinstalled with 3.14.9), or `msmpi.dll` is missing | Rebuild for the current Python (Steps 2–3). `dumpbin /dependents <module>` names the `python3XX.dll` it needs; `python -c "import ctypes; ctypes.WinDLL('msmpi.dll')"` tests MS-MPI |
| `LNK2001: unresolved external symbol __imp_GetSaveFileNameA` in `GlutViewer64.lib` | The OpenGL viewer needs `comdlg32.lib` | Fixed in the script above; or build with `RADIA_NO_GLUT=1` |
| `Warning: MPI is not supported in this version of code` after a successful build | Python loads an old non-MPI module: another Radia folder, `site-packages`, or an older tagged `radia.cp3XX-win_amd64.pyd` for the same version | Check `radia.__file__`; remove or rename the stale file |
| `rmdir /s /q build` → `A positional parameter cannot be found that accepts argument '/q'` | cmd syntax typed in PowerShell | `Remove-Item -Recurse -Force build` |
| `Argument expected for the -c option`, printed once per process | The code after `python -c` was lost, often to PowerShell quoting | Put the code in a file (`check_mpi.py`, Step 4) |
| `MSMPI_INC / MSMPI_LIB64 not set` | SDK not installed, or terminal opened before installing | Install `msmpisdk.msi`, open a new terminal |
| Every process prints rank 0 | `mpiexec` or mpi4py uses Intel MPI or MPICH from conda | Install mpi4py with pip; call MS-MPI's `mpiexec` by full path; `MPI.Get_library_version()` must say Microsoft MPI |
| mpi4py gap scan hangs | Script splits its own work and also calls `rad.UtiMPI('in')` | Remove the `UtiMPI` call from task-parallel scripts |
| No speed-up | `-n 1`, or more processes than physical cores | Use `-n` up to the physical core count |

### Mac ↔ Windows mapping

| Stage | Intel Mac | Windows (x64) |
| --- | --- | --- |
| Compiler | Xcode CLT, Apple clang | Visual Studio, "Desktop development with C++" (tested: VS 2026, MSVC 14.50) |
| MPI | Homebrew `open-mpi` | MS-MPI runtime + SDK |
| Build | `make MODE=mpi_mac` | `python setup_win_mpi.py build_ext --inplace` |
| Source edits | Edits 1–5 | None |
| Installed module | `radia.cpython-312-darwin.so` and `radia.so` | `radia.cp3XX-win_amd64.pyd (one per Python version)` |
| Check linked MPI | `otool -L radia*.so` | `dumpbin /dependents radia.cp3XX-win_amd64.pyd` (`msmpi.dll`) |
| Geometry viewer | Not available; export VTK | `rad.ObjDrwOpenGL` works |

The Python scripts (`UtiMPI`, mpi4py, `rank == 0` printing) are the same on both systems. `RADIA_TestParallel01a_mpi4py.py` calls OpenGL on Windows and exports VTK only on macOS.

## Rollback, backups and file reference

The pre-MPI state was saved on 8 Oct 2026 in `~/Downloads/Radia-master/backup_nompi_20261008/`. Restoring it takes two copies:

```bash
cd ~/Downloads/Radia-master
cp -p backup_nompi_20261008/env_radia_python/radia*.so env/radia_python/      # non-MPI Python module
cp -p backup_nompi_20261008/cpp_gcc/libradia.a cpp/gcc/                       # non-MPI core library
```

To also undo the build-file edits, copy back `backup_nompi_20261008/cpp_gcc/Makefile`, and `build_files/{setup.py,Makefile,radapl1.cpp,radapl2.cpp}`, to their original locations. Keeping the edits is harmless: `MODE=0` builds exactly as before.

| Path (under `Radia-master/`) | Role |
| --- | --- |
| `Makefile` | Top level: `make` = core + pylib; `make fftw`; `make all` = clean + fftw + core + pylib |
| `cpp/gcc/Makefile` | Compiles the C++ core into `libradia.a`; `MODE` selects MPI flags |
| `cpp/py/setup.py` | Builds the Python extension from `radpy.cpp`; `MODE` selects MPI link flags |
| `cpp/py/Makefile` | Runs `setup.py` with `PYTHON`, copies the module into `env/radia_python/` |
| `cpp/src/core/radapl1.cpp` | `ProcMPI`: `UtiMPI` on/in/off/barrier/share |
| `cpp/vc/Radia.sln`, `RadiaLib.vcxproj`, `RadiaPython.vcxproj` | MS-MPI configs; source of the file list and macros in setup\_win\_mpi.py (not built directly) |
| `ext_lib/libfftw.a`, `ext_lib/fftw64_f.lib` | FFTW 2.1.5 for Mac / Windows |
| `env/radia_python/radia.cpython-312-darwin.so` | The module Python actually imports on macOS (MPI build since 8 Oct 2026) |
| `env/radia_python/RADIA_TestParallel01a_mpi4py.py` (`.orig` = before revision) | Parallel test script with auto-detection |
| `readme_mac_python.md` | Original macOS build notes for this fork |
