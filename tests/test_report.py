import copy
import re

from app.report import FLOOR, FOOTER, SAMPLE_SESSION, SAMPLE_SESSION_HI, inr, render_report


def ragged_session():
    s = copy.deepcopy(SAMPLE_SESSION)
    s["id"] = "rg01zz99"
    s["slots"]["rent"] = {"value": None, "display": "", "words": "", "raw_text": "", "flags": [],
                          "extra_text": "", "status": "skipped", "corrected": False, "has_clip": False}
    s["slots"]["cash_share"] = {"value": None, "display": "", "words": "", "raw_text": "I don't know",
                                "flags": [], "extra_text": "", "status": "not_captured",
                                "corrected": False, "has_clip": True}
    s["slots"]["stock_monthly"]["has_clip"] = False
    s["slots"]["loan_need"] = {"value": None, "display": "", "words": "", "raw_text": "",
                               "flags": [], "extra_text": "", "status": "not_captured",
                               "corrected": False, "has_clip": False}
    s["crosscheck"] = None
    s["gaps"] = []
    s["loan"] = None
    s["consent"] = {"start": {"ts": "2026-11-30T15:04:12+05:30", "transcript": "Yes", "has_clip": False}}
    return s


def worst_session():
    """Two gaps, statement source, extra corrections: the longest page."""
    w = copy.deepcopy(SAMPLE_SESSION_HI)
    w["crosscheck"].update(source="statement", supplier_debits=120000, seen_upi_day=900)
    g2 = dict(w["gaps"][0])
    g2.update(key="gap_2", kind="supplier",
              question="आपने महीने का माल एक लाख अस्सी हज़ार बताया। खाते में सप्लायर को एक लाख बीस हज़ार गए हैं। बाकी माल कैसे खरीदते हैं?",
              transcript="बाकी माल मंडी से नकद में लाता हूँ, वहाँ थोक वाले ऑनलाइन नहीं लेते, और कुछ उधार पर भी मिल जाता है जो अगले हफ़्ते चुकाता हूँ",
              transcript_en="I buy the rest in cash at the market, wholesalers there don't take online payment, and some on credit I repay next week.",
              summary_en="Buys the rest of the stock in cash at the wholesale market; some on one-week supplier credit.")
    w["gaps"].append(g2)
    for k in w["slots"]:
        w["slots"][k]["corrected"] = k in ("rent", "stock_monthly", "sales_slow_day")
    return w


def count_play(html):
    return len(re.findall(r'<button type="button" class="play"', html))


NO_REC = '<span class="no-rec">no recording</span>'


def test_english_session_renders_every_section():
    html = render_report(SAMPLE_SESSION)
    for text in ["Saakh interview file", "साख", "k7m2q9xa", "30 November 2026, 15:04 IST",
                 "Interview language", "English",
                 "Prototype: simulated lender and payment data",
                 "Shop", "Sales", "Payments seen", "Cash", "Differences", "Costs and debt",
                 "The ask", "Consent", "What was checked",
                 "kirana store", "₹8,000", "₹5,000", "₹6,500", "₹620", "5 payments",
                 "Sample: today&#39;s payments",
                 "60%", "90%", "₹12,000", "₹1,80,000", "none", "₹50,000", "for stock",
                 "≈ ₹56,700", "≈ ₹155", "24% a year", "illustrative",
                 "How does the rest of the money come in?", "bank transfer",
                 "15:04:12", "15:11:48", "Yes, please send it", "Consent given",
                 "Compared with the soundbox sample", "Only stated by the owner"]:
        assert text in html, text
    assert FOOTER in html and FLOOR in html
    assert html.count('class="tag-corrected"') == 1
    # English session: no Hindi lang attributes on the owner's words, no Hindi on the seal
    assert 'class="w" lang=' not in html
    assert 'class="seal-hi"' not in html
    # transcript_en equals transcript, so no duplicate English line
    assert "English: " not in html
    # 8 slots + 1 gap + 2 consents, all with clips
    assert count_play(html) == 11
    assert 'data-src="/clip/k7m2q9xa/rent.webm"' in html
    assert 'data-src="/clip/k7m2q9xa/gap_1.webm"' in html
    assert 'data-src="/clip/k7m2q9xa/consent_send.webm"' in html
    assert html.count('<audio id="clip-audio"') == 1
    assert NO_REC not in html


def test_hindi_session():
    html = render_report(SAMPLE_SESSION_HI)
    for text in ["Interview language", "Hindi", "किराने की दुकान", "बाकी पैसा कैसे आता है",
                 "उधारी", "English: Most customers pay off their credit", "Summary",
                 "हाँ, भेज दीजिए", "सहमति", "Consent given", "नमूना: आज के भुगतान"]:
        assert text in html, text
    assert 'class="w" lang="hi"' in html
    assert count_play(html) == 11
    assert FOOTER in html


def test_beta_language_uses_session_lang_and_no_hindi_seal():
    s = copy.deepcopy(SAMPLE_SESSION)
    s["lang"] = "ta-IN"
    s["slots"]["rent"]["raw_text"] = "மாதம் பன்னிரண்டாயிரம் வாடகை"
    html = render_report(s)
    assert "Tamil" in html and "beta" in html
    assert 'lang="ta"' in html
    assert 'class="w" lang="hi"' not in html
    assert "மாதம் பன்னிரண்டாயிரம் வாடகை" in html
    assert 'class="seal-hi"' not in html


def test_base_url_prefixes_clips():
    html = render_report(SAMPLE_SESSION, base_url="http://x.test/")
    assert 'data-src="http://x.test/clip/k7m2q9xa/rent.webm"' in html


def test_ragged_session_renders():
    html = render_report(ragged_session())
    assert FOOTER in html and FLOOR in html
    for text in ["skipped", "not captured", "no cross-check", "no repayment was read out",
                 "Not captured or skipped", "Agreed to send", "not recorded"]:
        assert text in html, text
    assert "Consent given" not in html
    # clips: shop_type_years, good, slow, cash_share (not captured but recorded), other_emi
    assert count_play(html) == 5
    assert NO_REC in html


def test_worst_case_renders():
    html = render_report(worst_session())
    assert html.count("English: ") == 2
    assert html.count('class="tag-corrected"') == 3
    assert "Supplier debits, month" in html and "₹1,20,000" in html
    assert count_play(html) == 12


def test_no_summary_and_no_translation():
    s = copy.deepcopy(SAMPLE_SESSION_HI)
    s["gaps"][0]["summary_en"] = None
    s["gaps"][0]["transcript_en"] = None
    s["gaps"][0].pop("question")
    html = render_report(s)
    assert "उधारी" in html and "बाकी पैसा कैसे आता है" in html  # falls back to question_hi
    assert "Summary" not in html and "English: " not in html


def test_empty_session_does_not_crash():
    html = render_report({})
    assert FOOTER in html
    assert count_play(html) == 0
    html = render_report({"id": "x", "slots": {"rent": {"value": 0, "flags": ["own"], "status": "confirmed"}}})
    assert "own premises" in html


def test_inr_grouping():
    assert inr(150000) == "₹1,50,000"
    assert inr(56736) == "₹56,736"
    assert inr(620) == "₹620"
    assert inr(12345678) == "₹1,23,45,678"
