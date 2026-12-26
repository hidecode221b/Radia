"""
Build Radia's Python module (radia.pyd) on Windows WITH MPI support (MS-MPI).

Place this file in  <Radia>\\cpp\\py\\  and run, from an
"x64 Native Tools Command Prompt for VS 2022" (or Developer PowerShell)
with your conda env (e.g. radia312) activated:

    python setup_win_mpi.py build_ext --inplace

Requirements:
  * Visual Studio 2019/2022 (or Build Tools) with "Desktop development with C++"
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