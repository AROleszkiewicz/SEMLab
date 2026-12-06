"""File organisation for one workspace: folders, tags, notes, stars, rename, trash and the project name.

Everything is kept beside the imported copies in the workspace directory:
  .library.json  {"files": {name: {folder, tags, note, starred, imported}}, "hidden": [sample names],
                  "trash": [{id, name, sample, deleted, meta, files: [stored names]}]}
  .project.json  {"name": ...}
  .trash/        files moved out of the workspace (restorable until the trash is emptied)
Imported files are copies: renaming, trashing or emptying never touches the user's own originals on disk.
Built-in samples are read-only; removing one hides it, restoring shows it again.
"""
import json
import os
import time
import uuid
from pathlib import Path

from core import fail

LIB, PROJ, TRASH = '.library.json', '.project.json', '.trash'
MAX_TAGS, MAX_TAG, MAX_NOTE, MAX_FOLDER = 50, 40, 2000, 200


def _read(d, name, default):
    try:
        v = json.loads((d / name).read_text('utf-8'))
        return v if isinstance(v, type(default)) else default
    except (OSError, ValueError):
        return default


def _write(d, name, data):
    tmp = d / (name + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False), 'utf-8')
    os.replace(tmp, d / name)


def library(d):
    lib = _read(d, LIB, {})
    lib.setdefault('files', {}); lib.setdefault('hidden', []); lib.setdefault('trash', [])
    if not isinstance(lib['files'], dict): lib['files'] = {}
    if not isinstance(lib['hidden'], list): lib['hidden'] = []
    if not isinstance(lib['trash'], list): lib['trash'] = []
    return lib


def save(d, lib):
    _write(d, LIB, lib)


def meta(lib, name):
    m = lib['files'].get(name)
    m = m if isinstance(m, dict) else {}
    return dict(folder=m.get('folder', ''), tags=list(m.get('tags', [])), note=m.get('note', ''), starred=bool(m.get('starred')),
                imported=m.get('imported'))


def folder(v):
    """Normalise a virtual folder path like 'Dose series/Day 1'; '' is the top level."""
    if v is None:
        return None
    if not isinstance(v, str) or len(v) > MAX_FOLDER:
        fail(f'Folder names are text of at most {MAX_FOLDER} characters.')
    parts = [q.strip() for q in v.replace('\\', '/').split('/') if q.strip()]
    if any(q in ('.', '..') or q.startswith('.') for q in parts):
        fail('Folder names cannot start with a dot.')
    return '/'.join(parts)


def tags(v):
    if v is None:
        return None
    if not isinstance(v, list) or len(v) > MAX_TAGS or not all(isinstance(t, str) for t in v):
        fail(f'Tags must be a list of at most {MAX_TAGS} words.')
    out = []
    for t in v:
        t = ' '.join(t.split())
        if not t or len(t) > MAX_TAG:
            fail(f'Each tag needs 1–{MAX_TAG} characters.')
        if t not in out:
            out.append(t)
    return out


def note(v):
    if v is None:
        return None
    if not isinstance(v, str) or len(v) > MAX_NOTE:
        fail(f'Notes are text of at most {MAX_NOTE} characters.')
    return v.strip()


def set_meta(d, names, existing, p):
    """Apply folder / tags / add_tags / remove_tags / note / starred to several files at once."""
    if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names) or len(names) > 5000:
        fail('Choose at least one file.')
    miss = [n for n in names if n not in existing]
    if miss:
        fail('Not in this workspace: ' + ', '.join(miss[:5]))
    f, t, nt = folder(p.get('folder')), tags(p.get('tags')), note(p.get('note'))
    add, rem = tags(p.get('add_tags')) or [], tags(p.get('remove_tags')) or []
    st = p.get('starred')
    if st is not None and not isinstance(st, bool):
        fail('starred must be true or false.')
    lib = library(d)
    for n in names:
        m = lib['files'].setdefault(n, {})
        if f is not None: m['folder'] = f
        if t is not None: m['tags'] = t
        if add or rem:
            cur = [x for x in m.get('tags', []) if x not in rem]
            m['tags'] = (cur + [x for x in add if x not in cur])[:MAX_TAGS]
        if nt is not None: m['note'] = nt
        if st is not None: m['starred'] = st
    save(d, lib)
    return {n: meta(lib, n) for n in names}


def stamp_import(d, name, fold=None):
    lib = library(d)
    m = lib['files'].setdefault(name, {})
    m.setdefault('imported', time.strftime('%Y-%m-%dT%H:%M:%S'))
    if fold:
        m['folder'] = folder(fold)
    save(d, lib)


def valid_name(new, old):
    if not isinstance(new, str) or not new or Path(new).name != new or new.startswith('.') or len(new) > 180 or '\\' in new:
        fail('Use a plain file name (no folders, not starting with a dot, at most 180 characters).')
    if Path(new).suffix.lower() != Path(old).suffix.lower():
        fail(f'Keep the file extension ({Path(old).suffix}).')
    return new


def rename(d, old, new, existing, companion=None, calibration=None):
    """Rename a workspace copy (and its paired metadata file); carries organisation and calibration along."""
    p = existing.get(old)
    if p is None:
        fail('File not found in this workspace.')
    if p.parent != d:
        fail('Built-in sample files cannot be renamed.')
    valid_name(new, old)
    if new == old:
        return {}
    if new in existing:
        fail(f'{new} already exists in this workspace.')
    moves = {old: new}
    if companion and companion in existing and existing[companion].parent == d:
        cn = Path(new).stem + Path(companion).suffix
        if cn in existing:
            fail(f'{cn} already exists in this workspace.')
        moves[companion] = cn
    for a, b in moves.items():
        os.replace(d / a, d / b)
    lib = library(d)
    for a, b in moves.items():
        if a in lib['files']:
            lib['files'][b] = lib['files'].pop(a)
    save(d, lib)
    if calibration is not None and old in calibration:
        calibration[new] = calibration.pop(old)
    return moves


def trash(d, names, existing, samples, companions):
    """Move workspace copies to the trash; built-in samples are hidden instead."""
    if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
        fail('Choose at least one file.')
    miss = [n for n in names if n not in existing]
    if miss:
        fail('Not in this workspace: ' + ', '.join(miss[:5]))
    lib = library(d)
    td = d / TRASH
    td.mkdir(exist_ok=True)
    when = time.strftime('%Y-%m-%dT%H:%M:%S')
    for n in names:
        rec = dict(id=uuid.uuid4().hex, name=n, deleted=when, meta=lib['files'].pop(n, {}), sample=n in samples, files=[])
        if n in samples:
            if n not in lib['hidden']:
                lib['hidden'].append(n)
        else:
            group = [n] + [c for c in [companions.get(n)] if c and c in existing and existing[c].parent == d and c not in names]
            for g in group:
                stored = rec['id'] + '_' + g
                os.replace(d / g, td / stored)
                rec['files'].append([g, stored])
        lib['trash'].append(rec)
    save(d, lib)


def trashed(d):
    return [dict(id=r['id'], name=r['name'], deleted=r.get('deleted'), sample=bool(r.get('sample')), **meta({'files': {r['name']: r.get('meta', {})}}, r['name']))
            for r in library(d)['trash'] if isinstance(r, dict) and 'name' in r]


def _pick(lib, names):
    if names is None:
        return list(lib['trash'])
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        fail('names must be a list of file names.')
    return [r for r in lib['trash'] if r.get('name') in names or r.get('id') in names]


def restore(d, names, existing):
    lib = library(d)
    recs = _pick(lib, names)
    for r in recs:
        for g, _ in r.get('files', []):
            if g in existing or (d / g).exists():
                fail(f'{g} exists again in this workspace; rename or remove it before restoring.')
    for r in recs:
        for g, stored in r.get('files', []):
            os.replace(d / TRASH / stored, d / g)
        if r.get('sample') and r['name'] in lib['hidden']:
            lib['hidden'].remove(r['name'])
        if r.get('meta'):
            lib['files'][r['name']] = r['meta']
        lib['trash'].remove(r)
    save(d, lib)
    return [r['name'] for r in recs]


def empty(d, names=None):
    """Delete trashed copies for good (the user's own originals elsewhere are not affected)."""
    lib = library(d)
    recs = _pick(lib, names)
    for r in recs:
        for _, stored in r.get('files', []):
            f = d / TRASH / stored
            if f.exists():
                f.chmod(0o644)
                f.unlink()
        lib['trash'].remove(r)
    save(d, lib)
    return [r['name'] for r in recs]


def project(d):
    return dict(name=_read(d, PROJ, {}).get('name') or 'SEMLab project')


def set_project(d, name):
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        fail('Project names need 1–80 characters.')
    _write(d, PROJ, dict(name=' '.join(name.split())))
    return project(d)
