#!/usr/bin/env python3
"""Isolated offline tests; no API calls or actual DAM uploads."""
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / "scripts" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cases, images, setup = load("new_case"), load("check_image"), load("setup_workspace")


def png_header(width=2500, height=1686):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", width, height) + b"\x08\x06\x00\x00\x00" + b"\x00" * 4


class Tools(unittest.TestCase):
    def test_case_names_and_idempotent_review(self):
        with tempfile.TemporaryDirectory() as td:
            r = cases.create(td, "担当 者", "企画A")
            review = Path(r["case_dir"]) / "review.md"
            review.write_text("keep", encoding="utf8")
            cases.create(td, "担当 者", "企画A")
            self.assertEqual(review.read_text(), "keep")
            self.assertEqual(Path(r["case_dir"]).parent.name, "担当_者")

    def test_bad_names(self):
        for n in ("../escape", "a/b", "a\\b", ".hidden", "my", "", "a\x00b", "a" * 41):
            with self.subTest(n=n), self.assertRaises(ValueError):
                cases.name(n)

    def test_case_symlink(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as outside:
            (Path(td) / "person").symlink_to(outside)
            with self.assertRaises(ValueError):
                cases.create(td, "person", "project")
            self.assertFalse((Path(outside) / "project").exists())

    def test_review_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            case = Path(td) / "person" / "project"
            case.mkdir(parents=True)
            (case / "review.md").symlink_to(Path(td) / "outside.md")
            with self.assertRaises(ValueError):
                cases.create(td, "person", "project")

    def test_image_header_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "画像.png"
            p.write_bytes(png_header())
            out = Path(td) / "assets"
            out.mkdir()
            r = images.inspect(p, "richmenu", out)
            self.assertEqual((r["width"], r["height"]), (2500, 1686))
            self.assertTrue(r["header_only"])
            with self.assertRaises(FileExistsError):
                images.inspect(p, "richmenu", out)

    def test_bad_image_and_rich_dimensions(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "fake.png"
            p.write_text("<svg onload='alert(1)'>")
            with self.assertRaises(ValueError):
                images.inspect(p)
            p.write_bytes(png_header(300, 300))
            with self.assertRaises(ValueError):
                images.inspect(p, "richmenu")
            p.write_bytes(b"GIF89a" + struct.pack("<HH", 100, 100) + b"\0" * 4)
            self.assertEqual(images.inspect(p)["format"], "gif")
            with self.assertRaises(ValueError):
                images.inspect(p, "richmenu")

    def test_setup_plan_apply_backup_and_keep_other_block(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            skill = root / ".claude/skills/td-engage-line-creator"
            (skill / "setup").mkdir(parents=True)
            (skill / "setup/manifest.txt").write_text("setup/CLAUDE.block.md\n")
            (skill / "setup/CLAUDE.block.md").write_text("<!-- td-engage-line-creator:start -->\nline\n<!-- td-engage-line-creator:end -->\n")
            (root / "CLAUDE.md").write_text("mail block remains\n")
            plan = setup.setup(root, skill)
            self.assertFalse(plan["applied"])
            self.assertEqual((root / "CLAUDE.md").read_text(), "mail block remains\n")
            result = setup.setup(root, skill, True)
            self.assertTrue(result["applied"])
            self.assertEqual(Path(result["backup"]).read_text(), "mail block remains\n")
            self.assertIn("mail block remains", (root / "CLAUDE.md").read_text())
            self.assertFalse(setup.setup(root, skill, True)["changed"])

    def test_setup_missing_and_manifest_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            skill = Path(td) / ".claude/skills/td-engage-line-creator"
            (skill / "setup").mkdir(parents=True)
            (skill / "setup/manifest.txt").write_text("missing.txt\n")
            self.assertFalse(setup.setup(td, skill)["ok"])
            (skill / "setup/manifest.txt").write_text("../escape\n")
            with self.assertRaises(ValueError):
                setup.setup(td, skill)


if __name__ == "__main__":
    unittest.main()
