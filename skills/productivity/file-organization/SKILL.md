---
name: file-organization
description: Use when organizing, deduplicating, or cleaning up files. Covers safe classification and renaming, finding true duplicates, reclaiming space, and never destroying data during a cleanup. Trigger on "clean up my downloads folder", "find duplicate files", "free up disk space", "rename these files consistently".
metadata:
  category: productivity
  version: 1.1.0
  tags: [files, organization, deduplication, cleanup, automation]
---

# File Organization

## Purpose

Bring order to a directory without losing anything. Every file-organization task has one hard requirement that overrides all others: nothing is destroyed, and every action is reversible.

## When to Use

- Organizing a directory of accumulated files.
- Finding and removing duplicates.
- Reclaiming disk space.
- Applying a consistent naming convention.
- Sorting downloads, documents, or media.

## Capabilities

- Classification by type, content, and date.
- True duplicate detection by content hash.
- Consistent renaming.
- Space analysis.
- Safe, reversible operations.

## Inputs

- The directory, and how large it actually is.
- The organizing principle: by type, by date, by project.
- What must not be touched.

## Outputs

- A plan, shown before anything is executed.
- The reorganization, performed reversibly.
- A report of what changed.

## Workflow

1. **Survey first** — Count, size, types, and the largest items. Never act on a directory you have not looked at. For duplicates, `scripts/quarantine.py duplicates DIR` prints them and changes nothing.
2. **Propose a plan and show it** — What will move where, what will be renamed, what will be deleted. This is shown, and confirmed, before anything happens.
3. **Detect duplicates by content, not by name** — Hash the files. Two files with the same name are frequently different; two files with different names are frequently identical.
4. **Move, do not delete** — Duplicates and junk go to a quarantine directory, not to oblivion. Delete only after the user has confirmed, and preferably never.
5. **Preserve the metadata** — Modification times carry information. Do not destroy them by copying carelessly.
6. **Report what happened** — With a way to undo it.

## Best Practices

- Never delete. Move to a quarantine directory and let the user delete it themselves once they are satisfied. A cleanup that destroys one needed file has failed regardless of how much space it reclaimed.
- Hash before declaring a duplicate. Filename matching produces false positives (two different `invoice.pdf`) and false negatives (`report.pdf` and `report (1).pdf` that are identical).
- Hash cheaply: compare sizes first, then hash only the files whose sizes match. Hashing a 200 GB directory in full is slow and almost entirely wasted.
- Dry-run everything. Show the plan, and require confirmation for anything destructive.
- Preserve the original name somewhere — in a manifest, if not in the filename. Renaming without a record is irreversible in practice.
- Watch for hard links and symlinks. "Deleting a duplicate" that is a hard link frees nothing and may break something.

## Examples

**Finding, moving, and restoring, with the bundled script:**

```bash
# Plan only. Without --apply, every command prints what it would do.
python scripts/quarantine.py duplicates ~/Downloads

# After the user has agreed to that plan.
python scripts/quarantine.py duplicates ~/Downloads --apply

# Anything else they agreed to: installers, old archives.
python scripts/quarantine.py move ~/Downloads setup.dmg old-installer.pkg --apply

# Put everything back where it was.
python scripts/quarantine.py restore ~/Downloads/_quarantine/manifest.jsonl --apply
```

It compares sizes first and hashes only the collisions, keeps the newest copy of each set, and skips symlinks, hard links, empty files, and dot-directories such as `.git`. It never deletes and never overwrites: if a file now exists where a restored one belongs, it reports the conflict and leaves both alone.

**A plan shown before anything is done:**

```text
Survey of ~/Downloads:
  2,847 files, 41.2 GB

  Duplicates (identical content) : 312 files, 8.4 GB reclaimable
  Installers (.dmg, .pkg, .exe)  : 89 files, 14.1 GB — all older than 6 months
  Screenshots                    : 1,204 files, 2.1 GB
  Documents (pdf, docx)          : 418 files
  Archives (.zip, .tar.gz)       : 203 files, 9.8 GB

PLAN — nothing is deleted. Everything is moved, and a manifest records the
original location of every file.

  1. Duplicates -> ~/Downloads/_quarantine/
     The most recently modified copy of each set stays where it is.
     312 files, 8.4 GB.

  2. Installers older than 6 months -> ~/Downloads/_quarantine/
     89 files, 14.1 GB.

  3. Screenshots -> ~/Downloads/Screenshots/YYYY-MM/
     Organized by capture date (from EXIF where available, mtime otherwise).

  4. Documents -> ~/Downloads/Documents/
  5. Archives  -> left in place (they may be needed; too risky to move blind).

  Steps 1 and 2 are recorded in ~/Downloads/_quarantine/manifest.jsonl.
  To undo them:  quarantine.py restore manifest.jsonl --apply
  Steps 3 and 4 are recorded in ~/Downloads/moves.csv (from, to).

Proceed? [y/N]
```

## Notes

- The size-then-hash approach is not an optimization detail; on a large directory it is the difference between a task that finishes in seconds and one that reads every byte on the disk.
- The quarantine directory plus a manifest is what makes a cleanup safe. The user gets the space back the moment they empty it, and until then nothing is lost.
- Identical content is not proof that a file is redundant. Two projects can each need their own copy of the same file. Suggest duplicates in personal folders; do not deduplicate inside a project or an application's data directory.
