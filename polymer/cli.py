"""
Polymer command line interface

Examples:
    polymer <level1> <level2.nc>
    polymer <level1> -o <output_directory>
    polymer <level1> -o <output_directory> -j -1 --roi y=0:500,x=0:500
    polymer <level1> <level2.nc> -p thres_Rcloud=0.1 -p bands_rw=[412,443,490]
"""

import argparse
import ast
import sys
from pathlib import Path


def parse_value(value: str):
    """
    Value of a parameter given on the command line: a python literal
    (number, list, dict, None, True...), otherwise a string
    """
    try:
        return ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return value


def parse_param(param: str) -> tuple:
    """
    Parse a processing parameter given as "key=value"
    """
    key, sep, value = param.partition("=")
    if (not sep) or (not key):
        raise argparse.ArgumentTypeError(
            f'Invalid parameter "{param}", expected key=value')
    return key, parse_value(value)


def parse_roi(roi: str) -> dict:
    """
    Parse a region of interest given as "y=start:stop,x=start:stop" (each
    bound may be omitted, a step may be provided as start:stop:step)
    """
    out = {}
    for item in roi.split(","):
        dim, sep, sl = item.partition("=")
        bounds = sl.split(":")
        if (not sep) or (not dim) or not (2 <= len(bounds) <= 3):
            raise argparse.ArgumentTypeError(
                f'Invalid region of interest "{roi}", expected '
                '"y=start:stop,x=start:stop"')
        try:
            out[dim.strip()] = slice(*[int(b) if b.strip() else None
                                       for b in bounds])
        except ValueError:
            raise argparse.ArgumentTypeError(
                f'Invalid region of interest "{roi}" (non-integer bounds)')
    return out


def get_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="polymer",
        description="Polymer atmospheric correction. "
                    "Further processing parameters can be passed with -p, or "
                    "by calling polymer.main.run_polymer in a python script.",
        epilog="The v4 command line interface is available as "
               "`python -m polymer.v4.cli`.",
    )
    parser.add_argument("level1", type=Path,
                        help="Level1 product (any sensor supported by eoread)")
    parser.add_argument("level2", type=Path, nargs="?", default=None,
                        help="Output file (NetCDF4). If not provided, the "
                             "output file is written to the directory given "
                             "by -o, and named after the Level1 product")
    parser.add_argument("-o", "--dir-out", type=Path, default=None,
                        help="Output directory, if level2 is not provided")
    parser.add_argument("--ext", default=".polymer.nc",
                        help="Extension of the output file name, if level2 "
                             "is not provided (default: %(default)s)")
    parser.add_argument("-j", "--multiprocessing", type=int, default=0,
                        help="0: single-threaded (default), -1: one thread "
                             "per CPU core, N: N threads")
    parser.add_argument("--roi", type=parse_roi, default=None,
                        help='Region of interest, in pixels, as '
                             '"y=start:stop,x=start:stop"')
    parser.add_argument("--chunks", type=int, default=None,
                        help="Size of the processing blocks, in pixels "
                             "(default: reader default)")
    parser.add_argument("--if-exists", default="error",
                        choices=["skip", "overwrite", "backup", "error"],
                        help="What to do if the output file exists "
                             "(default: %(default)s)")
    split = parser.add_mutually_exclusive_group()
    split.add_argument("--split-bands", dest="split_bands",
                       action="store_true", default=None,
                       help="Write one variable per band, e.g. rho_w_443 "
                            "(default: sensor default, off for "
                            "hyperspectral sensors)")
    split.add_argument("--no-split-bands", dest="split_bands",
                       action="store_false", default=None,
                       help="Write spectral variables as 3D variables")
    parser.add_argument("-p", "--param", type=parse_param, action="append",
                        default=[], metavar="KEY=VALUE",
                        help="Processing parameter (see polymer.params.Params), "
                             "the value being a python literal or a string. "
                             "Can be repeated")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="Do not display progress information")
    return parser


def run_polymer_args(args=None) -> dict:
    """
    Arguments of run_polymer from the command line arguments
    """
    parser = get_parser()
    a = parser.parse_args(args)
    if (a.level2 is None) == (a.dir_out is None):
        parser.error("Please provide either the output file (level2) "
                     "or the output directory (-o)")
    kwargs = dict(a.param)
    kwargs.update(
        level1=a.level1,
        file_out=a.level2,
        dir_out=a.dir_out,
        ext=a.ext,
        multiprocessing=a.multiprocessing,
        roi=a.roi,
        chunks=a.chunks,
        if_exists=a.if_exists,
        split_bands=a.split_bands,
        verbose=not a.quiet,
    )
    return kwargs


def main(args=None) -> None:
    """
    Entry point of the `polymer` command (and `python -m polymer`)

    Returns None, as the return value of a console script entry point is used as
    exit status (sys.exit).
    """
    from polymer.main import run_polymer
    run_polymer(**run_polymer_args(args))


if __name__ == "__main__":
    main(sys.argv[1:])
