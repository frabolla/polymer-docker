project(
    'Polymer',
    'cython',
    'c',
    version: '0.1.0',
    default_options: [
        'buildtype=release',
        'warning_level=0',  # Completely disable warnings
        'werror=false',     # Don't treat warnings as errors
    ],
)

# Python and dependencies setup
py = import('python').find_installation('python3')
cython = find_program('cython', required : true)
numpy_inc_path = run_command(py, ['-c', 'import numpy; print(numpy.get_include())'], check: true).stdout().strip()

# Common include directories
inc = [
    'polymer',
]

# Common Cython arguments
cython_args = [
    '-X', 'boundscheck=false',
    '-X', 'initializedcheck=false',
    '-X', 'cdivision=true',
    '-X', 'embedsignature=true',
    '-X', 'language_level=0',
]

# Common C arguments for extensions
common_c_args = [
    '-DNPY_NO_DEPRECATED_API=NPY_1_7_API_VERSION',
    '-w',  # Suppress warnings (optional)
    '-I@0@'.format(numpy_inc_path),  # Numpy include via -I to bypass Meson source-tree check
]

# Static library for Fresnel C code
libfresnel = static_library(
    'fresnel',
    'polymer/fresnel.c',
)

# Extension modules configuration
extension_modules = {
    'polymer_minimizer': {
        'source': 'polymer/polymer_minimizer.pyx',
        'link_with': [],
    },
    'clut': {
        'source': 'polymer/clut.pyx',
        'link_with': [],
    },
    'neldermead': {
        'source': 'polymer/neldermead.pyx',
        'link_with': [],
    },
    'polymer_main': {
        'source': 'polymer/polymer_main.pyx',
        'link_with': [],
    },
    'water': {
        'source': 'polymer/water.pyx',
        'link_with': [libfresnel],
    },
    'kmeans1d': {
        'source': 'polymer/kmeans1d.pyx',
        'link_with': [],
    },
}

# Build extension modules
extension_targets = {}
foreach name, config : extension_modules
    extension_targets += {name: py.extension_module(
        name,
        config['source'],
        include_directories: inc,
        c_args: common_c_args,
        cython_args: cython_args,
        link_with: config['link_with'],
    )}
endforeach


# Create custom targets to copy .so (Linux/Mac) or .pyd (Windows) files to ./polymer directory
# - The output is a stamp file, so that the copy runs only when the extension
#   is rebuilt (the editable install runs the build at each import).
# - The file is copied to a temporary file then renamed, so that the processes
#   which have loaded the previous file are not affected (overwriting it in
#   place makes them crash, e.g. the pytest-xdist workers).
copy_cmd = '; '.join([
    'import os, shutil, sys',
    'src, destdir, stamp = sys.argv[1:4]',
    'dst = os.path.join(destdir, os.path.basename(src))',
    'tmp = dst + "." + str(os.getpid()) + ".tmp"',
    'shutil.copyfile(src, tmp)',
    'os.replace(tmp, dst)',
    'open(stamp, "w").close()',
])
foreach name, target : extension_targets
    custom_target('move-@0@-local'.format(name.underscorify()),
        input: target,
        output: '@0@.stamp'.format(name),
        command: [
            py,
            '-c',
            copy_cmd,
            '@INPUT@',
            meson.current_source_dir() / 'polymer',
            '@OUTPUT@',
        ],
        build_by_default: true
    )
endforeach


# Install package in site-packages
install_subdir(
    'polymer',                          # Source directory
    install_dir: py.get_install_dir(),  # Target: site-packages/
    strip_directory: false,             # Preserve `polymer/` as a subdir
    exclude_files: ['*.pyx', '*.c'],    # Exclude source files (keep .so/.pyd/.py)
)