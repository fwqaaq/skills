#!/usr/bin/env python3
"""Regression tests for extract_params.py schema v2 and pixcake_params.py."""
import importlib.machinery
import importlib.util
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_PATH = os.path.join(HERE, "params-schema.json")
CLI_PATH = os.path.join(HERE, "pixcake_params.py")


def load_cli():
    os.environ["PIXCAKE_SCHEMA"] = SCHEMA_PATH
    loader = importlib.machinery.SourceFileLoader("pixcake_params_mod", CLI_PATH)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class TestSchemaV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.load(open(SCHEMA_PATH, encoding="utf-8"))
        cls.by_pf = {p["pf"]: p for p in cls.data["params"]}

    def test_schema_version_and_counts(self):
        self.assertEqual(self.data.get("schema_version"), 2)
        self.assertGreaterEqual(len(self.by_pf), 735)
        labeled = sum(1 for p in self.by_pf.values() if p.get("label"))
        ranged = sum(1 for p in self.by_pf.values() if p.get("min") is not None)
        self.assertGreaterEqual(labeled, 510)
        self.assertGreaterEqual(ranged, 400)

    def test_pf_zero_and_pf_one_fixed(self):
        self.assertEqual(self.by_pf[0]["key"], "spotless")
        self.assertEqual(self.by_pf[0]["label"], "祛斑祛痘")
        self.assertEqual((self.by_pf[0]["min"], self.by_pf[0]["max"]), (0, 100))
        self.assertEqual(self.by_pf[1]["key"], "spotless_acne")
        self.assertEqual(self.by_pf[1]["label"], "祛痘")
        self.assertEqual((self.by_pf[1]["min"], self.by_pf[1]["max"]), (0, 100))

    def test_noise_pfs_removed(self):
        for pf in (4, 6, 7, 10, 11, 12, 13, 14, 524287):
            self.assertNotIn(pf, self.by_pf, f"noise pf={pf} should be excluded")

    def test_small_enums_recovered(self):
        self.assertEqual(self.by_pf[44297]["key"], "removeBlueVeins")
        self.assertEqual(self.by_pf[44297]["label"], "祛青筋")
        self.assertEqual((self.by_pf[44297]["min"], self.by_pf[44297]["max"]), (0, 100))
        self.assertEqual(self.by_pf[30036]["kind"], "enum")
        self.assertGreaterEqual(len(self.by_pf[30036]["options"]), 3)
        self.assertEqual(self.by_pf[30035]["key"], "apply")
        self.assertEqual(self.by_pf[90098]["key"], "path")
        self.assertEqual(self.by_pf[300]["key"], "degree")

    def test_vue_ranges_buttons_and_pet_i18n(self):
        self.assertEqual(self.by_pf[8052]["kind"], "button")
        self.assertEqual(self.by_pf[8053]["kind"], "button")
        self.assertEqual((self.by_pf[8065]["min"], self.by_pf[8065]["max"]), (-100, 100))
        self.assertEqual((self.by_pf[8066]["min"], self.by_pf[8066]["max"]), (-100, 100))
        self.assertEqual((self.by_pf[8067]["min"], self.by_pf[8067]["max"]), (0, 100))
        self.assertEqual(self.by_pf[21077]["label"], "祛碎毛")
        self.assertEqual((self.by_pf[21077]["min"], self.by_pf[21077]["max"]), (0, 100))
        self.assertEqual(self.by_pf[21078]["label"], "亮眼（左）")
        self.assertEqual(self.by_pf[21081]["label"], "虹膜增强（右）")

    def test_sky_background_and_clothes_disambiguated(self):
        self.assertEqual(self.by_pf[90060]["label"], "天空不透明度")
        self.assertEqual(self.by_pf[90136]["label"], "背景不透明度")
        self.assertEqual(self.by_pf[90111]["label"], "天空垂直位置")
        self.assertEqual(self.by_pf[90134]["label"], "背景垂直位置")
        for pf in (100013, 100014, 100015, 100016, 100017, 100018):
            self.assertEqual((self.by_pf[pf]["min"], self.by_pf[pf]["max"]), (0, 100))

    def test_enums_and_bools_and_db_names(self):
        for pf in (3009, 21014, 21060, 90173):
            self.assertEqual(self.by_pf[pf]["kind"], "enum")
            self.assertTrue(self.by_pf[pf].get("options"))
            self.assertTrue(self.by_pf[pf].get("label"))
        for pf in (21020, 21042, 21052, 21054, 21056, 21072, 21075, 35040, 90013, 90040, 90170, 90171, 90172):
            self.assertEqual(self.by_pf[pf]["kind"], "bool")
        db_named = [p for p in self.by_pf.values() if p.get("source") == "db_name"]
        self.assertEqual(len(db_named), 25)
        self.assertEqual(self.by_pf[30043]["key"], "HueAnchor")
        self.assertEqual(self.by_pf[30091]["key"], "LocalEnhanceEditCRDBStrength")
        for p in self.by_pf.values():
            if p.get("kind") == "internal":
                self.assertIsNone(p.get("min"))

    def test_no_unlabeled_non_internal_non_resource(self):
        bad = [
            (p["pf"], p["key"], p["kind"])
            for p in self.by_pf.values()
            if not p.get("label") and p.get("kind") not in ("internal", "string", "color")
        ]
        self.assertEqual(bad, [])


class TestCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cli = load_cli()

    def test_resolve_name(self):
        self.assertEqual(self.cli.resolve_name("对比度"), 3002)
        self.assertEqual(self.cli.resolve_name("祛痘"), 1)
        self.assertEqual(self.cli.resolve_name("removeBlueVeins"), 44297)
        self.assertEqual(self.cli.resolve_name("pf:30043"), 30043)
        self.assertEqual(self.cli.resolve_name("天空不透明度"), 90060)
        self.assertEqual(self.cli.resolve_name("背景不透明度"), 90136)
        with self.assertRaises(SystemExit):
            self.cli.resolve_name("祛青筋")  # ambiguous: 30030 vs 44297

    def test_encode_decode_after_and_common_wb(self):
        fe, known = self.cli.encode_stage("after", 3002, -18)
        self.assertTrue(known)
        self.assertAlmostEqual(fe, 0.41, places=6)
        self.assertAlmostEqual(self.cli.decode_stage("after", 3002, fe), -18, places=4)

        fe_tint, known = self.cli.encode_stage("common", 3008, 7)
        self.assertTrue(known)
        self.assertAlmostEqual(fe_tint, 0.493711, places=6)
        self.assertAlmostEqual(self.cli.decode_stage("common", 3008, fe_tint), 7, places=4)

        fe_temp, known = self.cli.encode_stage("common", 3007, 5850)
        self.assertTrue(known)
        self.assertAlmostEqual(fe_temp, 0.562403, places=6)
        self.assertAlmostEqual(self.cli.decode_stage("common", 3007, fe_temp), 5850, places=2)

    def test_guard_blocks_non_sliders(self):
        for pf in (90013, 21014, 8052, 90099, 90200, 30043, 30097):
            with self.assertRaises(SystemExit, msg=f"pf={pf} must be blocked"):
                self.cli.encode_stage("after", pf, 10)

    def test_uncalibrated_slider_warns_not_blocks(self):
        fe, known = self.cli.encode_stage("beautify", 100, 50)
        self.assertFalse(known)
        self.assertAlmostEqual(fe, 0.5, places=6)

    def test_describe_items_formats_bool_and_internal(self):
        lines = self.cli.describe_items([
            {"pf": 90013, "fe": 1.0},
            {"pf": 30097, "fe": 0.72},
            {"pf": 3002, "fe": 0.41},
        ])
        text = "\n".join(lines)
        self.assertIn("bool", text)
        self.assertIn("internal", text)
        self.assertIn("对比度 = -18", text)


if __name__ == "__main__":
    unittest.main()
