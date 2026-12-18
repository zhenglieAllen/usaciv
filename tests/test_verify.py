"""The honesty gate: core.verify, core.pdftext and core.docread.

These three modules are what make "every number is traceable to a page you can
open" an executable claim, so they are tested on their own: the text readers
on hand-built documents, the matcher on hand-built pages.
"""

import io
import json
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

from pipeline.core import pdftext, verify
from pipeline.core.docread import extract, extract_docx, is_ole2


def _pdf(objects: dict, root: int = 1) -> bytes:
    """A tiny PDF from `objects` (number → body bytes)."""
    out = bytearray(b"%PDF-1.4\n")
    for num, body in objects.items():
        out += b"%d 0 obj\n" % num + body + b"\nendobj\n"
    out += b"trailer\n<< /Root %d 0 R >>\n" % root
    return bytes(out)


def _pdf_with_object_stream() -> bytes:
    """A PDF whose page and font objects live inside an object stream.

    This is the shape every PDF 1.5+ file has, including the 2024 Guangdong
    communiqué — the case a plain "N 0 obj" scan silently misses.
    """
    page = b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    header = b"3 0 4 %d " % len(page)
    payload = header + page + font
    packed = zlib.compress(payload)
    content = b"BT /F1 24 Tf 10 100 Td (Hello 12.5) Tj ET"

    return _pdf(
        {
            1: b"<< /Type /Catalog /Pages 2 0 R >>",
            2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            5: b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            6: b"<< /Type /ObjStm /N 2 /First %d /Length %d /Filter /FlateDecode >>\nstream\n"
            % (len(header), len(packed))
            + packed
            + b"\nendstream",
        }
    )


def _docx(text: str) -> bytes:
    """A .docx holding one paragraph."""
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>" + text + "</w:t></w:r></w:p></w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


class TestPdfText(unittest.TestCase):
    def test_reads_literal_strings_and_hex_strings(self):
        data = _pdf(
            {
                1: b"<< /Type /Catalog /Pages 2 0 R >>",
                2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                3: b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
                4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
                5: b"<< /Length 44 >>\nstream\nBT /F1 12 Tf (Hello) Tj <48 69> Tj ET\nendstream",
            }
        )
        text = pdftext.extract_text(data)
        self.assertIn("Hello", text)
        self.assertIn("Hi", text)

    def test_reads_objects_packed_in_an_object_stream(self):
        text = pdftext.extract_text(_pdf_with_object_stream())
        self.assertIn("Hello 12.5", text)

    def test_a_scanned_pdf_yields_no_text(self):
        data = _pdf(
            {
                1: b"<< /Type /Catalog /Pages 2 0 R >>",
                2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                3: b"<< /Type /Page /Parent 2 0 R /Contents 5 0 R >>",
                5: b"<< /Length 8 >>\nstream\nq Q\nendstream",
            }
        )
        self.assertEqual(pdftext.extract_text(data).strip(), "")

    def test_a_jpeg_inside_the_file_is_not_a_page(self):
        # A binary image stream can contain the bytes "/Type /Page"; the page
        # list must not take it for a page.
        blob = b"\xff\xd8\xff\xe0 /Type /Page \xff\xd9" * 4
        data = _pdf(
            {
                1: b"<< /Type /Catalog /Pages 2 0 R >>",
                2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                3: b"<< /Type /Page /Parent 2 0 R /Contents 5 0 R >>",
                5: b"<< /Length %d >>\nstream\n" % len(blob) + blob + b"\nendstream",
            }
        )
        self.assertEqual(len(pdftext.extract_pages(data)), 1)

    def test_a_cmap_of_ranges_and_characters_is_read_block_by_block(self):
        # The 2022 Xi'an communiqué writes its CMap like this: a bfchar block,
        # then a bfrange, then more bfchars. The two kinds look alike —
        # `<code> <character>` against `<first> <last> <character>` — and when
        # they are scanned as one flat run of hex numbers, the *last* code of
        # the range gets glued to the *character* of the next block. That entry
        # then claims the whole range and fills thousands of codes with junk,
        # which is how the communiqué came out as gibberish.
        cmap = (
            b"/CIDInit /ProcSet findresource begin\n"
            b"begincmap\n"
            b"1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
            b"2 beginbfchar\n<00FC> <2014>\n<01C3> <3001>\nendbfchar\n"
            b"1 beginbfrange\n<02C4> <02C5> <FF08>\nendbfrange\n"
            b"3 beginbfchar\n<02D6> <FF1A>\n<0437> <4E07>\n<043A> <4E0A>\nendbfchar\n"
            b"endcmap\n"
        )
        data = _pdf(
            {
                1: b"<< /Type /Catalog /Pages 2 0 R >>",
                2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                3: b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >>"
                b" /Contents 5 0 R >>",
                4: b"<< /Type /Font /Subtype /Type0 /BaseFont /SimSun /Encoding /Identity-H"
                b" /DescendantFonts [7 0 R] /ToUnicode 6 0 R >>",
                5: b"<< >>\nstream\nBT /F1 12 Tf <0437 02D6 043A> Tj ET\nendstream",
                6: b"<< >>\nstream\n" + cmap + b"endstream",
                7: b"<< /Type /Font /Subtype /CIDFontType0 /BaseFont /SimSun >>",
            }
        )
        text = pdftext.extract_text(data)
        self.assertIn("万：上", text)
        # Nothing else: the range must not have swallowed the codes around it.
        self.assertEqual(text.strip(), "万：上")

    def test_the_2022_xian_communique_reads_as_prose(self):
        # The real thing: 17 pages of Chinese that came out as "ၥАൾ" before the
        # CMap reader stopped mixing the two kinds of block up.
        path = (
            Path(__file__).resolve().parents[1]
            / "data/raw/history_bulletins/city_2022_610100.pdf"
        )
        if not path.exists():
            self.skipTest("还没有下载西安 2022 年的公报")
        text = pdftext.extract_text(path.read_bytes())
        self.assertIn("西安市2022年国民经济和社会发展统计公报", text)
        self.assertIn("西安市统计局", text)


class TestDocRead(unittest.TestCase):
    def test_reads_a_docx_exactly(self):
        text, faithful = extract(_docx("年末全区常住人口729万人"), "x.docx")
        self.assertIn("年末全区常住人口729万人", text)
        self.assertTrue(faithful)

    def test_a_legacy_doc_is_only_guessed_at(self):
        data = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + "年末常住人口".encode("utf-16-le") + b"\x00\x00" * 4
        self.assertTrue(is_ole2(data))
        text, faithful = extract(data, "x.doc")
        self.assertIn("年末常住人口", text)
        self.assertFalse(faithful)  # a guess is never proof

    def test_extract_docx_reads_the_document_part(self):
        self.assertIn("729", extract_docx(_docx("729万人")))


class TestMatching(unittest.TestCase):
    """The matcher: what counts as proof, and what does not."""

    def rec(self, value=729, note="公报原文：年末全区常住人口729万人。"):
        return verify.Record(
            where="宁夏",
            metric="population",
            value=value,
            unit="万人",
            year=2024,
            source="统计公报",
            url="http://example.gov.cn/gb.html",
            note=note,
        )

    def doc(self, text, faithful=True, url="http://example.gov.cn/gb.html"):
        return verify.Document(url=url, text=text, faithful=faithful)

    def test_a_quote_in_the_page_is_proof(self):
        status, _detail, matched = verify._match([self.doc("年末全区常住人口729万人。")], self.rec())
        self.assertEqual(status, "ok")
        self.assertEqual(matched, "quote")

    def test_the_number_alone_is_proof_too(self):
        status, _detail, matched = verify._match([self.doc("常住人口729万人")], self.rec())
        self.assertEqual(status, "ok")
        self.assertEqual(matched, "number")

    def test_a_number_written_in_another_unit_is_proof(self):
        # Our record is 91200 公里; the source writes "9.12万公里", in words
        # that do not match our quote verbatim.
        rec = self.rec(value=91200, note="公报原文：公路通车里程9.12万公里，其中高速公路4143公里。")
        status, _detail, matched = verify._match([self.doc("公路通车里程达到9.12万公里，高速公路4143公里。")], rec)
        self.assertEqual(status, "ok")
        self.assertEqual(matched, "quote-figure")

    def test_a_page_without_the_number_is_a_mismatch(self):
        status, detail, _ = verify._match([self.doc("年末全区常住人口700万人。")], self.rec())
        self.assertEqual(status, "mismatch")
        self.assertIn("neither", detail)

    def test_a_figure_that_is_the_sum_of_two_printed_figures_is_proof(self):
        """有的表把一个数拆成两行印，不印合计——合计自然不在原文里。

        交通运输部的港口表就是这样：每个省在「沿海」块里一行、「内河」块里
        一行，全省吞吐量是那两行相加。原文里没有这个合计数，所以闸门要认
        note 里写下的那两个操作数：两个都在原文里，且加起来就是发布的数。
        """
        note = "全省合计 = 沿海 177653 + 内河 44076（表分两块列，原文两行相加）"
        rec = self.rec(value=221729, note=note)
        status, detail, matched = verify._match(
            [self.doc("浙江 沿海 177653\n浙江 内河 44076")], rec
        )
        self.assertEqual(status, "ok")
        self.assertEqual(matched, "sum")
        self.assertIn("177653", detail)

    def test_a_sum_whose_operands_are_not_in_the_page_is_not_proof(self):
        """两个操作数有一个不在原文里，就还是没核对上。"""
        note = "全省合计 = 沿海 177653 + 内河 44076（表分两块列，原文两行相加）"
        rec = self.rec(value=221729, note=note)
        status, _detail, _ = verify._match([self.doc("浙江 沿海 177653")], rec)
        self.assertEqual(status, "mismatch")

    def test_a_sum_that_does_not_add_up_is_not_proof(self):
        """注记里写的两个数加起来不是发布的数——那是注记错了，不是原文对了。"""
        note = "全省合计 = 沿海 177653 + 内河 44076（表分两块列，原文两行相加）"
        rec = self.rec(value=999999, note=note)
        status, _detail, _ = verify._match(
            [self.doc("浙江 沿海 177653\n浙江 内河 44076")], rec
        )
        self.assertEqual(status, "mismatch")

    def test_a_figure_that_is_the_difference_of_two_printed_figures_is_proof(self):
        """有的省只报合计与入境那半，不报国内那一半——国内那半是减出来的。

        黑龙江 2025 年：省文旅厅给「游客总花费 4312.4 亿元」（含入境），另给
        「入境旅游收入 191.9 亿元」，国内那一半官方**从没有单独发布过**——它
        是「= 4312.4 − 191.9」。原文里没有这个差值，闸门要认注记里写下的两个
        操作数：两个都在原文里，且相减就是发布的数。
        """
        note = "国内口径 = 全口径 4312.4 − 入境那半 191.9（官方从没有单独发布过国内那一半）"
        rec = self.rec(value=4120.5, note=note)
        status, detail, matched = verify._match(
            [self.doc("2025年接待国内外游客31155.6万人次，游客总花费4312.4亿元；入境旅游收入191.9亿元")],
            rec,
        )
        self.assertEqual(status, "ok")
        self.assertEqual(matched, "sum")
        self.assertIn("4312.4", detail)

    def test_a_difference_whose_operands_are_not_in_the_page_is_not_proof(self):
        """两个操作数有一个不在原文里，就还是没核对上。"""
        note = "国内口径 = 全口径 4312.4 − 入境那半 191.9（官方从没有单独发布过国内那一半）"
        rec = self.rec(value=4120.5, note=note)
        status, _detail, _ = verify._match([self.doc("游客总花费4312.4亿元")], rec)
        self.assertEqual(status, "mismatch")

    def test_a_difference_that_does_not_work_out_is_not_proof(self):
        """注记里两个数相减不是发布的数——那是注记错了，不是原文对了。"""
        note = "国内口径 = 全口径 4312.4 − 入境那半 191.9（官方从没有单独发布过国内那一半）"
        rec = self.rec(value=999999, note=note)
        status, _detail, _ = verify._match(
            [self.doc("游客总花费4312.4亿元；入境旅游收入191.9亿元")], rec
        )
        self.assertEqual(status, "mismatch")

    def test_an_image_only_page_is_unreadable_not_a_mismatch(self):
        doc = self.doc("首页 统计公报 附件下载")
        doc.images_only = True
        status, detail, _ = verify._match([doc], self.rec())
        self.assertEqual(status, "unreadable")
        self.assertIn("images", detail)

    def test_a_number_in_the_navigation_of_an_image_page_is_not_proof(self):
        """页面把公报发布成图片时，导航里撞上的数**不算核对过**。

        太原与南昌那几格读图转录的数曾经就是这样「核对通过」的：注记里那句
        引文带着「2025 年」，而页面标题正是「太原市2025年国民经济和社会发展
        统计公报」——撞上了，可它一个字也没核对。
        """
        doc = self.doc("太原市2025年国民经济和社会发展统计公报 时间：2026-05-08")
        doc.images_only = True
        rec = self.rec(value=97502, note="公报原文：年末全市常住人口为5526060人（2025 年）")
        status, detail, _ = verify._match([doc], rec)
        self.assertEqual(status, "unreadable")
        self.assertIn("images", detail)

    def test_a_quote_verbatim_in_an_image_page_is_still_proof(self):
        """引文原句逐字出现在页面上，说明这段文字就是正文——导航凑不出这么长
        的一句，所以那才算核对过。"""
        doc = self.doc("年末全区常住人口729万人。")
        doc.images_only = True
        status, _detail, matched = verify._match([doc], self.rec())
        self.assertEqual(status, "ok")
        self.assertEqual(matched, "quote")

    def test_a_source_that_is_a_picture_is_unreadable_not_a_mismatch(self):
        # 中国统计年鉴把表格发布成 .jpg：没有文本层，数字当然"找不到"。
        # 这不是"数字错了"，是"得靠人看"，所以是 unreadable。
        doc = self.doc("")
        doc.is_image = True
        status, detail, _ = verify._match([doc], self.rec())
        self.assertEqual(status, "unreadable")
        self.assertIn("picture", detail)

    def test_a_number_found_in_a_pictures_bytes_is_not_proof(self):
        """图片的「正文」是二进制：在里面撞上这个数，不能算核对过。

        年鉴把表发布成 .jpg。北京那一格是 455.64，闸门把它取整成 455——而
        那张表的 JPEG 二进制里恰好有「455」三个字节，闸门就报了「找到该数，
        通过」。那不是核对过，那是撞上了：图片不进查找，直接落到 unreadable。
        """
        doc = self.doc("JFIF\x01\x01 ... 455 ...")
        doc.is_image = True
        status, detail, _ = verify._match([doc], self.rec(value=455.64))
        self.assertEqual(status, "unreadable")
        self.assertIn("picture", detail)

    def test_a_picture_is_recognised_by_its_bytes(self):
        self.assertTrue(verify._is_image(b"\xff\xd8\xff\xe0" + b"\x00" * 20, ""))
        self.assertTrue(verify._is_image(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20, ""))
        self.assertTrue(verify._is_image(b"anything", "image/jpeg"))
        self.assertFalse(verify._is_image(b"<html></html>", "text/html"))

    def test_a_document_without_a_text_layer_is_unreadable_not_a_mismatch(self):
        # 广东 2025 年的公报把正文排成矢量路径：文件很大，文字提不出来。
        # 那里没有可查的文本，这不是"数字错了"，是"得靠人看"——不能误报。
        doc = self.doc("")
        doc.no_text_layer = True
        status, detail, _ = verify._match([doc], self.rec())
        self.assertEqual(status, "unreadable")
        self.assertIn("no text layer", detail)

    def test_a_big_document_without_text_is_recognised(self):
        body = b"%PDF-1.6" + b"\x00" * 300_000
        self.assertTrue(verify._no_text_layer(body, "x.pdf", "标题"))
        # 小文件里的短文本是真的短，不是"提不出来"
        self.assertFalse(verify._no_text_layer(b"%PDF-1.6" + b"\x00" * 1000, "x.pdf", "标题"))
        self.assertFalse(verify._no_text_layer(body, "x.pdf", "正文" * 500))
        # 网页不是文档
        self.assertFalse(verify._no_text_layer(b"<html>" + b"\x00" * 300_000, "x.html", ""))

    def test_a_guess_in_a_legacy_doc_is_not_a_pass(self):
        # The number is there, but only in a heuristically read .doc: the
        # gate must not call that a pass.
        status, detail, _ = verify._match([self.doc("常住人口729万人", faithful=False)], self.rec())
        self.assertEqual(status, "unreadable")
        self.assertIn("heuristically", detail)

    def test_a_quote_in_a_legacy_doc_is_still_a_pass(self):
        status, detail, matched = verify._match(
            [self.doc("年末全区常住人口729万人。", faithful=False)], self.rec()
        )
        self.assertEqual(status, "ok")
        self.assertEqual(matched, "quote")
        self.assertIn("heuristically", detail)


class TestHelpers(unittest.TestCase):
    def test_number_variants_cover_the_ways_a_figure_is_written(self):
        self.assertIn("12780", verify._number_variants(12780))
        self.assertIn("12,780", verify._number_variants(12780))
        self.assertIn("5502.76", verify._number_variants(5502.76))
        self.assertIn("5,502.76", verify._number_variants(5502.76))
        self.assertIn("729", verify._number_variants(729.0))

    def test_a_gbk_page_is_decoded_as_chinese(self):
        body = "<html><meta charset='gb2312'><p>年末常住人口729万人</p></html>".encode("gb18030")
        text = verify._decode(body, "")
        self.assertIn("年末常住人口729万人", text)

    def test_attachments_ignore_the_query_string(self):
        html = (
            '<a href="/a/jiucuo.html?site_code=1&url=http%3A%2F%2Fx%2Findex.html">x</a>'
            '<a href="./gb.docx">y</a>'
            '<a href="./chart.png">z</a>'
        )
        links = verify._attachments("http://example.gov.cn/tj/gb.html", html)
        self.assertEqual(links, ["http://example.gov.cn/tj/gb.docx"])

    def test_numbers_in_a_quote_keeps_the_meaningful_ones(self):
        self.assertEqual(verify._numbers_in("里程9.12万公里，高速4143公里"), ["9.12", "4143"])

    def test_load_records_reads_the_stat_records_of_a_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.json"
            path.write_text(
                json.dumps(
                    {
                        "rows": {
                            "640000": {
                                "population": {
                                    "value": 729,
                                    "unit": "万人",
                                    "year": 2024,
                                    "source": "公报",
                                    "url": "http://x",
                                    "verified": True,
                                },
                                "gdp": {
                                    "value": None,
                                    "unit": "亿元",
                                    "year": 2024,
                                    "source": "",
                                    "url": "",
                                    "verified": False,
                                },
                            }
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            recs = verify.load_records(Path(tmp))
        self.assertEqual(len(recs), 1)  # the null value is not a record to check
        self.assertEqual(recs[0].where, "640000")
        self.assertEqual(recs[0].metric, "population")


class TestTruncatedDownload(unittest.TestCase):
    """读一半的下载是「没读到」，不是「对不上」。

    2026-12-13 抽查时撞上一次：服务器说那个 PDF 有 110 MB，读到 7.4 MB 时连接
    断了。`http.client.IncompleteRead` 不是 `OSError` 的子类，原来会穿过去把整轮
    抽查打挂——退出码 1 在工作流里是「有数对不上」，于是一次网络抽风挡住了发布，
    还冤枉了那 30 个数。
    """

    def _boom(self):
        import http.client
        import urllib.request
        from unittest import mock

        def boom(req, timeout=None):
            raise http.client.IncompleteRead(b"x" * 100, 1000)

        return mock.patch.object(urllib.request, "urlopen", boom)

    def test_a_truncated_read_comes_back_as_a_fetch_error(self):
        import urllib.error

        with self._boom():
            with self.assertRaises(urllib.error.URLError):
                verify._fetch("http://example.gov.cn/big.pdf")

    def test_the_document_is_unreadable_rather_than_a_crash(self):
        rec = verify.Record(
            where="广东",
            metric="population",
            value=12700,
            unit="万人",
            year=2025,
            source="统计公报",
            url="http://example.gov.cn/gb.pdf",
            note="公报原文：年末全省常住人口12700万人。",
        )
        with self._boom():
            docs, errors = verify._documents(rec, use_cache=False)
        self.assertEqual(docs, [])
        self.assertTrue(errors, "读不到页面要留下一条错误，不是把整轮打挂")


if __name__ == "__main__":
    unittest.main()
