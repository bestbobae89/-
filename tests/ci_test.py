"""GitHub 윈도우 환경에서 돌리는 점검 (실제 고객 서류 없이 가짜 서류로)."""
import io, os, sys, tempfile, traceback
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
ok = True
def check(name, fn):
    global ok
    try:
        r = fn()
        print(f"[OK] {name}: {r}")
    except Exception:
        ok = False
        print(f"[FAIL] {name}")
        traceback.print_exc(file=sys.stdout)

for m in ["webview", "fitz", "pypdf", "numpy", "PIL", "openpyxl",
          "winrt.windows.media.ocr", "winrt.windows.globalization",
          "winrt.windows.graphics.imaging", "winrt.windows.storage.streams", "winrt.windows.storage"]:
    check("import " + m, lambda m=m: __import__(m) and "ok")

from PIL import Image, ImageDraw, ImageFont
import ocr, core, pdfio

def font(size):
    for fp in (r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(fp):
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()

def text_img(t):
    im = Image.new("RGB", (900, 160), "white")
    ImageDraw.Draw(im).text((30, 40), t, fill="black", font=font(56))
    return im

def winocr_en():
    e = ocr.WinOcr("en-US")
    return [w.text for w in e.words(text_img("Hello World 2026"))]
check("Windows OCR (English) pipeline", winocr_en)

def winocr_ko():
    e = ocr.WinOcr("ko")
    return ocr.text_of(e, text_img("계약자 홍길동 롯데손보"))
check("Windows OCR (Korean)", winocr_ko)

def pdf_roundtrip():
    d = tempfile.mkdtemp()
    src = os.path.join(d, "t.pdf")
    pages = [text_img(f"page {i}") .resize((1240, 1754)) for i in range(3)]
    pages[0].save(src, "PDF", save_all=True, append_images=pages[1:], resolution=150)
    doc = pdfio.Doc(src)
    img = doc.render(1, 75)
    out = os.path.join(d, "o.pdf")
    pdfio.save_pages(src, [(0, 0), (2, 180)], out)
    from pypdf import PdfReader
    r = PdfReader(out)
    return f"render {img.size}, saved {len(r.pages)} pages, rot={r.pages[1].get('/Rotate')}"
check("PDF render/save (PyMuPDF+pypdf)", pdf_roundtrip)

check("insurers", lambda: core.match_insurer("KB라이프생명", core.load_insurers()[1]))

def v22_rules():
    al = core.load_insurers()[1]
    assert core.match_insurer("KB손해보험", al)[0] == "KB손보" and core.match_insurer("B손해보험", al)[0] == ""
    assert core.match_insurer("(8손해보험", al)[0] == "KB손보" and core.match_insurer("DB손해보험", al)[0] == "DB손보"
    it = dict(mode="3종", cat="장기", ver="뉴", ins="KB손보", agent="정하늘", contractor="홍길동", pages=[{"i": 0}], count=1)
    n = core.make_names([it, dict(it, todo="동의서 서명 누락")], core.MODE_AUTO, "")
    assert n == ["뉴3종_KB손보_정하늘_홍길동.pdf", "뉴3종_KB손보_정하늘_홍길동_보완예정.pdf"], n
    return n
check("보험사 애매할 때 비움, 추후 보완 이름", v22_rules)

def logo_test():
    import logos
    lm = logos.LogoMatcher([os.path.join(os.path.dirname(__file__), "..", "app", "logos")], core.load_insurers()[1])
    page = Image.new("RGB", (1654, 2339), "white")
    L = Image.open(os.path.join(os.path.dirname(__file__), "..", "app", "logos", "롯데손보.webp")).convert("RGBA")
    bg = Image.new("RGBA", L.size, "white"); bg.alpha_composite(L)
    page.paste(bg.convert("RGB").resize((L.width * 2, L.height * 2)), (100, 80))
    r = lm.find(page)
    assert r[0] == "롯데손보", r
    return f"{len(lm.tpls)} logos, {r}"
check("logo matching", logo_test)

def app_page_test():
    e = ocr.WinOcr("ko")
    page = Image.new("RGB", (1654, 2339), "white"); d = ImageDraw.Draw(page)
    for y, t in [(400, "계약자   홍길동      주민등록번호"), (470, "피보험자  김철수"), (1900, "모집인  정하늘  (서명)")]:
        d.text((120, y), t, fill="black", font=font(32))
    lines = ocr.group_lines(e.words(page))
    return (core.pick(core.names_next_to(lines, r"계\s*약\s*자")), core.pick(core.names_next_to(lines, r"피\s*보\s*험\s*자")),
            core.pick(core.names_next_to(lines, r"(모\s*집\s*인|설\s*계\s*사)")))
check("청약서 첫 장 이름 읽기 (Windows OCR)", app_page_test)
def auto_forms():
    import pdfio as P
    forms = {
     '삼성화재':[(100,80,'설계번호 : 0000000000000000 [스캔대상]',26),(100,140,'청약서  홍길동님을 위한 개인용 애니카',44),(100,300,'계약자  홍길동(00000****)',30),
       (100,2000,'충청.GA3센터 보험대리점 굿리치주식회사(강하늘)',28),(100,2050,'Tel : 010-0000-0000 / 010-0000-0000',28),(100,2100,'E-mail : test@example.com',28)],
     'DB손보':[(100,80,'DB손해보험',40),(600,90,'프로미카개인용(프리미어형)',40),(100,300,'피보험자   최지은 / 서울 중구',30),(100,360,'계약자     박민수 / 서울 동구',30),
       (100,2100,'담당자   충청사업단 / 굿리치_예시지점 / 오세진 010-0000-0000',28)],
     '메리츠':[(100,80,'[회사보관용] 청약서',30),(100,130,'Readycar개인용',44),(100,220,'전계약사 현대해상',26),(100,300,'피보험자   정다운 (00000)',30),(100,360,'계약자     정다운 (00000)',30),
       (100,2050,'영업담당자  충청GA-8지점(000-000-0000) 굿리치주식회사(굿리치보험대리점) 보험대리점(000-000-0000)',24),(330,2100,'오세진 (010-0000-0000)',24)],
     '현대해상':[(100,80,'Hicar개인용',30),(100,130,'자동차보험 청약서',44),(100,300,'보험',30),(400,300,'이철수 (59',30),(100,345,'계약자',30),(400,345,'(직장344',30),
       (100,420,'기명',30),(400,420,'이철수 (59',30),(100,465,'피보험자',30),(400,465,'(000000)',30),
       (100,2050,'대표AM지점 대리점명 : 굿리치주식회사 굿리치온라인지점(000000) 한송이(000000)',24)],
     'KB손보':[(100,80,'KB금융그룹',30),(100,130,'자동차보험청약서   상품명 KB개인용',44),(100,300,'피보험자  김영희 ( 00000',30),(100,360,'계 약 자  김영수 ( 00000',30),
       (100,2000,'영업담당자 굿리치주식회사(굿리치보험대리점)(대리점등록번호:2008)',24),(100,2050,'전화번호 010-0000-0000',24),
       (1100,2000,'완전 영업담당자  강하늘  (인/서명)',24),(1100,2050,'판매 매니저        (인/서명)',24),(1100,2100,'확인 지점장  배나무  (인/서명)',24)],
     '한화손보':[(100,80,'자동차보험 청약서[회사보관용]',44),(100,160,'상품명 한화개인용 [일반]',30),(100,300,'계 약 자   윤바다 (',30),(100,360,'피 보 험 자  윤바다 (',30),
       (100,2050,'영업담당자  예시GA지점  [0000000](주)리치앤코.예시 [0000000]강하늘',24)],
    }
    truth = {'삼성화재':('홍길동','','강하늘'),'DB손보':('박민수','최지은','오세진'),'메리츠':('정다운','','오세진'),
             '현대해상':('이철수','','한송이'),'KB손보':('김영수','김영희','강하늘'),'한화손보':('윤바다','','강하늘')}
    e = ocr.WinOcr("ko"); res = []
    d = tempfile.mkdtemp()
    for ins, items in forms.items():
        im = Image.new("RGB", (1654, 2339), "white"); dr = ImageDraw.Draw(im)
        for x, y, t, sz in items: dr.text((x, y), t, font=font(sz), fill="black")
        path = os.path.join(d, "a.pdf"); im.save(path, "PDF", resolution=200)
        _, its = core.Analyzer(P.Doc(path), core.MODE_APP, "자동차", e, roster=["정하늘"]).run()
        it = its[0]; got = (it["ins"], it["contractor"], it["insured"], it["agent"]); exp = (ins,) + truth[ins]
        res.append(("OK" if got == exp else "XX") + f" {ins}: {got}")
    print("\n".join("    " + r for r in res))
    return f"{sum(r.startswith('OK') for r in res)}/6"
check("자동차 청약서 6종 (Windows OCR)", auto_forms)
print("RESULT:", "PASS" if ok else "FAIL (see above)")
# 한국어 OCR은 서버에 언어팩이 없을 수 있어 실패해도 빌드는 계속
