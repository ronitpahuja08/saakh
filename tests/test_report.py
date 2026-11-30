import copy
import re

from app.report import FLOOR, FOOTER, SAMPLE_SESSION, SAMPLE_SESSION_HI, inr, render_lender, render_report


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
    s["analysis"] = None
    s["slots"]["name"] = {"value": None, "display": "", "words": "", "raw_text": "", "flags": [],
                          "extra_text": "", "status": "skipped", "corrected": False, "has_clip": False}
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
                 "Compared with the statement and payments heard", "Only stated by the owner"]:
        assert text in html, text
    assert FOOTER in html and FLOOR in html
    assert html.count('class="tag-corrected"') == 1
    # English session: no Hindi lang attributes on the owner's words, no Hindi on the seal
    assert 'class="w" lang=' not in html
    assert 'class="seal-hi"' not in html
    # transcript_en equals transcript, so no duplicate English line
    assert "English: " not in html
    # page one: 10 slots + 2 consents; page two: 2 asked checks with clips
    assert count_play(html) == 14
    assert 'data-src="/clip/k7m2q9xa/rent.webm"' in html
    assert 'data-src="/clip/k7m2q9xa/name.webm"' in html
    assert 'data-src="/clip/k7m2q9xa/gap_1.webm"' in html
    assert 'data-src="/clip/k7m2q9xa/gap_2.webm"' in html
    assert 'data-src="/clip/k7m2q9xa/consent_send.webm"' in html
    assert html.count('<audio id="clip-audio"') == 1
    assert NO_REC not in html
    # header and page-one additions
    assert "Sunita Devi" in html and "Household spending" in html and "₹15,000/mo" in html
    assert "Demo application" not in html
    assert 'href="/lender"' in html and "All applications" in html
    # page two
    for text in ["What the money shows", "Stated sales vs UPI money coming in", "Explained, officer to review",
                 "Matches", "Evidence", "Not asked, officer to review", "Expected UPI per day",
                 "Cash flow, a month", "Business earnings", "−₹12,000", "RBI indicators", "illustrative",
                 "₹3,00,000", "Within limit", "Above limit", "Sample statement (demo data), about 3 months, 1420 customer UPI payments", "92 days",
                 "Officer’s decision", "Saakh records it and makes none",
                 'data-action="/api/review/k7m2q9xa"', "Record decision"]:
        assert text in html, text
    assert "built-in method" not in html
    assert html.count(FOOTER) == 2
    assert 'class="sheet page-2 undecided"' in html
    assert "Recorded by" not in html


def test_hindi_session():
    html = render_report(SAMPLE_SESSION_HI)
    for text in ["Interview language", "Hindi", "किराने की दुकान", "बाकी पैसा कैसे आता है",
                 "उधारी", "English: Most customers pay off their credit", "Summary",
                 "हाँ, भेज दीजिए", "सहमति", "Consent given", "नमूना: आज के भुगतान"]:
        assert text in html, text
    assert 'class="w" lang="hi"' in html
    # no analysis: Differences stay on page one; 10 slots + 1 gap + 2 consents
    assert count_play(html) == 13
    assert "सुनीता देवी" in html
    assert "The statement checks were not run" in html
    assert "Record decision" in html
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
    # clips: shop_type_years, good, slow, cash_share (not captured but recorded), household, other_emi
    assert count_play(html) == 6
    assert "The statement checks were not run" in html
    assert NO_REC in html


def test_worst_case_renders():
    html = render_report(worst_session())
    assert html.count("English: ") == 2
    assert html.count('class="tag-corrected"') == 3
    assert "Supplier debits, month" in html and "₹1,20,000" in html
    assert count_play(html) == 14


def reviewed_session():
    s = copy.deepcopy(SAMPLE_SESSION)
    s["demo"] = True
    s["review"] = {"officer": "R. Verma", "decision": "approve_lower", "label": "Approved for a lower amount",
                   "amount": 35000, "notes": "Visit shop next week; start with a smaller limit.",
                   "at": "2026-11-30T10:20:00Z"}
    s["review_history"] = [{"officer": "A. Rao", "decision": "visit", "label": "Field visit needed",
                            "amount": None, "notes": "", "at": "2026-11-30T09:00:00Z"}]
    return s


def sample_apps():
    return [
        {"id": "k7m2q9xa", "name": "Ravi Kumar", "shop": "Kirana / general store", "loan": 50000,
         "created_at": "2026-11-30T15:04:05+05:30", "lang": "hi-IN", "demo": False, "review": None},
        {"id": "5a11e7a0", "name": "Sunita Devi", "shop": "Kirana / general store", "loan": 50000,
         "created_at": "2026-11-29T11:00:00+05:30", "lang": "en-IN", "demo": True,
         "review": {"decision": "approve_lower", "label": "Approved for a lower amount",
                    "officer": "R. Verma", "amount": 35000, "at": "2026-11-30T10:20:00Z"}},
    ]


def test_reviewed_session_shows_record_and_history():
    html = render_report(reviewed_session())
    assert "Demo application" in html
    assert "Approved for a lower amount" in html and "₹35,000" in html
    assert "Recorded by R. Verma on 30 Nov 2026, 15:50" in html  # shown in IST
    assert "Visit shop next week" in html
    assert "Earlier decisions" in html and "Field visit needed" in html and "A. Rao" in html
    assert 'class="sheet page-2"' in html  # decided: the record prints
    assert "Change decision" in html
    assert 'value="approve_lower" checked' in html


def test_analysis_without_followups_or_parts():
    s = copy.deepcopy(SAMPLE_SESSION)
    s["analysis"] = {"checks": [{"id": "upi_sales", "title": "Stated sales vs UPI", "display_status": "weird"}]}
    html = render_report(s)
    assert "Stated sales vs UPI" in html and "Officer to review" in html
    assert "RBI indicators" not in html and "Cash flow, a month" not in html


def test_lender_list_populated():
    html = render_lender(sample_apps())
    for text in ["Applications", "Ravi Kumar", "Sunita Devi", "Kirana / general store", "₹50,000",
                 "30 Nov 2026, 15:04", "Hindi", "English", "Awaiting officer",
                 "Approved for a lower amount", ">Demo<", 'href="/report/k7m2q9xa"',
                 'href="/report/5a11e7a0"', 'href="/"', FOOTER]:
        assert text in html, text
    assert "No applications yet" not in html


def test_lender_list_empty():
    html = render_lender([])
    assert "No applications yet" in html and 'href="/"' in html
    assert render_lender(None)  # tolerate None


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
