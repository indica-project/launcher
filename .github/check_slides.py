"""Check the shared banner and recover blank GitHub web renames."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys

from PIL import Image


def git(*args):
    return subprocess.check_output(["git", "--literal-pathspecs", *args])


def validate(data, suffix):
    if not 0 < len(data) < 12_000_000:
        raise ValueError("outside client size limit")
    expected = "PNG" if suffix == ".png" else "JPEG"
    with Image.open(BytesIO(data), formats=[expected]) as image:
        image.verify()
    with Image.open(BytesIO(data), formats=[expected]) as image:
        image.load()


def original(path):
    name = path.as_posix()
    rev = git("log", "-1", "--format=%H", "--", name).decode().strip()
    if not rev or len(git("rev-list", "--parents", "-1", rev).split()) != 2:
        return None
    changes = git("diff", "--no-renames", "--name-status", "-z", rev+"^", rev).split(b"\0")
    if len(changes) != 5:
        return None
    pair = dict(zip(changes[::2], changes[1::2]))
    if pair.get(b"A") != name.encode() or b"D" not in pair:
        return None
    old = Path(pair[b"D"].decode())
    if old.parent != path.parent or old.suffix.lower() != path.suffix.lower():
        return None
    subject = git("log", "-1", "--format=%s", rev).decode().strip()
    if subject != f"Rename {old.name} to {path.name}":
        return None
    source = f"{rev}^:{old.as_posix()}"
    if not git("ls-tree", rev+"^", "--", old.as_posix()).startswith(b"100644 blob "):
        return None
    return git("show", source)


def main():
    root = Path("slideshow")
    if root.is_symlink() or not root.is_dir():
        sys.exit("Missing slideshow directory")
    errors = 0
    count = 0
    for path in sorted(root.iterdir()):
        suffix = path.suffix.lower()
        if suffix not in (".png", ".jpg", ".jpeg"):
            continue
        count += 1
        try:
            if path.is_symlink() or not path.is_file():
                raise ValueError("expected a regular file")
            data = path.read_bytes()
            if len(data) <= 8 and not data.strip():
                restored = original(path)
                if restored is not None:
                    validate(restored, suffix)
                    path.write_bytes(restored)
                    print("Recovered", repr(path.name), len(restored))
                    continue
            validate(data, suffix)
            print("OK", repr(path.name), len(data))
        except (ValueError, OSError, SyntaxError) as exc:
            print("Invalid slide", repr(path.name), repr(exc))
            errors += 1
    if errors or not 1 <= count <= 12:
        sys.exit(f"{errors} invalid slides, {count} total (expected 1-12)")


if __name__ == "__main__":
    main()
