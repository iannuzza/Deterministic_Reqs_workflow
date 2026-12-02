import shutil
import io
import re
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from scripts.workflow_routing import (
    _apply_common_spec_paragraph_layout,
    _ensure_docx_page_number_footer,
    apply_docx_authored_requirement_formatting,
    apply_docx_common_spec_formatting,
    apply_docx_ipos_requirement_style_guard,
    validate_ipos_docx_layout,
)


class DocxLayoutTests(unittest.TestCase):
    def test_footer_can_be_added_without_existing_relationship_namespace(self):
        members = {
            "word/document.xml": (
                b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                b"<w:body><w:sectPr></w:sectPr></w:body></w:document>"
            ),
            "word/_rels/document.xml.rels": (
                b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                b"</Relationships>"
            ),
            "[Content_Types].xml": b"<Types></Types>",
        }
        _ensure_docx_page_number_footer(members)
        document = ET.fromstring(members["word/document.xml"])
        reference = document.find(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}footerReference")
        relationship = ET.fromstring(members["word/_rels/document.xml.rels"])[0]
        self.assertEqual(
            reference.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"),
            relationship.get("Id"),
        )
        self.assertIn("word/" + relationship.attrib["Target"], members)

    def test_common_spec_layout_spaces_paragraphs_bolds_headings_and_binds_figures(self):
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        source = (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>1.2 Requirement</w:t></w:r></w:p>'
            '<w:p><w:bookmarkStart w:name="figure-example" w:id="1"/>'
            '<w:r><w:t>Figure 2: Timing</w:t></w:r></w:p>'
            '<w:p><w:r><w:drawing/></w:r></w:p>'
            '<w:p><w:r><w:t>Source: example.pdf</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading4"/></w:pPr><w:r><w:t>List of figures</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:spacing w:before="80" w:after="100"/></w:pPr>'
            '<w:r><w:t>Ordinary prose.</w:t></w:r></w:p></w:body></w:document>'
        )
        root = ET.fromstring(_apply_common_spec_paragraph_layout(source))
        paragraphs = root.find(f"{word}body").findall(f"{word}p")
        spacing = paragraphs[0].find(f"{word}pPr/{word}spacing")
        self.assertEqual(spacing.get(f"{word}before"), "240")
        self.assertEqual(spacing.get(f"{word}after"), "240")
        self.assertIsNone(paragraphs[3].find(f"{word}pPr/{word}spacing"))
        self.assertIsNotNone(paragraphs[0].find(f".//{word}rPr/{word}b"))
        self.assertIsNotNone(paragraphs[1].find(f".//{word}drawing"))
        self.assertEqual("".join(node.text or "" for node in paragraphs[2].iter(f"{word}t")), "Figure 2: Timing")
        caption_properties = paragraphs[2].find(f"{word}pPr")
        self.assertEqual(caption_properties.find(f"{word}keepNext").get(f"{word}val"), "0")
        self.assertIsNotNone(caption_properties.find(f"{word}keepLines"))
        figure_properties = paragraphs[1].find(f"{word}pPr")
        self.assertEqual(figure_properties.find(f"{word}keepNext").get(f"{word}val"), "1")
        self.assertIsNotNone(figure_properties.find(f"{word}keepLines"))
        self.assertEqual(paragraphs[4].find(f"{word}pPr/{word}outlineLvl").get(f"{word}val"), "3")
        self.assertIsNone(paragraphs[4].find(f"{word}pPr/{word}spacing"))
        body_spacing = paragraphs[5].find(f"{word}pPr/{word}spacing")
        self.assertEqual(body_spacing.attrib, {f"{word}before": "80", f"{word}after": "100"})

    def test_caption_below_each_figure_is_idempotent_for_consecutive_groups(self):
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        for caption_first in (True, False):
            with self.subTest(caption_first=caption_first):
                groups = []
                for identity in ("first", "second"):
                    image = f'<w:p><w:r><w:drawing w:val="{identity}"/></w:r></w:p>'
                    caption = (f'<w:p><w:bookmarkStart w:name="figure-{identity}"/>'
                               f'<w:r><w:t>{identity} caption</w:t></w:r></w:p>')
                    groups.extend((caption, image) if caption_first else (image, caption))
                source = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                          '<w:body>' + "".join(groups) + '</w:body></w:document>')
                result = _apply_common_spec_paragraph_layout(source)
                self.assertEqual(_apply_common_spec_paragraph_layout(result), result)
                paragraphs = ET.fromstring(result).find(f"{word}body").findall(f"{word}p")
                for index, identity in enumerate(("first", "second")):
                    image, caption = paragraphs[index * 2:index * 2 + 2]
                    self.assertEqual(image.find(f".//{word}drawing").get(f"{word}val"), identity)
                    self.assertEqual("".join(node.text or "" for node in caption.iter(f"{word}t")), identity + " caption")
                    self.assertEqual(image.find(f"{word}pPr/{word}keepNext").get(f"{word}val"), "1")
                    self.assertEqual(caption.find(f"{word}pPr/{word}keepNext").get(f"{word}val"), "0")
                    self.assertEqual(image.find(f"{word}pPr/{word}spacing").attrib,
                                     {f"{word}before": "240", f"{word}after": "0"})
                    self.assertEqual(caption.find(f"{word}pPr/{word}spacing").attrib,
                                     {f"{word}before": "0", f"{word}after": "240"})

    def test_srs_section_32_bold_subtitles_have_one_line_before_only(self):
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        source = (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            '<w:p><w:r><w:t>System Requirements Specification</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>3 System Overview</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>3.2 Main System Capabilities</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading4"/></w:pPr><w:r><w:rPr><w:b/></w:rPr>'
            '<w:t>Signal acquisition</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>3.3 Main Domains</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading4"/></w:pPr><w:r><w:t>Architecture</w:t></w:r></w:p>'
            '</w:body></w:document>'
        )
        paragraphs = ET.fromstring(_apply_common_spec_paragraph_layout(source)).find(f"{word}body").findall(f"{word}p")
        subtitle_spacing = paragraphs[3].find(f"{word}pPr/{word}spacing")
        self.assertEqual(subtitle_spacing.get(f"{word}before"), "240")
        self.assertIsNone(paragraphs[5].find(f"{word}pPr/{word}spacing"))

    def test_srs_first_page_metadata_groups_have_one_line_between_them(self):
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        source = (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            '<w:p><w:r><w:t>System Requirements Specification</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Project</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>Author: Test</w:t></w:r><w:r><w:t>Date: 2026-11-13</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>Snapshot ID: snapshot</w:t></w:r><w:r><w:t>Downstream contract fingerprint: hash</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>Source specification: source.pdf</w:t></w:r></w:p>'
            '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>0. Document Navigation</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>Snapshot ID: later reference</w:t></w:r></w:p>'
            '</w:body></w:document>'
        )
        paragraphs = ET.fromstring(_apply_common_spec_paragraph_layout(source)).find(f"{word}body").findall(f"{word}p")
        self.assertIsNone(paragraphs[2].find(f"{word}pPr/{word}spacing"))
        for paragraph in paragraphs[3:5]:
            self.assertEqual(paragraph.find(f"{word}pPr/{word}spacing").get(f"{word}before"), "240")
        self.assertIsNone(paragraphs[6].find(f"{word}pPr/{word}spacing"))

    def _write_minimal_docx(self, output):
        members = {
            "docProps/core.xml": '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"/>',
            "word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:sectPr/></w:body></w:document>',
            "word/_rels/document.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>',
            "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
        }
        with zipfile.ZipFile(output, "w") as archive:
            for name, content in members.items():
                archive.writestr(name, content)

    def test_figure_caption_rule_preserves_table_caption_properties(self):
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        source = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                  '<w:body><w:p><w:pPr><w:pStyle w:val="Caption"/><w:keepNext w:val="1"/>'
                  '<w:spacing w:before="80" w:after="100"/></w:pPr>'
                  '<w:r><w:t>Table 1. Source interfaces</w:t></w:r></w:p><w:tbl/></w:body></w:document>')
        body = ET.fromstring(_apply_common_spec_paragraph_layout(source)).find(f"{word}body")
        self.assertEqual([child.tag for child in body], [f"{word}p", f"{word}tbl"])
        self.assertEqual(body[0].find(f"{word}pPr/{word}keepNext").get(f"{word}val"), "1")
        self.assertEqual(body[0].find(f"{word}pPr/{word}spacing").attrib,
                         {f"{word}before": "80", f"{word}after": "100"})

    def test_ipos_numbered_subsections_have_outlines_without_template_heading_style(self):
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "navigation.docx"
            self._write_minimal_docx(output)
            with zipfile.ZipFile(output) as archive:
                members = {name: archive.read(name) for name in archive.namelist()}
            members["word/document.xml"] = (
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                '<w:p><w:pPr><w:pStyle w:val="Compact"/></w:pPr><w:r><w:t>1.4.1 Sampling</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="Heading3"/></w:pPr><w:r><w:t>1.4 Functions</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="Heading4"/><w:outlineLvl w:val="9"/></w:pPr>'
                '<w:r><w:t>1.4.1 Sampling</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="Heading4"/></w:pPr>'
                '<w:r><w:t>1.4.2 Processing</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="Heading4"/></w:pPr>'
                '<w:r><w:t>IPOS-MODULE-001</w:t></w:r></w:p>'
                '<w:p><w:r><w:t>Approved normative * text at 0x01.</w:t></w:r></w:p>'
                '<w:p><w:r><w:t>[End]</w:t></w:r></w:p>'
                '<w:p><w:pPr><w:pStyle w:val="Heading4"/></w:pPr>'
                '<w:r><w:t>Table 1. Source I/O</w:t></w:r></w:p>'
                '<w:sectPr/></w:body></w:document>'
            ).encode("utf-8")
            original = ET.fromstring(members["word/document.xml"])
            expected_text = ["".join(node.itertext()) for node in original.iter(word + "t")]
            with zipfile.ZipFile(output, "w") as archive:
                for name, content in members.items():
                    archive.writestr(name, content)
            apply_docx_ipos_requirement_style_guard(output)
            with zipfile.ZipFile(output) as archive:
                document = archive.read("word/document.xml")
                self.assertNotIn("word/styles.xml", archive.namelist())
            root = ET.fromstring(document)
            paragraphs = root.find(word + "body").findall(word + "p")
            for index in (2, 3):
                self.assertEqual(paragraphs[index].find(word + "pPr/" + word + "outlineLvl").get(word + "val"), "3")
            for index in (0, 1, 4, 5, 6, 7):
                self.assertIsNone(paragraphs[index].find(word + "pPr/" + word + "outlineLvl"))
            self.assertEqual(["".join(node.itertext()) for node in root.iter(word + "t")], expected_text)
            apply_docx_ipos_requirement_style_guard(output)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read("word/document.xml"), document)

    def test_docx_formatters_retry_transient_permission_errors(self):
        original_replace = Path.replace
        for formatter in (apply_docx_authored_requirement_formatting,
                          apply_docx_ipos_requirement_style_guard, apply_docx_common_spec_formatting):
            with self.subTest(formatter=formatter.__name__), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "output.docx"
                self._write_minimal_docx(output)
                attempts = []

                def replace_after_denial(source, target):
                    attempts.append(source)
                    if len(attempts) == 1:
                        raise PermissionError(13, "Access is denied", str(target))
                    return original_replace(source, target)

                with patch.object(Path, "replace", replace_after_denial), patch("time.sleep"):
                    formatter(output)
                self.assertEqual(len(attempts), 2)
                self.assertTrue(all(source.parent == output.parent for source in attempts))
                with zipfile.ZipFile(output) as archive:
                    self.assertIsNone(archive.testzip())
                self.assertEqual(list(Path(directory).iterdir()), [output])

    def test_docx_formatters_preserve_original_on_persistent_permission_error(self):
        for formatter in (apply_docx_authored_requirement_formatting,
                          apply_docx_ipos_requirement_style_guard, apply_docx_common_spec_formatting):
            with self.subTest(formatter=formatter.__name__), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "output.docx"
                self._write_minimal_docx(output)
                original = output.read_bytes()
                with patch.object(Path, "replace", side_effect=PermissionError(13, "Access is denied", str(output))) as replace_docx, patch("time.sleep"):
                    with self.assertRaisesRegex(PermissionError, "DOCX replacement failed"):
                        formatter(output)
                self.assertEqual(replace_docx.call_count, 4)
                self.assertEqual(output.read_bytes(), original)
                self.assertEqual(list(Path(directory).iterdir()), [output])

    def test_core_date_type_namespace_survives_common_formatting(self):
        terms = "http://purl.org/dc/terms/"
        xsi = "{http://www.w3.org/2001/XMLSchema-instance}"
        members = {
            "docProps/core.xml": (
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                '<dcterms:created xsi:type="dcterms:W3CDTF">2026-01-01T00:00:00Z</dcterms:created>'
                '<dcterms:modified xsi:type="dcterms:W3CDTF">2026-01-02T00:00:00Z</dcterms:modified>'
                '</cp:coreProperties>'
            ),
            "word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:sectPr/></w:body></w:document>',
            "word/_rels/document.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>',
            "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>',
        }
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "metadata.docx"
            with zipfile.ZipFile(output, "w") as archive:
                for name, content in members.items():
                    archive.writestr(name, content)
            ET.register_namespace("otherterms", terms)
            apply_docx_common_spec_formatting(output)
            with zipfile.ZipFile(output) as archive:
                core = archive.read("docProps/core.xml")
            namespaces = dict(value for _, value in ET.iterparse(io.BytesIO(core), events=("start-ns",)))
            root = ET.fromstring(core)
            for name in ("created", "modified"):
                node = root.find("{" + terms + "}" + name)
                prefix, local_name = node.get(xsi + "type").split(":")
                self.assertEqual(namespaces.get(prefix), terms)
                self.assertEqual(local_name, "W3CDTF")

    def test_ipos_requirement_style_guard_removes_template_requirement_styles(self):
        root = Path(__file__).parents[1] / "artifacts"
        source = next(root.glob("stage6_digital_ipos/blocks/*/*.docx"))
        word_namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "ipos.docx"
            shutil.copyfile(source, output)
            with zipfile.ZipFile(output) as archive:
                members = {info.filename: archive.read(info.filename) for info in archive.infolist()}
            root_xml = ET.fromstring(members["word/document.xml"])
            body = root_xml.find(f"{word_namespace}body")
            authored = next(
                paragraph
                for paragraph in body
                if paragraph.tag == f"{word_namespace}p"
                and re.fullmatch(
                    r"IPOS-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d{3}",
                    "".join(node.text or "" for node in paragraph.iter(f"{word_namespace}t")).strip(),
                )
            )
            properties = authored.find(f"{word_namespace}pPr")
            if properties is None:
                properties = ET.Element(f"{word_namespace}pPr")
                authored.insert(0, properties)
            ET.SubElement(properties, f"{word_namespace}pStyle", {f"{word_namespace}val": "STReq"})
            members["word/document.xml"] = ET.tostring(root_xml, encoding="utf-8", xml_declaration=True)
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for filename, content in members.items():
                    archive.writestr(filename, content)

            apply_docx_ipos_requirement_style_guard(output)

            with zipfile.ZipFile(output) as archive:
                result = archive.read("word/document.xml")
            self.assertNotIn(b'w:val="STReq"', result)
            self.assertNotIn(b'w:val="STMacroReq"', result)
            self.assertNotIn(b'w:val="NoSpacing"', result)

    def test_all_materialized_docx_files_have_title_page_and_explicit_toc_break(self):
        root = Path(__file__).parents[1] / "artifacts"
        word_namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        documents = sorted(path for path in root.rglob("*.docx") if not path.name.startswith("~$"))
        self.assertEqual(len(documents), 11)
        for document in documents:
            self.assertEqual(validate_ipos_docx_layout(document), [], str(document))
            with zipfile.ZipFile(document) as archive:
                root_xml = ET.fromstring(archive.read("word/document.xml"))
            body = root_xml.find(f"{word_namespace}body")
            paragraphs = [element for element in body if element.tag == f"{word_namespace}p"]
            toc_index = next(
                index
                for index, paragraph in enumerate(paragraphs)
                if "".join(node.text or "" for node in paragraph.iter(f"{word_namespace}t")).strip()
                == "0.1 Table of contents"
            )
            nav_index = next(
                index
                for index, paragraph in enumerate(paragraphs)
                if "".join(node.text or "" for node in paragraph.iter(f"{word_namespace}t")).strip()
                == "0. Document Navigation"
            )
            title_index = next(
                index
                for index, paragraph in enumerate(paragraphs)
                if "Specification" in "".join(node.text or "" for node in paragraph.iter(f"{word_namespace}t"))
                or " IPOS - " in "".join(node.text or "" for node in paragraph.iter(f"{word_namespace}t"))
            )
            self.assertLess(title_index, toc_index, str(document))
            self.assertLess(toc_index, nav_index, str(document))
            self.assertIsNotNone(
                paragraphs[toc_index - 1].find(f".//{word_namespace}br[@{word_namespace}type='page']"),
                str(document),
            )

    def test_shared_layout_puts_title_page_before_navigation_and_adds_page_footer(self):
        source = Path(__file__).parents[1] / "artifacts" / "stage5_drs" / "digital_requirements_specification.docx"
        word_namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "layout.docx"
            shutil.copyfile(source, output)
            apply_docx_common_spec_formatting(output)
            with zipfile.ZipFile(output) as archive:
                root = ET.fromstring(archive.read("word/document.xml"))
                body = root.find(f"{word_namespace}body")
                paragraphs = [element for element in body if element.tag == f"{word_namespace}p"]
                text = [
                    "".join(node.text or "" for node in paragraph.iter(f"{word_namespace}t")).strip()
                    for paragraph in paragraphs
                ]
                self.assertLess(text.index("0.1 Table of contents"), text.index("0. Document Navigation"))
                self.assertLess(text.index("Digital Requirements Specification"), text.index("0.1 Table of contents"))
                self.assertLess(text.index("0.1 Table of contents"), text.index("0. Document Navigation"))
                table_of_contents = paragraphs[text.index("0.1 Table of contents")]
                self.assertIsNotNone(table_of_contents.find(f"{word_namespace}pPr/{word_namespace}pageBreakBefore"))
                first_body_paragraph = paragraphs[text.index("0.1 Table of contents") - 1]
                self.assertIsNotNone(
                    first_body_paragraph.find(f".//{word_namespace}br[@{word_namespace}type='page']")
                )
                footer_parts = [name for name in archive.namelist() if name.startswith("word/footer")]
                self.assertTrue(
                    any(
                        "PAGE" in archive.read(name).decode("utf-8", errors="ignore")
                        and "right" in archive.read(name).decode("utf-8", errors="ignore")
                        for name in footer_parts
                    )
                )


if __name__ == "__main__":
    unittest.main()
