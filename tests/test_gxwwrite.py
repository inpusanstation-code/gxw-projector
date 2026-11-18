

def test_history_size_and_md5_follow_the_new_streams(tmp_path):
    """바깥 history.xml의 크기·MD5가 새 내용과 맞아야 GX Works2가 끝까지 읽는다(안 맞으면 잘리거나 안 열린다)."""
    import base64
    import hashlib
    import re
    from gxw_ladder import load_any
    from gxw_ladder.cfb import read_cfb
    from gxw_ladder.gxwwrite import write_gxw
    from gxw_ladder.ilcsv import parse_il_text
    src = "examples/train_Q2_3.gxw"
    base = load_any(src).instructions
    out = tmp_path / "a.gxw"
    write_gxw(src, out, base[:-1] + parse_il_text("LD X2\nOUT M304\n") + base[-1:])
    outer = read_cfb(out.read_bytes())
    inner = read_cfb(outer.get("_hdb"))
    hist = outer.get("history.xml").decode("utf-8")
    seen = 0
    for m in re.finditer(r"<iProjectdataID>(\d+)</iProjectdataID>.*?<iFileSize>(\d+)</iFileSize>\s*<szMD5val>([^<]*)<", hist, re.S):
        try:
            data = inner.get(m[1])
        except Exception:
            continue
        seen += 1
        assert len(data) == int(m[2]), m[1]
        assert base64.b64encode(hashlib.md5(data).digest()).decode() == m[3], m[1]
    assert seen > 10
