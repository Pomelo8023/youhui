# -*- coding: utf-8 -*-
tests = ["剧朆", "丢锈", "棢查", "扢有", "臊", "叁", "丕", "朢", "昐", "跾", "丗", "両", "朡"]
for t in tests:
    for enc in ("gbk", "gb18030", "big5"):
        try:
            b = t.encode(enc, errors="strict")
            try:
                back = b.decode("utf-8", errors="strict")
            except Exception as e:
                back = "<utf8 fail: %s>" % e.__class__.__name__
            print(t, "->", enc, "->", back)
            break
        except Exception:
            continue
