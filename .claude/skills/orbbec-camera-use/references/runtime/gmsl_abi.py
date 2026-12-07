"""Read-only ABI qualification for AArch64 Tegra GMSL kernel modules."""

from collections import defaultdict
import gzip
import hashlib
import lzma
import os
from pathlib import Path
import re
import struct
import subprocess


SECTION = struct.Struct('<IIQQQQIIQQ')
SYMBOL = struct.Struct('<IBBHQQ')
RELOCATION = struct.Struct('<QQq')
FIXED_VERSION = struct.Struct('<Q56s')
SHN_ABS = 0xfff1
R_AARCH64_ABS32 = 258
R_AARCH64_PREL32 = 261
VALID_SYMBOL = re.compile(r'[A-Za-z0-9_.$]+\Z')
ABI_SECTIONS = {'.modinfo', '__versions', '.symtab', '__ksymtab_strings',
                '__kcrctab', '__kcrctab_gpl', '__ksymtab', '__ksymtab_gpl',
                '.rela__ksymtab', '.rela__ksymtab_gpl', '.rela__kcrctab', '.rela__kcrctab_gpl',
                '__version_ext_crcs', '__version_ext_names'}


def note(data):
    return {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}


def owner(path):
    leaf = Path(path).name
    for suffix in ('.zst', '.xz', '.gz', '.ko'):
        leaf = leaf.removesuffix(suffix)
    return leaf.replace('-', '_')


def cstring(blob, start):
    end = blob.find(b'\0', start)
    if end < 0:
        raise ValueError('unterminated ELF string')
    return blob[start:end].decode('ascii')


class Module:
    def __init__(self, data):
        if not data.startswith(b'\x7fELF\x02\x01\x01') or len(data) < 64:
            raise ValueError('expected little-endian ELF64')
        if struct.unpack_from('<HHI', data, 16) != (1, 183, 1):
            raise ValueError('expected AArch64 relocatable ELF')
        offset = struct.unpack_from('<Q', data, 40)[0]
        span, count, index = struct.unpack_from('<HHH', data, 58)
        if span != SECTION.size or not 0 < index < count or offset + count * span > len(data):
            raise ValueError('invalid ELF section table')
        self.data = data
        self.sections = list(SECTION.iter_unpack(data[offset:offset+count*span]))
        if self.sections[index][1] != 3:
            raise ValueError('invalid ELF section name table')
        names = self.section(index)
        self.by_name = {}
        for index, row in enumerate(self.sections):
            name = cstring(names, row[0])
            if name in ABI_SECTIONS:
                if name in self.by_name:
                    raise ValueError(f'duplicate ELF ABI section {name}')
                self.by_name[name] = index
        modinfo = self.section(self.by_name['.modinfo'])
        info = [field[9:].decode('ascii') for field in modinfo.split(b'\0') if field.startswith(b'vermagic=')]
        if len(info) != 1 or ' ' not in info[0]:
            raise ValueError('expected one full vermagic')
        self.release, self.flags = info[0].split(' ', 1)

    def section(self, index):
        row = self.sections[index]
        start, size = row[4:6]
        if row[1] == 8 or start + size > len(self.data):
            raise ValueError('invalid ELF section bounds')
        return self.data[start:start+size]

    def imports(self):
        return self.versioned_imports()[1]

    def versioned_imports(self):
        if {'__version_ext_crcs', '__version_ext_names'} & self.by_name.keys():
            raise ValueError('unsupported extended modversions sections')
        section = self.by_name['__versions']
        if self.sections[section][1] != 1:  # SHT_PROGBITS
            raise ValueError('invalid AArch64 __versions section type')
        blob = self.section(section)
        layouts = []
        for name, parser in (('canonical_variable', self.variable_imports),
                             ('legacy_fixed', self.fixed_imports)):
            try:
                symbols = parser(blob)
            except (ValueError, struct.error):
                continue
            if 'module_layout' in symbols:
                layouts.append((name, symbols))
        if len(layouts) != 1:
            raise ValueError('unsupported or ambiguous AArch64 __versions records')
        return layouts[0]

    @staticmethod
    def fixed_imports(blob):
        found = {}
        for crc, record in FIXED_VERSION.iter_unpack(blob):
            name = cstring(record, 0)
            if (crc > 0xffffffff or not VALID_SYMBOL.fullmatch(name) or name in found or
                    any(record[len(name)+1:])):
                raise ValueError('invalid fixed __versions record')
            found[name] = crc
        return found

    @staticmethod
    def variable_imports(blob):
        found = {}
        offset = 0
        while offset < len(blob) and blob[offset:offset+4] != b'\0' * 4:
            if len(blob) - offset < 8 and not any(blob[offset:]):
                break
            size, crc = struct.unpack_from('<II', blob, offset)
            if size < 12 or size % 4 or offset + size > len(blob):
                raise ValueError('unsupported Ubuntu __versions record layout')
            record = blob[offset+8:offset+size]
            name = cstring(record, 0)
            if not VALID_SYMBOL.fullmatch(name) or name in found or any(record[len(name)+1:]):
                raise ValueError('invalid or duplicate imported module symbol')
            found[name] = crc
            offset += size
        if any(blob[offset:]) or 'module_layout' not in found:
            raise ValueError('invalid __versions padding or missing module_layout')
        return found

    def symtab(self, index):
        row = self.sections[index]
        if row[1] != 2 or row[9] != SYMBOL.size or self.sections[row[6]][1] != 3:
            raise ValueError('unsupported ELF symbol table')
        return self.section(index), self.section(row[6])

    def exports(self):
        if {'.rela__kcrctab', '.rela__kcrctab_gpl'} & self.by_name.keys():
            return self.stripped_exports()
        crc_indexes = {self.by_name[name] for name in ('__kcrctab', '__kcrctab_gpl') if name in self.by_name}
        if not crc_indexes:
            if any(name in self.by_name for name in ('__ksymtab', '__ksymtab_gpl')):
                raise ValueError('exports present without a CRC table')
            return {}
        symbols, names = self.symtab(self.by_name['.symtab'])
        found, slots = {}, set()
        for offset, _, _, index, address, length in SYMBOL.iter_unpack(symbols):
            if index not in crc_indexes:
                continue
            label = cstring(names, offset)
            if not label.startswith('__crc_'):
                continue
            name = label[6:]
            blob = self.section(index)
            if (not VALID_SYMBOL.fullmatch(name) or name in found or address % 4 or
                    address + 4 > len(blob) or (index, address) in slots or length not in (0, 4)):
                raise ValueError('invalid or duplicate export CRC symbol')
            slots.add((index, address))
            found[name] = struct.unpack_from('<I', blob, address)[0]
        expected = sum(len(self.section(index)) for index in crc_indexes)
        if expected != 4 * len(found):
            stripped = self.stripped_exports()
            if any(stripped.get(name) != crc for name, crc in found.items()):
                raise ValueError('inconsistent module export tables')
            return stripped
        return found

    def stripped_exports(self):
        found = {}
        strings_index = self.by_name['__ksymtab_strings']
        strings = self.section(strings_index)
        for suffix in ('', '_gpl'):
            sym_name, crc_name = '__ksymtab' + suffix, '__kcrctab' + suffix
            if crc_name not in self.by_name:
                if sym_name in self.by_name or '.rela' + crc_name in self.by_name:
                    raise ValueError('missing export CRC table')
                continue
            sym_index = self.by_name[sym_name]
            crc = self.section(self.by_name[crc_name])
            rel_index = self.by_name['.rela' + sym_name]
            row = self.sections[rel_index]
            if (len(crc) % 4 or len(self.section(sym_index)) != len(crc) * 3 or
                    row[1] != 4 or row[7] != sym_index or row[9] != RELOCATION.size):
                raise ValueError('unsupported export relocation structure')
            symbols, names = self.symtab(row[6])
            crc_by_slot = self.export_crc_slots(crc_name, crc)
            slots = set()
            for offset, info, addend in RELOCATION.iter_unpack(self.section(rel_index)):
                if offset % 12 != 4:
                    continue
                slot = offset // 12
                if slot >= len(crc) // 4 or slot in slots or info & 0xffffffff != R_AARCH64_PREL32 or addend:
                    raise ValueError('invalid ARM64 export name relocation')
                label, _, _, index, address, _ = SYMBOL.unpack_from(symbols, (info >> 32) * SYMBOL.size)
                name = cstring(strings, address)
                if (index != strings_index or cstring(names, label) != '__kstrtab_' + name or
                        not VALID_SYMBOL.fullmatch(name) or name in found):
                    raise ValueError('invalid or duplicate relocated export name')
                slots.add(slot)
                crc_label, value = crc_by_slot[slot]
                if crc_label is not None and crc_label != name:
                    raise ValueError('export CRC relocation disagrees with exported name')
                found[name] = value
            if len(slots) != len(crc) // 4:
                raise ValueError('missing ARM64 export name relocation')
        return found

    def export_crc_slots(self, name, data):
        rel = '.rela' + name
        if rel not in self.by_name:
            return {i: (None, crc) for i, (crc,) in enumerate(struct.iter_unpack('<I', data))}
        rel_index = self.by_name[rel]
        row = self.sections[rel_index]
        if row[1] != 4 or row[7] != self.by_name[name] or row[9] != RELOCATION.size:
            raise ValueError('unsupported export CRC relocation structure')
        symbols, names = self.symtab(row[6])
        slots = {}
        for offset, info, addend in RELOCATION.iter_unpack(self.section(rel_index)):
            slot = offset // 4
            if (offset % 4 or offset + 4 > len(data) or slot in slots or
                    info & 0xffffffff != R_AARCH64_ABS32 or addend):
                raise ValueError('invalid AArch64 export CRC relocation')
            label, _, _, index, value, size = SYMBOL.unpack_from(symbols, (info >> 32) * SYMBOL.size)
            label = cstring(names, label)
            if (index != SHN_ABS or value > 0xffffffff or size or not label.startswith('__crc_') or
                    struct.unpack_from('<I', data, offset)[0] != 0):
                raise ValueError('expected an absolute 32-bit export CRC symbol')
            slots[slot] = (label[6:], value)
        if len(slots) * 4 != len(data):
            raise ValueError('missing export CRC relocation')
        return slots


def required_path(root, rel):
    path = (root / rel).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError(f'{rel}: path escapes target root')
    return path


def read_module(path):
    data = path.read_bytes()
    if path.name.endswith('.ko.xz'):
        return data, lzma.decompress(data)
    if path.name.endswith('.ko.gz'):
        return data, gzip.decompress(data)
    if path.name.endswith('.ko.zst'):
        process = subprocess.run(['zstd', '-dcq'], input=data, capture_output=True, check=True, timeout=20)
        return data, process.stdout
    if not path.name.endswith('.ko'):
        raise ValueError('unsupported module compression')
    return data, data


def module_files(tree):
    def raise_walk(error):
        raise error

    for directory, subdirs, files in os.walk(tree, onerror=raise_walk):
        base = Path(directory)
        if base == tree:
            subdirs[:] = [name for name in subdirs if name not in {'build', 'source'}]
        for name in sorted(subdirs):
            if (base / name).is_symlink():
                raise ValueError(f'unsupported symlinked module directory {base / name}')
        # Installer backups such as .ko.orig are not part of the loadable tree.
        yield from (base / name for name in files if name.endswith(
            ('.ko', '.ko.gz', '.ko.xz', '.ko.zst', '.ko.bz2', '.ko.lz4', '.ko.lzo')))


def kernel_symvers_paths(root, kernel):
    yield f'lib/modules/{kernel}/build/Module.symvers'
    yield f'usr/lib/modules/{kernel}/build/Module.symvers'
    yield f'lib/modules/{kernel}/source/Module.symvers'
    yield f'usr/lib/modules/{kernel}/source/Module.symvers'
    yield f'usr/src/linux-headers-{kernel}/Module.symvers'
    try:
        headers = required_path(root, 'usr/src')
    except FileNotFoundError:
        return
    for directory in sorted(headers.glob(f'linux-headers-{kernel}-ubuntu*_aarch64')):
        yield str(directory.relative_to(root) /
                  '3rdparty/canonical/linux-jammy/kernel-source/Module.symvers')


def check(root, kernel, members):
    """Read the selected target and check the prospective package ABI as a set."""
    evidence = {'target_kernel': kernel, 'files': {}, 'candidate': {}, 'changes': {},
                'resolved_exports': {}, 'references': [], 'installed_modules_checked': 0}
    issues = []
    root = Path(root).resolve()
    files = evidence['files']
    report = {'status': 'abi_incompatible', 'issues': issues, 'evidence': evidence}
    context = 'target evidence'
    try:
        if not re.fullmatch(r'[A-Za-z0-9_.+-]+', kernel) or kernel in ('.', '..') or not members:
            raise ValueError('invalid target release or empty payload')
        context = 'proc/config.gz'
        config_data = required_path(root, context).read_bytes()
        files[context] = note(config_data)
        config = gzip.decompress(config_data).decode('ascii').splitlines()
        if config.count('CONFIG_MODVERSIONS=y') != 1 or any(
                item.startswith('CONFIG_MODVERSIONS=') and item != 'CONFIG_MODVERSIONS=y' for item in config):
            raise ValueError('running kernel CONFIG_MODVERSIONS=y required')
        if 'CONFIG_MODULE_SIG_FORCE=y' in config:
            issues.append({'code': 'signature_enforced', 'path': context})
        evidence['signature'] = {}
        context = 'proc/sys/kernel/modules_disabled'
        try:
            raw = required_path(root, context).read_bytes()
        except (FileNotFoundError, PermissionError):
            evidence['modules_disabled'] = 'unknown'
        else:
            files[context] = note(raw)
            value = raw.decode('ascii').strip()
            if value not in ('0', '1'):
                raise ValueError('unknown modules_disabled parameter value')
            evidence['modules_disabled'] = int(value)
            if value == '1':
                issues.append({'code': 'module_loading_disabled', 'path': context})
        for context in ('sys/module/module/parameters/sig_enforce', 'sys/kernel/security/lockdown'):
            try:
                raw = required_path(root, context).read_bytes()
            except (FileNotFoundError, PermissionError):
                evidence['signature'][context] = 'unknown'
                continue
            files[context] = note(raw)
            value = raw.decode('ascii').strip()
            evidence['signature'][context] = value
            if context.endswith('sig_enforce'):
                if value not in ('Y', 'N', '1', '0'):
                    raise ValueError('unknown module-signature parameter value')
                enforced = value in ('Y', '1')
            else:
                modes = re.findall(r'\[([^]]+)\]', value)
                if len(modes) != 1 or modes[0] not in ('none', 'integrity', 'confidentiality'):
                    raise ValueError('unknown lockdown parameter value')
                enforced = modes[0] != 'none'
            if enforced:
                issues.append({'code': 'signature_enforced', 'path': context})

        stock = defaultdict(set)
        context = 'target kernel Module.symvers'
        for primary in kernel_symvers_paths(root, kernel):
            try:
                primary_path = required_path(root, primary)
            except FileNotFoundError:
                continue
            break
        else:
            raise ValueError('no Module.symvers for the target kernel release')
        nvidia = []
        try:
            headers = required_path(root, 'usr/src/nvidia')
        except FileNotFoundError:
            pass
        else:
            nvidia = sorted(str(p.relative_to(root)) for p in headers.glob('*/Module.symvers'))
        paths = set()
        for context in [primary, *nvidia]:
            path = primary_path if context == primary else required_path(root, context)
            if path in paths:
                continue
            paths.add(path)
            data = path.read_bytes()
            files[context] = note(data)
            rows = data.decode('ascii').splitlines()
            if context == primary and not rows:
                raise ValueError('empty kernel symbol table')
            for row in rows:
                fields = row.split()
                if (len(fields) not in (4, 5) or not re.fullmatch(r'0x[0-9a-fA-F]{8}', fields[0]) or
                        not VALID_SYMBOL.fullmatch(fields[1]) or not fields[3].startswith('EXPORT_SYMBOL')):
                    raise ValueError(f'invalid symbol table row {row!r}')
                crc, symbol_name, provider = fields[:3]
                normalized = owner(provider)
                if context == primary or normalized != 'vmlinux':
                    stock[symbol_name].add((normalized, int(crc, 16)))

        context = 'candidate payload'
        replaced, imports, exports = {}, {}, {}
        for name, data in sorted(members.items()):
            context = f'candidate {name}'
            if not name.endswith('.ko') or Path(name).name != name or owner(name) in replaced:
                raise ValueError('invalid or duplicate candidate basename')
            module = Module(data)
            replaced[owner(name)] = name
            layout, imports[name] = module.versioned_imports()
            offered = module.exports()
            evidence['candidate'][name] = {**note(data), 'vermagic': module.release + ' ' + module.flags,
                                           'imports': len(imports[name]), 'exports': len(offered),
                                           'modversions_layout': layout,
                                           'module_layout_crc': hex(imports[name]['module_layout'])}
            if 'modversions' not in module.flags.split():
                raise ValueError('candidate vermagic lacks modversions')
            for symbol_name, crc in offered.items():
                if symbol_name in exports:
                    raise ValueError(f'multiple candidate modules export {symbol_name}')
                exports[symbol_name] = (owner(name), crc)

        trees = {}
        for rel in (f'lib/modules/{kernel}', f'usr/lib/modules/{kernel}'):
            try:
                directory = required_path(root, rel)
            except FileNotFoundError:
                continue
            trees.setdefault(directory, rel)
        if not trees:
            raise ValueError('no modules tree for the target kernel release')
        evidence['module_trees'] = sorted(trees.values())
        imported = set().union(*imports.values())
        relevant = set(exports) | imported
        old_replaced = {symbol_name for symbol_name, rows in stock.items()
                        if any(provider in replaced for provider, crc in rows)}
        relevant.update(old_replaced)
        checked_symbols = {name for name in relevant if name in imported or len(stock[name]) > 1}
        needs_provider = {provider for name in checked_symbols for provider, _ in stock[name]
                          if provider != 'vmlinux' and provider not in replaced}
        installed = {}
        candidate_paths = evidence['installed_candidate_paths'] = {name: None for name in sorted(members)}
        installed_exports = {}
        references = {}
        stock_imports = {}
        for tree, rel in trees.items():
            context = rel
            for module_path in sorted(module_files(tree)):
                context = f'{rel}/{module_path.relative_to(tree)}'
                actual = required_path(root, context)
                raw, data = read_module(actual)
                installed[context] = (actual, note(raw))
                module = Module(data)
                normalized = owner(module_path)
                if normalized in needs_provider:
                    installed[context] = (actual, note(raw), module.exports())
                if normalized in replaced:
                    candidate_name = replaced[normalized]
                    if candidate_paths[candidate_name] is not None or not module_path.name.endswith('.ko'):
                        raise ValueError(f'no unique uncompressed installation path for {candidate_name}')
                    candidate_paths[candidate_name] = context
                    files[context] = installed[context][1]
                    for symbol_name, crc in module.exports().items():
                        if symbol_name in installed_exports:
                            raise ValueError(f'multiple installed modules export {symbol_name}')
                        installed_exports[symbol_name] = (normalized, crc)
                    continue
                layout, module_imports = module.versioned_imports()
                evidence['installed_modules_checked'] += 1
                if module.release == kernel and module_imports.get('module_layout') in {
                        crc for provider, crc in stock.get('module_layout', set()) if provider == 'vmlinux'}:
                    references.setdefault((module.flags, layout), context)
                stock_imports[context] = module_imports
            context = rel
        relevant.update(installed_exports)
        if len(references) != 1:
            raise ValueError('no unambiguous unchanged target vermagic reference')
        (ref_flags, ref_layout), ref_name = next(iter(references.items()))
        evidence['references'] = [{'path': ref_name, 'vermagic': kernel + ' ' + ref_flags,
                                   'modversions_layout': ref_layout}]
        files[ref_name] = installed[ref_name][1]
        for name, info in evidence['candidate'].items():
            if info['vermagic'].split(' ', 1)[1] != ref_flags:
                issues.append({'code': 'vermagic_flags_mismatch', 'module': name})
            if info['modversions_layout'] != ref_layout:
                issues.append({'code': 'modversions_layout_mismatch', 'module': name})

        active = defaultdict(set)
        if needs_provider:
            for tree, rel in trees.items():
                context = f'{rel}/modules.dep'
                if not (tree / 'modules.dep').exists():
                    continue
                data = required_path(root, context).read_bytes()
                files[context] = note(data)
                for row in data.decode('ascii').splitlines():
                    relative, delim, _ = row.partition(':')
                    if not delim:
                        raise ValueError('malformed depmod index row')
                    normalized = owner(relative)
                    if normalized in needs_provider:
                        if Path(relative).is_absolute() or '..' in Path(relative).parts:
                            raise ValueError('malformed depmod provider path')
                        active[normalized].add(f'{rel}/{relative}')
        effective = {}
        for symbol_name in sorted(relevant):
            context = f'export {symbol_name}'
            rows = stock[symbol_name]
            providers = {provider for provider, _ in rows}
            if len(providers) > 1:
                raise ValueError('symbol owned by ambiguous providers')
            if symbol_name in installed_exports:
                installed_owner, crc = installed_exports[symbol_name]
                if providers and providers != {installed_owner}:
                    raise ValueError('installed replacement export conflicts with a different provider')
                rows = {(installed_owner, crc)}
            elif providers and providers <= replaced.keys() and any(
                    candidate_paths[replaced[provider]] is not None for provider in providers):
                rows = set()
            elif symbol_name in checked_symbols and providers & needs_provider:
                provider = next(iter(providers))
                if len(active[provider]) != 1:
                    raise ValueError(f'no sole module indexed by depmod for {provider}')
                selected = next(iter(active[provider]))
                if selected not in installed or len(installed[selected]) != 3:
                    raise ValueError('indexed provider is unavailable')
                crc = installed[selected][2].get(symbol_name)
                if (provider, crc) not in rows:
                    raise ValueError('indexed ELF does not corroborate target symvers')
                rows = {(provider, crc)}
                files[selected] = installed[selected][1]
                evidence['resolved_exports'][symbol_name] = {'path': selected, 'crc': hex(crc)}
            elif len(rows) > 1:
                raise ValueError('symbol has conflicting CRCs without an unchanged module provider')
            old = next(iter(rows), None)
            new = exports.get(symbol_name, old if old and old[0] not in replaced else None)
            if old and new and old[0] != new[0] and old[0] not in replaced:
                raise ValueError(f'candidate overrides the unchanged owner {old[0]}')
            effective[symbol_name] = new
            if old != new:
                evidence['changes'][symbol_name] = {
                    'before': [old[0], hex(old[1])] if old else None,
                    'after': [new[0], hex(new[1])] if new else None}
        for code, consumers in (('candidate_import_mismatch', imports), ('installed_import_mismatch', stock_imports)):
            for path, symbols in consumers.items():
                for symbol_name, crc in sorted(symbols.items()):
                    if code == 'installed_import_mismatch' and symbol_name not in evidence['changes']:
                        continue
                    selected = effective[symbol_name]
                    if selected is None or selected[1] != crc:
                        issues.append({'code': code, 'module': path, 'symbol': symbol_name,
                                       'required': hex(crc), 'offered': hex(selected[1]) if selected else None})
                        if path in installed:
                            files[path] = installed[path][1]
        # Bind the exact installed inventory to the report while keeping its size bounded.
        inventory = hashlib.sha256()
        for path, (_, metadata, *_) in sorted(installed.items()):
            inventory.update((path + '\0' + metadata['sha256'] + '\n').encode())
        evidence['installed_inventory_sha256'] = inventory.hexdigest()
        if not issues:
            report['status'] = 'abi_compatible_candidate'
    except (OSError, ValueError, EOFError, IndexError, RuntimeError, KeyError, struct.error,
            lzma.LZMAError, subprocess.SubprocessError) as exc:
        issues.append({'code': 'abi_evidence_unavailable', 'path': context, 'reason': str(exc)})
    return report
