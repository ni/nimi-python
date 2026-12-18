"""Generate the Python bindings, documentation and installers.

Run from anywhere with ``python -m build.codegen {generate,clean,installers}``.
"""

import argparse
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import ModuleType
import zipfile

from build import configure_logging
from build import generate_template
from build.helper import metadata_add_all
from build.utilities import load_build

ROOT_DIR = Path(__file__).resolve().parent.parent
BUILD_HELPER_DIR = ROOT_DIR / 'build'
TEMPLATES_DIR = BUILD_HELPER_DIR / 'templates'
GENERATED_DIR = ROOT_DIR / 'generated'
DOCS_DIR = ROOT_DIR / 'docs'
STATIC_DOCS_DIR = DOCS_DIR / '_static'
SRC_DIR = ROOT_DIR / 'src'
SHARED_PROTOS_DIR = SRC_DIR / 'shared_protos'
NI_APIS_PROTOS_DIR = ROOT_DIR / 'third_party' / 'ni-apis' / 'ni' / 'grpcdevice' / 'v1'

_bindings_with_processed_metadata: set[str] = set()

DEFAULT_PY_FILES_TO_GENERATE = (
    '_attributes.py',
    'enums.py',
    '_library.py',
    '_library_interpreter.py',
    '_library_singleton.py',
    'session.py',
    'errors.py',
    'unit_tests/_mock_helper.py',
    'unit_tests/_matchers.py',
    '__init__.py',
    '_converters.py',
    'VERSION',
)

GRPC_PY_FILES_TO_GENERATE = (
    '_grpc_stub_interpreter.py',
    'grpc_session_options.py',
)

DEFAULT_PY_FILES_TO_COPY = (
    '_visatype.py',
)

# Documentation files that are generated for every binding, as (file name, template name).
# {driver} is replaced by the name of the binding (API).
DEFAULT_DOC_FILES_TO_GENERATE = (
    ('about_{driver}.inc', 'about_driver.inc.mako'),
    ('index.rst', 'index.rst.mako'),
    ('{driver}.rst', 'driver.rst.mako'),
    ('enums.rst', 'enums.rst.mako'),
    ('examples.rst', 'examples.rst.mako'),
    ('installation.inc', 'installation.inc.mako'),
    ('status.inc', 'status.inc.mako'),
    ('class.rst', 'class.rst.mako'),
    ('toc.inc', 'toc.inc.mako'),
    ('errors.rst', 'errors.rst.mako'),
    ('rep_caps.rst', 'rep_caps.rst.mako'),
)

GRPC_DOC_FILES_TO_GENERATE = (
    ('grpc_session_options.rst', 'grpc_session_options.rst.mako'),
)

DOC_CONFIG_FILES_TO_GENERATE = (
    ('conf.py', 'conf.py.mako'),
    ('.readthedocs.yaml', '.readthedocs.yaml.mako'),
)


@dataclass(frozen=True)
class PythonBindingConfig:
    """Configuration and resource lookup for a Python binding."""
    name: str
    extra_py_files: tuple[str, ...] = ()
    omit_py_files: tuple[str, ...] = ()
    omit_doc_files: tuple[str, ...] = ()
    custom_types: tuple[str, ...] = ()
    has_docs: bool = True
    proto_file_name: str | None = None

    @property
    def src_dir(self) -> Path:
        return SRC_DIR / self.name

    @property
    def metadata_dir(self) -> Path:
        return self.src_dir / 'metadata'

    @property
    def output_dir(self) -> Path:
        return GENERATED_DIR / self.name

    @property
    def module_dir(self) -> Path:
        return self.output_dir / self.name

    @property
    def docs_dir(self) -> Path:
        return DOCS_DIR / self.name

    @property
    def proto_file(self) -> Path:
        return self.metadata_dir / (self.proto_file_name or f'{self.name}.proto')

    @property
    def grpc_supported(self) -> bool:
        return self.proto_file.exists()

    def get_template(self, template_name: str) -> Path:
        """Use the binding's own template if it has one, otherwise the shared one."""
        binding_template = self.src_dir / 'templates' / template_name
        if binding_template.exists():
            return binding_template
        return TEMPLATES_DIR / template_name

    def py_files_to_generate(self) -> tuple[str, ...]:
        files = DEFAULT_PY_FILES_TO_GENERATE + self.extra_py_files
        if self.grpc_supported:
            stem = self.proto_file.stem
            files += GRPC_PY_FILES_TO_GENERATE + (f'{stem}_pb2.py', f'{stem}_pb2_grpc.py', 'nidevice_pb2.py', 'nidevice_pb2_grpc.py')
        return tuple(f for f in files if f not in self.omit_py_files)

    def doc_files_to_generate(self) -> tuple[tuple[str, str], ...]:
        """Returns (file name, template name) pairs."""
        files = DEFAULT_DOC_FILES_TO_GENERATE
        if self.grpc_supported:
            files += GRPC_DOC_FILES_TO_GENERATE
        return tuple(
            (name.format(driver=self.name), template)
            for name, template in files
            if name not in self.omit_doc_files)

    def unit_test_files_to_copy(self) -> tuple[Path, ...]:
        return tuple(sorted((self.src_dir / 'unit_tests').glob('*.py')))

    def example_files(self) -> tuple[Path, ...]:
        examples_dir = self.src_dir / 'examples'
        if not examples_dir.is_dir():
            return ()
        return tuple(
            f for f in sorted(examples_dir.rglob('*'))
            if f.is_file() and '__pycache__' not in f.parts and f.suffix != '.pyc')

    def readme_parts(self) -> tuple[Path, ...]:
        """Files that are concatenated to create the binding's README.rst."""
        return (
            STATIC_DOCS_DIR / 'status_project.inc',
            self.docs_dir / f'about_{self.name}.inc',
            self.docs_dir / 'status.inc',
            self.docs_dir / 'installation.inc',
            STATIC_DOCS_DIR / 'contributing.inc',
            STATIC_DOCS_DIR / f'{self.name}_usage.inc',
            STATIC_DOCS_DIR / 'support.inc',
            STATIC_DOCS_DIR / f'{self.name}_documentation.inc',
            STATIC_DOCS_DIR / 'license.inc',
        )


# In alphabetical order except put nifake first
# - nifake first to serve as the canary in the coal mine for codegen issues.
BINDING_CONFIGS = {d.name: d for d in (
    PythonBindingConfig(
        'nifake',
        extra_py_files=('_complextype.py',),
        custom_types=('custom_struct.py', 'custom_struct_typedef.py', 'custom_struct_nested_typedef.py'),
        has_docs=False),
    PythonBindingConfig(
        'nidcpower',
        custom_types=('lcr_load_compensation_spot.py', 'lcr_measurement.py')),
    PythonBindingConfig(
        'nidigital',
        custom_types=('history_ram_cycle_information.py',),
        proto_file_name='nidigitalpattern.proto'),
    PythonBindingConfig(
        'nidmm',
        omit_doc_files=('rep_caps.rst',)),
    PythonBindingConfig('nifgen'),
    PythonBindingConfig(
        'nimodinst',
        omit_py_files=('enums.py', '_attributes.py'),
        omit_doc_files=('rep_caps.rst', 'enums.rst')),
    PythonBindingConfig(
        'nirfsa',
        extra_py_files=('_complextype.py',),
        custom_types=('coefficient_info_type.py', 'waveform_info.py', 'spectrum_info_type.py')),
    PythonBindingConfig(
        'nirfsg',
        extra_py_files=('_complextype.py',)),
    PythonBindingConfig(
        'niscope',
        custom_types=('waveform_info.py', 'measurement_stats.py')),
    PythonBindingConfig('niswitch'),
    PythonBindingConfig(
        'nise',
        omit_py_files=('_attributes.py',),
        omit_doc_files=('rep_caps.rst',)),
    PythonBindingConfig(
        'nitclk',
        omit_py_files=('enums.py',),
        omit_doc_files=('rep_caps.rst', 'enums.rst')),
)}


def _trace(action: str, path: Path) -> None:
    path = Path(path)
    try:
        path = path.relative_to(ROOT_DIR)
    except ValueError:
        pass
    print(f'{action:>15}: {path}')


def root_readme_parts() -> tuple[Path, ...]:
    binding_status_files = tuple(sorted(DOCS_DIR.glob('*/status.inc')))
    return (
        STATIC_DOCS_DIR / 'status_project.inc',
        STATIC_DOCS_DIR / 'about.inc',
        *binding_status_files,
        STATIC_DOCS_DIR / 'installation.inc',
        STATIC_DOCS_DIR / 'contributing.inc',
        STATIC_DOCS_DIR / 'nidmm_usage.inc',
        STATIC_DOCS_DIR / 'support.inc',
        STATIC_DOCS_DIR / 'documentation.inc',
        STATIC_DOCS_DIR / 'license.inc',
    )


def rewrite_pb2_imports(contents: bytes, proto_stem: str) -> bytes:
    """Make the generated modules import each other as part of the binding package."""
    for stem in ('nidevice', proto_stem):
        contents = re.sub(rb'^import ' + stem.encode() + rb'_pb2', b'from . import ' + stem.encode() + rb'_pb2', contents, flags=re.MULTILINE)
    return contents


def _load_metadata(binding_config: PythonBindingConfig) -> ModuleType:
    # Every template must start from freshly loaded metadata because loading it modifies it in place.
    for name in [n for n in sys.modules if n == 'metadata' or n.startswith('metadata.')]:
        del sys.modules[name]
    # The processed metadata files are the same every time, so only write them once per binding.
    metadata_add_all.write_processed_metadata = binding_config.name not in _bindings_with_processed_metadata
    _bindings_with_processed_metadata.add(binding_config.name)
    return load_build(str(binding_config.metadata_dir))


def render_template(binding_config: PythonBindingConfig, template: Path, dest_file: Path) -> None:
    _trace('Generating', dest_file)
    Path(dest_file).parent.mkdir(parents=True, exist_ok=True)
    template_params = {
        'metadata': _load_metadata(binding_config),
        'include_grpc_support': binding_config.grpc_supported,
    }
    generate_template(str(template), template_params, str(dest_file))


def copy_file(source: Path, dest_file: Path) -> None:
    _trace('Copying', dest_file)
    Path(dest_file).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest_file)


def concatenate_files(sources: Iterable[Path], dest_file: Path) -> None:
    _trace('Creating', dest_file)
    Path(dest_file).parent.mkdir(parents=True, exist_ok=True)
    with open(dest_file, 'wb') as dest:
        for source in sources:
            dest.write(Path(source).read_bytes())


def generate_pb2_files(binding_config: PythonBindingConfig) -> None:
    stem = binding_config.proto_file.stem
    proto_dirs = (binding_config.metadata_dir, SHARED_PROTOS_DIR, NI_APIS_PROTOS_DIR)
    for proto_stem in (stem, 'nidevice'):
        _trace('Generating', binding_config.module_dir / f'{proto_stem}_pb2.py and {proto_stem}_pb2_grpc.py')
        command = [sys.executable, '-m', 'grpc_tools.protoc']
        command += [f'-I={d}' for d in proto_dirs]
        command += [f'--python_out={binding_config.module_dir}', f'--grpc_python_out={binding_config.module_dir}', f'{proto_stem}.proto']
        subprocess.run(command, cwd=ROOT_DIR, check=True)
    for suffix in ('_pb2.py', '_pb2_grpc.py'):
        for proto_stem in (stem, 'nidevice'):
            pb2_file = binding_config.module_dir / f'{proto_stem}{suffix}'
            pb2_file.write_bytes(rewrite_pb2_imports(pb2_file.read_bytes(), stem))


def zip_examples(binding_config: PythonBindingConfig) -> None:
    files = binding_config.example_files()
    if not files:
        return
    examples_dir = binding_config.src_dir / 'examples'
    zip_path = GENERATED_DIR / 'examples' / f'{binding_config.name}_examples.zip'
    _trace('Zipping', zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zip_file:
        for f in files:
            zip_file.write(f, f.relative_to(examples_dir).as_posix())


def generate_python_binding(binding_config: PythonBindingConfig) -> None:
    print()
    print(f'Making {binding_config.name}')

    for file_name in binding_config.py_files_to_generate():
        if file_name.endswith(('_pb2.py', '_pb2_grpc.py')):
            continue
        dest = binding_config.module_dir / file_name
        render_template(binding_config, binding_config.get_template(Path(file_name).name + '.mako'), dest)
    if binding_config.grpc_supported:
        generate_pb2_files(binding_config)

    for file_name in DEFAULT_PY_FILES_TO_COPY:
        copy_file(TEMPLATES_DIR / file_name, binding_config.module_dir / file_name)
    for file_name in binding_config.custom_types:
        copy_file(binding_config.src_dir / 'custom_types' / file_name, binding_config.module_dir / file_name)
    for source in binding_config.unit_test_files_to_copy():
        copy_file(source, binding_config.module_dir / 'unit_tests' / source.name)

    render_template(binding_config, TEMPLATES_DIR / 'setup.py.mako', binding_config.output_dir / 'setup.py')
    render_template(binding_config, TEMPLATES_DIR / 'tox-system_tests.ini.mako', binding_config.output_dir / 'tox-system_tests.ini')

    if binding_config.has_docs:
        for file_name, template_name in binding_config.doc_files_to_generate():
            render_template(binding_config, binding_config.get_template(template_name), binding_config.docs_dir / file_name)
        for file_name, template_name in DOC_CONFIG_FILES_TO_GENERATE:
            render_template(binding_config, binding_config.get_template(template_name), binding_config.docs_dir / file_name)

    # We can't build the actual readme for nifake since not all the files are created.
    # A placeholder is needed for inclusion into the wheel that will never be used.
    if binding_config.has_docs:
        concatenate_files(binding_config.readme_parts(), binding_config.output_dir / 'README.rst')
    else:
        copy_file(ROOT_DIR / 'LICENSE', binding_config.output_dir / 'README.rst')

    zip_examples(binding_config)


def generate(binding_configs: Iterable[PythonBindingConfig], include_root_readme: bool) -> None:
    # The templates and metadata processing use paths relative to the root of the repository.
    os.chdir(ROOT_DIR)
    GENERATED_DIR.mkdir(exist_ok=True)
    for bc in binding_configs:
        generate_python_binding(bc)
    if include_root_readme:
        print()
        print('Making Global Files')
        concatenate_files(root_readme_parts(), ROOT_DIR / 'README.rst')


def clean(binding_configs: Iterable[PythonBindingConfig]) -> None:
    print('Cleaning...')
    shutil.rmtree(GENERATED_DIR, ignore_errors=True)
    for pycache_dir in BUILD_HELPER_DIR.rglob('__pycache__'):
        shutil.rmtree(pycache_dir, ignore_errors=True)
    for pyc_file in BUILD_HELPER_DIR.rglob('*.pyc'):
        pyc_file.unlink()
    for bc in binding_configs:
        if bc.docs_dir.is_dir():
            for doc_file in bc.docs_dir.iterdir():
                if doc_file.is_file():
                    doc_file.unlink()
    (ROOT_DIR / '.coverage').unlink(missing_ok=True)
    (ROOT_DIR / 'README.rst').unlink(missing_ok=True)
    # Keep the generated directory available for CI builds
    GENERATED_DIR.mkdir(exist_ok=True)


def installers(binding_configs: Iterable[PythonBindingConfig], verbose: bool) -> None:
    for bc in binding_configs:
        print()
        print(f'Making {bc.name} installers')
        log_file = bc.output_dir / 'log' / 'sdist_wheel.log'
        log_file.parent.mkdir(parents=True, exist_ok=True)
        _trace('Creating sdist and wheel', bc.output_dir / 'dist')
        result = subprocess.run(
            [sys.executable, '-m', 'build'],
            cwd=bc.output_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log_file.write_bytes(result.stdout)
        if verbose or result.returncode != 0:
            sys.stdout.write(result.stdout.decode(errors='replace'))
        if result.returncode != 0:
            sys.exit(f'Building the installers for {bc.name} failed. See {log_file}')


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        '-v', '--verbose', action='count', default=0,
        help='Verbose output')
    common.add_argument(
        '--log-file', default=None,
        help='Send logging to listed file instead of stdout')

    drivers_parent = argparse.ArgumentParser(add_help=False)
    drivers_parent.add_argument(
        '--driver', action='append', choices=list(BINDING_CONFIGS), dest='drivers', metavar='DRIVER',
        help=f'Driver to process. Can be repeated. Default is all drivers: {", ".join(BINDING_CONFIGS)}')

    parser = argparse.ArgumentParser(prog='build.codegen', description=__doc__.splitlines()[0])
    subparsers = parser.add_subparsers(dest='command', required=True)
    subparsers.add_parser(
        'generate', parents=[common, drivers_parent],
        help='Generate bindings, documentation and READMEs. The root README.rst is only generated for all drivers.')
    subparsers.add_parser(
        'clean', parents=[common, drivers_parent],
        help='Delete generated files')
    subparsers.add_parser(
        'installers', parents=[common, drivers_parent],
        help='Build the sdist and wheel for each driver from generated/<driver>. Run generate first.')
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)

    if args.verbose > 1:
        configure_logging(logging.DEBUG, args.log_file)
    elif args.verbose == 1:
        configure_logging(logging.INFO, args.log_file)
    else:
        configure_logging(logging.WARNING, args.log_file)

    binding_configs = [BINDING_CONFIGS[name] for name in args.drivers] if args.drivers else list(BINDING_CONFIGS.values())
    if args.command == 'generate':
        generate(binding_configs, include_root_readme=not args.drivers)
    elif args.command == 'clean':
        clean(binding_configs)
    elif args.command == 'installers':
        installers(binding_configs, args.verbose > 0)


if __name__ == '__main__':
    main()
