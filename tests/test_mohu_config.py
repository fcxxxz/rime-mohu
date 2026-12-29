import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


COMPLETION_NAMESPACES = {
    "mohu_zrm.schema.yaml": ("smart", "smart_static"),
    "mohu_flypy.schema.yaml": ("smart", "smart_static"),
}


PUBLIC_CORE_SCHEMAS = (
    "mohu_zrm.schema.yaml",
    "mohu_flypy.schema.yaml",
)


class MohuConfigTest(unittest.TestCase):
    def test_dynamic_translators_preserve_completion(self) -> None:
        for path, namespaces in COMPLETION_NAMESPACES.items():
            with self.subTest(path=path):
                schema = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
                for namespace in namespaces:
                    with self.subTest(namespace=namespace):
                        self.assertIs(
                            True,
                            schema[namespace].get("enable_completion", True),
                        )
                        self.assertIs(
                            True,
                            schema[namespace].get("enable_word_completion", True),
                        )

    def test_public_and_core_completion_invariants(self) -> None:
        for path in PUBLIC_CORE_SCHEMAS:
            with self.subTest(path=path):
                schema = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
                for namespace in ("translator", "custom_phrase"):
                    with self.subTest(namespace=namespace):
                        self.assertIs(False, schema[namespace].get("enable_completion", True))
                for namespace in ("reverse_pinyin", "reverse_pinyin_backtick"):
                    with self.subTest(namespace=namespace):
                        # 反查输入表为百万级词码：补全的 ExpandSearch BFS 每键
                        # 全棱镜扫描会卡顿并翻出生僻前缀词，必须整拼精确命中。
                        self.assertIs(False, schema[namespace].get("enable_completion", True))

    def test_merged_dictionaries_keep_wanxiang_data_without_imports(self):
        for scheme in ("zrm", "flypy"):
            text = (ROOT / f"mohu_{scheme}.words.dict.yaml").read_text(encoding="utf-8")
            header, _ = text.split("\n...\n", 1)
            self.assertNotIn("import_tables", yaml.safe_load(header))
            self.assertIn(f"# Source: mohu_{scheme}.wanxiang.dict.yaml", text)

    def test_default_registers_only_public_schemes(self) -> None:
        default = yaml.safe_load((ROOT / "default.yaml").read_text(encoding="utf-8"))
        # 仓库 default 注册公开方案：双拼两主方案 + 虎码·整句（2026-10 起
        # 虎码并入魔虎框架）+ 声虎（4eebe55）；发布包仍按包过滤只留本包
        # 公共主方案（write_filtered_default，见 test_split_distribution）。
        self.assertEqual(
            [{"schema": "mohu_zrm"}, {"schema": "mohu_flypy"},
             {"schema": "tiger"}, {"schema": "shenghu"}],
            default["schema_list"],
        )

    def test_public_schemas_use_native_model_directory_and_no_qwen_menu(self) -> None:
        for scheme in ("zrm", "flypy"):
            with self.subTest(scheme=scheme):
                path = ROOT / f"mohu_{scheme}.schema.yaml"
                schema = yaml.safe_load(path.read_text(encoding="utf-8"))
                self.assertEqual(f"mohu_{scheme}", schema["schema"]["schema_id"])
                self.assertEqual("mohu/model", schema["tiger"]["model"])
                self.assertEqual(f"mohu/data/{scheme}/mohu_{scheme}.lexicon.txt", schema["tiger"]["lexicon"])
                self.assertEqual(f"mohu_{scheme}", schema["tiger"]["candidate_type"])
                self.assertNotIn("mohu_model_rerank", str(schema))
                self.assertNotIn("mohu_tiger_model_menu", str(schema))
                self.assertNotIn("Qwen", path.read_text(encoding="utf-8"))

    def test_runtime_module_and_flat_builder_exist(self) -> None:
        self.assertTrue((ROOT / "tiger_sentence_native/mohu_runtime.lua").is_file())
        self.assertTrue((ROOT / "tools/build_flat_dist.py").is_file())

    def test_no_removed_qwen_or_installer_runtime_files_are_packaged(self) -> None:
        for scheme in ("zrm", "flypy"):
            output = ROOT / f"dist-{scheme}"
            if not output.exists():
                continue
            names = [str(path.relative_to(output)) for path in output.rglob("*")]
            retired_name = f"mohu_llm_{scheme}.schema.yaml"
            self.assertNotIn(retired_name, names)
            runtime_names = names
            self.assertFalse(
                any(
                    re.search(r"qwen|install_mohu|package\.json|mohu_llm", name, re.I)
                    for name in runtime_names
                )
            )


if __name__ == "__main__":
    unittest.main()
